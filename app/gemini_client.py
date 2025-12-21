"""
Gemini AI client module for error analysis.

This module provides functions for interacting with Google's Gemini AI
to analyze error groups and generate structured issue analysis.

Functions:
- build_client: Creates and configures google-genai Client
- build_analysis_prompt: Builds prompt string from ErrorGroup data
- analyze_error_group: Calls Gemini API and returns structured analysis
"""

from google import genai

from models import ErrorGroup, GeminiIssueAnalysis


def build_client() -> genai.Client:
    """
    Create and return a configured Gemini AI client.

    Uses Vertex AI configuration for authentication in GCP environments.

    :returns: Configured genai.Client instance
    """
    return genai.Client()


def build_analysis_prompt(group: ErrorGroup) -> str:
    """
    Build a detailed analysis prompt from an ErrorGroup.

    Creates a structured prompt including all relevant error information
    for Gemini AI to analyze and categorize.

    :param group: The ErrorGroup containing error data to analyze
    :returns: Formatted prompt string for Gemini AI
    """
    # Format timestamps
    first_seen_str = group.first_seen.strftime("%Y-%m-%d %H:%M:%S UTC")
    last_seen_str = group.last_seen.strftime("%Y-%m-%d %H:%M:%S UTC")

    # Build sample messages section
    sample_messages_section = ""
    if group.sample_messages:
        messages_list = "\n".join(f"  {i + 1}. {msg}" for i, msg in enumerate(group.sample_messages))
        sample_messages_section = f"""
## Sample Error Messages
{messages_list}
"""
    else:
        sample_messages_section = """
## Sample Error Messages
No sample messages available.
"""

    # Build stack traces section
    stack_traces_section = ""
    if group.sample_stack_traces:
        traces = "\n\n---\n\n".join(group.sample_stack_traces)
        stack_traces_section = f"""
## Sample Stack Traces
{traces}
"""
    else:
        stack_traces_section = """
## Sample Stack Traces
No stack traces available.
"""

    prompt = f"""Analyze the following error group and provide a structured analysis.

## Error Group Details

- **Service Name**: {group.key.service_name}
- **Fingerprint**: {group.fingerprint}
- **Occurrences**: {group.count}
- **Time Range**: {first_seen_str} to {last_seen_str}
  - First seen: {first_seen_str}
  - Last seen: {last_seen_str}

## Canonical Error
{group.key.canonical_error}
{sample_messages_section}{stack_traces_section}
## Instructions

Based on the above error information, please provide:
1. A concise title for a GitHub issue
2. A summary of what's happening
3. Analysis of the root cause
4. Suggested fix or remediation steps
5. Test suggestions to prevent regression
6. Severity assessment (critical, high, medium, or low)
7. The probable cause type (code, infrastructure, configuration, external_service, etc.)
8. Whether to open a new GitHub issue
9. Whether to append a comment to an existing issue
10. Whether to attempt an automated PR (for simple fixes)

Respond with structured JSON matching the GeminiIssueAnalysis schema.
"""

    return prompt


def analyze_error_group(client: genai.Client, model_name: str, group: ErrorGroup) -> GeminiIssueAnalysis:
    """
    Analyze an error group using Gemini AI.

    Builds a prompt from the error group and calls the Gemini API
    with structured JSON output using the GeminiIssueAnalysis schema.

    :param client: Configured genai.Client instance
    :param model_name: Name of the Gemini model to use (e.g., "gemini-2.5-pro")
    :param group: The ErrorGroup to analyze
    :returns: Structured GeminiIssueAnalysis with AI-generated insights
    """
    prompt = build_analysis_prompt(group)

    response = client.models.generate_content(
        model=model_name,
        contents=prompt,
        config={
            "response_mime_type": "application/json",
            "response_schema": GeminiIssueAnalysis,
        },
    )

    return response.parsed
