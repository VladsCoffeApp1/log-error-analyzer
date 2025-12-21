"""
Error grouping pipeline functions for log analysis.

This module provides functions to:
- canonicalize_message: Normalize error messages by stripping dynamic content
- compute_fingerprint: Generate deterministic hash identifiers for error groups
- group_errors: Aggregate log entries into error groups
- build_issue_body: Format GitHub issue body with fingerprint marker
- run_daily_log_analysis: Main orchestration pipeline for daily log analysis
"""

import hashlib
import re
from collections import defaultdict
from datetime import datetime, timedelta, timezone

from loguru import logger as log

from config import Settings
from gemini_client import analyze_error_group, build_client
from github_client import append_comment_to_issue, build_github_client, create_issue, find_existing_issue_by_fingerprint
from logging_client import fetch_error_entries, parse_log_entry
from models import ErrorGroup, ErrorGroupKey, GeminiIssueAnalysis, LogEntry

# Patterns for canonicalizing error messages
# Order matters: more specific patterns should come first
PATTERNS = [
    (r"[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}", "<UUID>"),
    # Timestamp with time portion - match only valid timestamp suffixes (Z, offset, or milliseconds)
    (r"\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}:\d{2}(?:\.\d+)?(?:Z|[+-]\d{2}:\d{2})?", "<TIMESTAMP>"),
    (r"\d{4}-\d{2}-\d{2}", "<TIMESTAMP>"),
    (r"\b\d{1,3}\.\d{1,3}\.\d{1,3}\.\d{1,3}\b", "<IP>"),
    (r"\b\d{5,}\b", "<ID>"),
]

# Line number pattern needs special handling to preserve case
LINE_PATTERN = re.compile(r"(?i)(line)\s*:?\s*(\d+)")


def _replace_line_number(match: re.Match) -> str:
    """Replace line number while preserving original case of 'line' word."""
    original_line_word = match.group(1)
    # Preserve the original case (Line, line, LINE, etc.)
    return f"{original_line_word} <LINE>"


def canonicalize_message(message: str) -> str:
    """
    Normalize an error message by stripping dynamic content.

    Replaces UUIDs, timestamps, IP addresses, line numbers, and long numeric IDs
    with placeholder tokens to enable grouping of similar errors.

    :param message: The original error message
    :returns: Canonicalized message with dynamic content replaced
    """
    result = message

    # Apply all patterns to strip dynamic content
    for pattern, replacement in PATTERNS:
        result = re.sub(pattern, replacement, result)

    # Handle line numbers separately to preserve case
    result = LINE_PATTERN.sub(_replace_line_number, result)

    # Collapse whitespace and strip leading/trailing
    result = re.sub(r"\s+", " ", result).strip()

    return result


def compute_fingerprint(service_name: str, canonical_error: str) -> str:
    """
    Compute a deterministic fingerprint for an error group.

    :param service_name: Name of the service that produced the error
    :param canonical_error: Canonicalized error message
    :returns: 12-character lowercase hex fingerprint
    """
    key = f"{service_name}|{canonical_error}"
    return hashlib.sha1(key.encode()).hexdigest()[:12]


def group_errors(entries: list[LogEntry]) -> list[ErrorGroup]:
    """
    Group log entries by service and canonicalized error message.

    :param entries: List of LogEntry objects to group
    :returns: List of ErrorGroup objects with aggregated metadata
    """
    if not entries:
        return []

    # Use defaultdict to group entries by (service_name, canonical_message)
    groups: dict[ErrorGroupKey, dict] = defaultdict(
        lambda: {
            "count": 0,
            "first_seen": None,
            "last_seen": None,
            "sample_messages": [],
            "sample_stack_traces": [],
        }
    )

    for entry in entries:
        service_name = entry.service_name
        canonical_message = canonicalize_message(entry.message)
        key = ErrorGroupKey(service_name=service_name, canonical_error=canonical_message)

        group_data = groups[key]

        # Update count
        group_data["count"] += 1

        # Update first_seen (min timestamp)
        if group_data["first_seen"] is None or entry.timestamp < group_data["first_seen"]:
            group_data["first_seen"] = entry.timestamp

        # Update last_seen (max timestamp)
        if group_data["last_seen"] is None or entry.timestamp > group_data["last_seen"]:
            group_data["last_seen"] = entry.timestamp

        # Add sample messages (up to 5)
        if len(group_data["sample_messages"]) < 5:
            group_data["sample_messages"].append(entry.message)

        # Extract stack traces from messages containing "Traceback" (up to 3)
        if "Traceback" in entry.message and len(group_data["sample_stack_traces"]) < 3:
            group_data["sample_stack_traces"].append(entry.message)

    # Convert to list of ErrorGroup objects
    result = []
    for key, data in groups.items():
        fingerprint = compute_fingerprint(key.service_name, key.canonical_error)
        error_group = ErrorGroup(
            key=key,
            fingerprint=fingerprint,
            count=data["count"],
            first_seen=data["first_seen"],
            last_seen=data["last_seen"],
            sample_messages=data["sample_messages"],
            sample_stack_traces=data["sample_stack_traces"],
        )
        result.append(error_group)

    return result


def build_issue_body(group: ErrorGroup, analysis: GeminiIssueAnalysis) -> str:
    """
    Build GitHub issue body with fingerprint marker.

    :param group: The ErrorGroup containing error data
    :param analysis: The GeminiIssueAnalysis with AI-generated insights
    :returns: Formatted markdown body for GitHub issue
    """
    sample_messages_text = chr(10).join(group.sample_messages[:3])
    first_seen_fmt = group.first_seen.strftime("%Y-%m-%d %H:%M")
    last_seen_fmt = group.last_seen.strftime("%Y-%m-%d %H:%M")
    return f"""<!-- fingerprint: {group.fingerprint} -->

## Error Summary
**Service:** {group.key.service_name}
**Fingerprint:** `{group.fingerprint}`
**Occurrences:** {group.count}
**Time Range:** {first_seen_fmt} to {last_seen_fmt} UTC

## Analysis
{analysis.summary}

## Root Cause
{analysis.root_cause}

## Suggested Fix
{analysis.suggested_fix}

## Test Suggestions
{analysis.test_suggestions}

## Sample Messages
```
{sample_messages_text}
```
"""


def run_daily_log_analysis(config: Settings) -> dict:
    """
    Run daily log analysis pipeline.

    Orchestrates the full error analysis workflow:
    1. Computes time window (last lookback_hours hours)
    2. Fetches error logs from Cloud Logging
    3. Parses raw entries into LogEntry objects
    4. Groups errors by fingerprint
    5. Analyzes each group with Gemini AI
    6. Creates or updates GitHub issues based on analysis recommendations

    :param config: Settings instance with configuration values
    :returns: Summary dict with logs_fetched, groups_found, issues_created, issues_updated, errors
    """
    summary = {
        "logs_fetched": 0,
        "groups_found": 0,
        "issues_created": 0,
        "issues_updated": 0,
        "errors": [],
    }

    # Compute time window
    end_time = datetime.now(timezone.utc)
    lookback = getattr(config, "log_lookback_hours", 24)
    start_time = end_time - timedelta(hours=lookback)

    log.info(f"Starting log analysis for {start_time} to {end_time}")

    # Fetch error entries
    try:
        raw_entries = fetch_error_entries(
            project_id=config.project_id,
            start=start_time,
            end=end_time,
            min_severity=getattr(config, "log_severity_min", "ERROR"),
        )
        summary["logs_fetched"] = len(raw_entries)
        log.info(f"Fetched {len(raw_entries)} log entries")
    except Exception as e:
        log.error(f"Failed to fetch logs: {e}")
        summary["errors"].append(f"Failed to fetch logs: {e}")
        return summary

    # Parse raw entries into LogEntry objects
    parsed_entries = [parse_log_entry(entry) for entry in raw_entries]

    # Group errors
    groups = group_errors(parsed_entries)
    summary["groups_found"] = len(groups)
    log.info(f"Found {len(groups)} error groups")

    if not groups:
        log.info("No error groups found")
        return summary

    # Build clients
    gemini_client = build_client()
    github_client = build_github_client(token=config.github_token)

    # Process each group
    for group in groups:
        try:
            # Analyze with Gemini
            analysis = analyze_error_group(
                client=gemini_client,
                model_name=config.gemini_model,
                group=group,
            )

            # Check if any action is needed
            if not analysis.should_open_issue and not analysis.should_append_comment:
                log.debug(f"No action needed for fingerprint {group.fingerprint}")
                continue

            # Check for existing issue
            existing_issue = find_existing_issue_by_fingerprint(
                client=github_client,
                owner=config.github_repo_owner,
                repo=config.github_repo_name,
                fingerprint=group.fingerprint,
            )

            if existing_issue and analysis.should_append_comment:
                # Append comment to existing issue
                first_fmt = group.first_seen.strftime("%Y-%m-%d %H:%M")
                last_fmt = group.last_seen.strftime("%Y-%m-%d %H:%M")
                comment_body = f"""## New Occurrences Detected

**Occurrences:** {group.count}
**Time Range:** {first_fmt} to {last_fmt} UTC

## Updated Analysis
{analysis.summary}
"""
                append_comment_to_issue(
                    client=github_client,
                    owner=config.github_repo_owner,
                    repo=config.github_repo_name,
                    issue_number=existing_issue["number"],
                    body=comment_body,
                )
                summary["issues_updated"] += 1
                log.info(f"Updated issue #{existing_issue['number']} for fingerprint {group.fingerprint}")
            elif not existing_issue and analysis.should_open_issue:
                # Create new issue
                title = analysis.title
                body = build_issue_body(group, analysis)
                labels = ["bug", "auto-generated"]

                create_issue(
                    client=github_client,
                    owner=config.github_repo_owner,
                    repo=config.github_repo_name,
                    title=title,
                    body=body,
                    labels=labels,
                )
                summary["issues_created"] += 1
                log.info(f"Created new issue for fingerprint {group.fingerprint}")

        except Exception as e:
            error_msg = f"Failed to process group {group.fingerprint}: {e}"
            log.error(error_msg)
            summary["errors"].append(error_msg)

    log.info(f"Analysis complete: {summary}")
    return summary
