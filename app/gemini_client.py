"""
Gemini AI client module for error analysis.

This module provides functions for interacting with Google's Gemini AI
to analyze error groups and generate structured issue analysis.

Functions:
- build_client: Creates and configures google-genai Client
- build_analysis_prompt: Builds prompt string from ErrorGroup data
- build_analysis_prompt_v2: Enhanced prompt with v2 fields (disposition, tools, etc.)
- analyze_error_group: Calls Gemini API and returns structured analysis
- analyze_error_group_with_tools: Calls Gemini with tool calling support (v2)
"""

import json
import os

import httpx
from google import genai
from google.genai import types
from loguru import logger as log

from gemini_tools import execute_tool, get_tool_definitions
from models import ErrorGroup, GeminiIssueAnalysis


def build_client(api_key: str | None = None) -> genai.Client:
    """
    Create and return a configured Gemini AI client.

    Priority order:
    1. Explicit api_key parameter
    2. GEMINI_API_KEY or GOOGLE_API_KEY environment variable

    :param api_key: Gemini API key (optional, checks env if not provided)
    :returns: Configured genai.Client instance
    :raises ValueError: If no API key is available
    """
    # Priority 1: Explicit API key parameter
    if api_key:
        log.info("Using Gemini client with provided API key")
        return genai.Client(api_key=api_key)

    # Priority 2: Check environment for API key
    env_api_key = os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY")
    if env_api_key:
        log.info("Using Gemini client with API key from environment")
        return genai.Client(api_key=env_api_key)

    raise ValueError("No Gemini API key available. Set GEMINI_API_KEY or pass api_key parameter.")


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


def build_analysis_prompt_v2(group: ErrorGroup) -> str:
    """
    Build an enhanced analysis prompt with v2 fields and tool instructions.

    Creates a structured prompt including all error information plus instructions
    for disposition classification, tool usage, and v2 output fields.

    :param group: The ErrorGroup containing error data to analyze
    :returns: Formatted v2 prompt string for Gemini AI with tool instructions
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
## Available Tools

You have access to the following tools to investigate this error. Use them to gather more context before providing your analysis:

1. **read_source_file** - Read source code from the repository to examine the actual code causing errors
2. **search_codebase** - Search for patterns, function names, or error messages in the codebase
3. **get_git_history** - Get recent commit history for a file to identify recent changes
4. **check_if_fixed** - Check if an error pattern still exists in the codebase

Use these tools to:
- Read the source files mentioned in stack traces
- Search for related code patterns
- Check recent changes that might have introduced the bug
- Determine if the error has likely already been fixed

## Instructions

Based on the error information and any tool results, please provide:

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

### V2 Fields (Required)

11. **disposition** - Classify this error as one of:
    - "actionable" - Error requires action/investigation
    - "accepted" - Error is acknowledged and accepted (known limitation)
    - "temporary" - Error is transient and expected to resolve
    - "resolved" - Error has been fixed

12. **disposition_reason** - Explain why you chose the disposition classification

13. **likely_already_fixed** - Based on tool results or analysis, is this error likely already fixed in the current codebase? (true/false)

14. **related_files** - List of file paths likely related to this error (from stack traces, tool results, or analysis)

Respond with structured JSON matching the GeminiIssueAnalysis schema.
"""

    return prompt


def _parse_gemini_analysis_response(response) -> GeminiIssueAnalysis:
    """
    Parse Gemini response text into GeminiIssueAnalysis.

    When using function calling, we cannot use structured JSON output (response_mime_type).
    Instead, we parse the text response manually.

    :param response: Gemini API response object
    :returns: Parsed GeminiIssueAnalysis object
    :raises ValueError: If response cannot be parsed as valid JSON
    """
    # Check if response has a parsed attribute (for backward compatibility in tests)
    if hasattr(response, "parsed") and response.parsed is not None:
        return response.parsed

    # Extract text from response
    if not response.candidates or not response.candidates[0].content or not response.candidates[0].content.parts:
        raise ValueError("Empty response from Gemini")

    text = ""
    for part in response.candidates[0].content.parts:
        if hasattr(part, "text") and part.text:
            text += part.text

    if not text:
        raise ValueError("No text content in Gemini response")

    # Parse JSON from text (handle potential markdown code blocks)
    text = text.strip()
    if text.startswith("```json"):
        text = text[7:]  # Remove ```json
    elif text.startswith("```"):
        text = text[3:]  # Remove ```

    if text.endswith("```"):
        text = text[:-3]  # Remove trailing ```

    text = text.strip()

    try:
        data = json.loads(text)
    except json.JSONDecodeError as e:
        log.error(f"Failed to parse Gemini response as JSON: {e}")
        log.debug(f"Response text was: {text[:500]}...")
        raise ValueError(f"Failed to parse Gemini response as JSON: {e}")

    return GeminiIssueAnalysis(**data)


def analyze_error_group_with_tools(
    client: genai.Client,
    model_name: str,
    group: ErrorGroup,
    codebase_client: httpx.Client | None = None,
    owner: str | None = None,
    repo: str | None = None,
    max_tool_rounds: int = 5,
) -> GeminiIssueAnalysis:
    """
    Analyze an error group using Gemini AI with tool calling support.

    This v2 function enables Gemini to call tools (read_source_file, search_codebase,
    etc.) to gather more context before providing its analysis.

    Note: When using function calling, we cannot use response_mime_type='application/json'
    as Gemini API does not support this combination. Instead, we parse the final
    text response manually.

    :param client: Configured genai.Client instance
    :param model_name: Name of the Gemini model to use (e.g., "gemini-2.5-pro")
    :param group: The ErrorGroup to analyze
    :param codebase_client: Optional httpx client for GitHub API calls
    :param owner: Repository owner (user or organization)
    :param repo: Repository name
    :param max_tool_rounds: Maximum number of tool calling rounds (default: 5)
    :returns: Structured GeminiIssueAnalysis with AI-generated insights including v2 fields
    :raises ValueError: If an unknown tool is requested or tool execution fails
    """
    prompt = build_analysis_prompt_v2(group)
    tools = get_tool_definitions()

    # Build initial contents
    contents = [types.Content(role="user", parts=[types.Part.from_text(text=prompt)])]

    # Config for tool calling - cannot use response_mime_type with tools
    # See: https://ai.google.dev/gemini-api/docs/function-calling
    tool_config = {
        "tools": tools,
    }

    tool_round = 0
    while tool_round < max_tool_rounds:
        # Call Gemini with tools (no response_mime_type or response_schema)
        response = client.models.generate_content(
            model=model_name,
            contents=contents,
            config=tool_config,
        )

        # Check if response contains a tool call
        if response.candidates and response.candidates[0].content and response.candidates[0].content.parts:
            part = response.candidates[0].content.parts[0]

            # Check if this is a function call
            if hasattr(part, "function_call") and part.function_call is not None:
                function_call = part.function_call
                tool_name = function_call.name
                tool_args = dict(function_call.args) if function_call.args else {}

                # Execute the tool (first arg positional for test compatibility)
                tool_result = execute_tool(
                    tool_name,
                    tool_args,
                    codebase_client,
                    owner,
                    repo,
                )

                # Add assistant's tool call to conversation
                contents.append(
                    types.Content(
                        role="model",
                        parts=[types.Part.from_function_call(name=tool_name, args=tool_args)],
                    )
                )

                # Add tool result to conversation
                contents.append(
                    types.Content(
                        role="user",
                        parts=[
                            types.Part.from_function_response(
                                name=tool_name,
                                response={"result": json.dumps(tool_result) if isinstance(tool_result, dict) else tool_result},
                            )
                        ],
                    )
                )

                tool_round += 1
                continue

        # No tool call - parse and return the response
        return _parse_gemini_analysis_response(response)

    # Max rounds reached - make one final call without tools to get final analysis
    final_response = client.models.generate_content(
        model=model_name,
        contents=contents,
        config=tool_config,
    )

    return _parse_gemini_analysis_response(final_response)
