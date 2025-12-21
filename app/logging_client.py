"""
Cloud Logging client module for fetching and parsing log entries.

This module provides functions to:
- Build Cloud Logging filter strings
- Fetch log entries from Google Cloud Logging
- Parse raw log entries into LogEntry models

:example:
    from logging_client import fetch_error_entries, parse_log_entry

    entries = fetch_error_entries(
        project_id="my-project",
        start=datetime(2024, 1, 15, tzinfo=timezone.utc),
        end=datetime(2024, 1, 16, tzinfo=timezone.utc),
        min_severity="ERROR"
    )
    parsed = [parse_log_entry(e) for e in entries]
"""

from datetime import datetime

from google.cloud import logging_v2

from models import LogEntry


def build_error_filter(start: datetime, end: datetime, min_severity: str) -> str:
    """
    Build a Cloud Logging filter string for querying error logs.

    Constructs a filter that includes:
    - Timestamp range (start <= timestamp < end)
    - Minimum severity level
    - Resource types (cloud_run_revision OR cloud_function)

    :param start: Start of the time range (inclusive)
    :param end: End of the time range (exclusive)
    :param min_severity: Minimum severity level (e.g., ERROR, WARNING, INFO)
    :returns: Cloud Logging filter string
    """
    start_iso = start.isoformat()
    end_iso = end.isoformat()

    filter_parts = [
        f'timestamp >= "{start_iso}"',
        f'timestamp < "{end_iso}"',
        f"severity >= {min_severity}",
        '(resource.type="cloud_run_revision" OR resource.type="cloud_function")',
    ]

    return " AND ".join(filter_parts)


def fetch_error_entries(
    project_id: str,
    start: datetime,
    end: datetime,
    min_severity: str,
    max_entries: int = 5000,
) -> list[dict]:
    """
    Fetch error log entries from Cloud Logging.

    Creates a Cloud Logging client and queries for log entries matching
    the specified filter criteria.

    :param project_id: GCP project ID to query
    :param start: Start of the time range (inclusive)
    :param end: End of the time range (exclusive)
    :param min_severity: Minimum severity level (e.g., ERROR, WARNING)
    :param max_entries: Maximum number of entries to return (default: 5000)
    :returns: List of log entry dictionaries
    """
    client = logging_v2.Client(project=project_id)

    filter_str = build_error_filter(start=start, end=end, min_severity=min_severity)

    entries_iterator = client.list_entries(filter_=filter_str, max_results=max_entries)

    result = []
    for entry in entries_iterator:
        if len(result) >= max_entries:
            break
        result.append(entry.to_api_repr())

    return result


def _parse_timestamp(timestamp_str: str) -> datetime:
    """
    Parse a timestamp string into a datetime object.

    Handles various ISO 8601 formats including:
    - Basic format: 2024-01-15T10:30:00Z
    - With microseconds: 2024-01-15T10:30:00.123456Z
    - With nanoseconds: 2024-01-15T10:30:00.123456789Z
    - With timezone offset: 2024-01-15T10:30:00-08:00

    :param timestamp_str: ISO 8601 timestamp string
    :returns: Parsed datetime with timezone info
    """
    # Handle nanoseconds by truncating to microseconds (Python only supports microseconds)
    if "." in timestamp_str:
        # Split at decimal point
        base, frac_and_tz = timestamp_str.split(".", 1)

        # Find where the fractional seconds end
        tz_start = -1
        for i, c in enumerate(frac_and_tz):
            if c in "Z+-":
                tz_start = i
                break

        if tz_start == -1:
            # No timezone info, just fractional seconds
            frac = frac_and_tz[:6].ljust(6, "0")
            timestamp_str = f"{base}.{frac}"
        else:
            # Has timezone info
            frac = frac_and_tz[:tz_start][:6].ljust(6, "0")
            tz = frac_and_tz[tz_start:]
            timestamp_str = f"{base}.{frac}{tz}"

    # Replace Z with +00:00 for compatibility
    if timestamp_str.endswith("Z"):
        timestamp_str = timestamp_str[:-1] + "+00:00"

    return datetime.fromisoformat(timestamp_str)


def _extract_message(entry: dict) -> str:
    """
    Extract the message from a log entry.

    Checks payloads in order of priority:
    1. textPayload - plain text message
    2. jsonPayload["message"] - structured message field
    3. jsonPayload["msg"] - alternative message field
    4. str(jsonPayload) - stringify the entire JSON payload
    5. "" - empty string if no payload

    :param entry: Raw log entry dictionary
    :returns: Extracted message string
    """
    # Priority 1: textPayload
    if "textPayload" in entry:
        return entry["textPayload"]

    # Priority 2-4: jsonPayload variants
    if "jsonPayload" in entry:
        json_payload = entry["jsonPayload"]

        # Priority 2: message field
        if "message" in json_payload:
            return json_payload["message"]

        # Priority 3: msg field
        if "msg" in json_payload:
            return json_payload["msg"]

        # Priority 4: stringify the payload
        return str(json_payload)

    # Priority 5: empty string
    return ""


def _extract_resource_name(resource: dict) -> str:
    """
    Extract the resource name from a log entry's resource field.

    Looks for function_name (Cloud Functions) or service_name (Cloud Run)
    in the resource labels.

    :param resource: Resource dictionary from log entry
    :returns: Resource name, or empty string if not found
    """
    labels = resource.get("labels", {})

    # Check for Cloud Function name
    if "function_name" in labels:
        return labels["function_name"]

    # Check for Cloud Run service name
    if "service_name" in labels:
        return labels["service_name"]

    # Fallback to empty string
    return ""


def parse_log_entry(entry: dict) -> LogEntry:
    """
    Parse a raw Cloud Logging entry dictionary into a LogEntry model.

    Extracts all relevant fields from the raw API representation and
    constructs a structured LogEntry instance.

    :param entry: Raw log entry dictionary from Cloud Logging API
    :returns: Parsed LogEntry model instance
    """
    # Parse timestamp
    timestamp = _parse_timestamp(entry["timestamp"])

    # Extract severity
    severity = entry["severity"]

    # Extract message using priority rules
    message = _extract_message(entry)

    # Extract resource information
    resource = entry.get("resource", {})
    resource_type = resource.get("type", "")
    resource_name = _extract_resource_name(resource)

    # Extract optional trace ID
    trace_id = entry.get("trace")

    # Extract insert ID
    insert_id = entry["insertId"]

    # Extract labels (default to empty dict)
    labels = entry.get("labels", {})

    return LogEntry(
        timestamp=timestamp,
        severity=severity,
        message=message,
        resource_type=resource_type,
        resource_name=resource_name,
        trace_id=trace_id,
        insert_id=insert_id,
        labels=labels,
    )
