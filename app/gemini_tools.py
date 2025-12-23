"""
Gemini AI Tool Definitions for Log Error Analyzer.

This module provides tool definitions compatible with Gemini AI function calling,
and an executor to dispatch tool calls to the appropriate codebase_client functions.

Tools defined:
- read_source_file: Read source code from a repository
- search_codebase: Search for patterns in the codebase
- get_git_history: Get commit history for a file
- check_if_fixed: Check if an error pattern has been fixed
"""

from google.genai import types

from codebase_client import get_git_history, read_source_file, search_codebase

# =============================================================================
# Tool Definitions for Gemini AI
# =============================================================================

# Raw dict definitions - used by execute_tool for dispatching
GEMINI_TOOLS: list[dict] = [
    {
        "name": "read_source_file",
        "description": "Read source code file content from the repository. Use this to examine the actual code that may be causing errors.",
        "parameters": {
            "type": "object",
            "properties": {
                "file_path": {
                    "type": "string",
                    "description": "Path to the file within the repository (e.g., 'app/main.py' or 'src/utils/helpers.py')",
                },
                "start_line": {
                    "type": "integer",
                    "description": "Optional starting line number (1-indexed) to read from. Useful for focusing on specific code sections.",
                },
                "end_line": {
                    "type": "integer",
                    "description": "Optional ending line number (inclusive) to read to. Combined with start_line to extract specific code ranges.",
                },
            },
            "required": ["file_path"],
        },
    },
    {
        "name": "search_codebase",
        "description": "Search for code patterns, function names, error messages, or any text within the repository codebase.",
        "parameters": {
            "type": "object",
            "properties": {
                "query": {
                    "type": "string",
                    "description": "Search query string to find in the codebase (e.g., 'def process_data', 'ImportError', 'TODO')",
                },
                "file_pattern": {
                    "type": "string",
                    "description": "Optional file pattern filter to narrow search (e.g., '*.py' for Python files, '*.js' for JavaScript)",
                },
            },
            "required": ["query"],
        },
    },
    {
        "name": "get_git_history",
        "description": "Get git commit history for a specific file to understand recent changes that may have introduced bugs.",
        "parameters": {
            "type": "object",
            "properties": {
                "file_path": {
                    "type": "string",
                    "description": "Path to the file to get commit history for (e.g., 'app/main.py')",
                },
                "since_days": {
                    "type": "integer",
                    "description": "Optional number of days to look back in history (e.g., 7 for last week, 30 for last month)",
                },
                "limit": {
                    "type": "integer",
                    "description": "Optional maximum number of commits to return (default: all commits in timeframe)",
                },
            },
            "required": ["file_path"],
        },
    },
    {
        "name": "check_if_fixed",
        "description": "Check if a specific error pattern still exists in the codebase, indicating whether the bug may have been fixed.",
        "parameters": {
            "type": "object",
            "properties": {
                "error_pattern": {
                    "type": "string",
                    "description": "The error pattern or message to search for (e.g., 'KeyError', 'NoneType has no attribute')",
                },
                "file_path": {
                    "type": "string",
                    "description": "Path to the file where the error was originally found (e.g., 'app/main.py')",
                },
            },
            "required": ["error_pattern", "file_path"],
        },
    },
]


def _build_schema_property(prop_def: dict) -> types.Schema:
    """
    Build a types.Schema from a property definition dict.

    :param prop_def: Property definition dict with type, description, etc.
    :returns: types.Schema object for the property
    """
    type_mapping = {
        "string": types.Type.STRING,
        "integer": types.Type.INTEGER,
        "number": types.Type.NUMBER,
        "boolean": types.Type.BOOLEAN,
        "object": types.Type.OBJECT,
        "array": types.Type.ARRAY,
    }

    schema_type = type_mapping.get(prop_def.get("type", "string"), types.Type.STRING)

    return types.Schema(
        type=schema_type,
        description=prop_def.get("description", ""),
    )


def _build_function_declaration(tool_def: dict) -> types.FunctionDeclaration:
    """
    Build a types.FunctionDeclaration from a tool definition dict.

    :param tool_def: Tool definition dict with name, description, parameters
    :returns: types.FunctionDeclaration object
    """
    params = tool_def.get("parameters", {})
    properties = params.get("properties", {})
    required = params.get("required", [])

    # Build Schema properties
    schema_properties = {prop_name: _build_schema_property(prop_def) for prop_name, prop_def in properties.items()}

    return types.FunctionDeclaration(
        name=tool_def["name"],
        description=tool_def["description"],
        parameters=types.Schema(
            type=types.Type.OBJECT,
            properties=schema_properties,
            required=required,
        ),
    )


def get_tool_definitions() -> list[types.Tool]:
    """
    Return Gemini-compatible tool definitions using types.Tool format.

    Converts the raw dict definitions to types.Tool with FunctionDeclaration objects
    that are compatible with the google-genai SDK.

    :returns: List of types.Tool objects for Gemini AI function calling
    """
    function_declarations = [_build_function_declaration(tool_def) for tool_def in GEMINI_TOOLS]

    return [types.Tool(function_declarations=function_declarations)]


def execute_tool(
    tool_name: str,
    arguments: dict,
    client,
    owner: str,
    repo: str,
) -> dict | list:
    """
    Execute a tool by name with the given arguments.

    Dispatches tool calls to the appropriate codebase_client functions.

    :param tool_name: Name of the tool to execute (must be one of the defined tools)
    :param arguments: Dictionary of arguments to pass to the tool
    :param client: Configured httpx client for GitHub API calls
    :param owner: Repository owner (user or organization)
    :param repo: Repository name
    :returns: Result from the tool execution (dict or list depending on tool)
    :raises ValueError: If tool_name is not a recognized tool
    """
    if tool_name == "read_source_file":
        file_path = arguments["file_path"]
        start_line = arguments.get("start_line")
        end_line = arguments.get("end_line")
        return read_source_file(
            client,
            owner,
            repo,
            file_path,
            start_line=start_line,
            end_line=end_line,
        )

    elif tool_name == "search_codebase":
        query = arguments["query"]
        file_pattern = arguments.get("file_pattern")
        return search_codebase(
            client,
            owner,
            repo,
            query,
            file_pattern=file_pattern,
        )

    elif tool_name == "get_git_history":
        file_path = arguments["file_path"]
        since_days = arguments.get("since_days")
        limit = arguments.get("limit")
        return get_git_history(
            client,
            owner,
            repo,
            file_path,
            since_days=since_days,
            limit=limit,
        )

    elif tool_name == "check_if_fixed":
        error_pattern = arguments["error_pattern"]
        file_path = arguments.get("file_path")

        # Search for the error pattern in the codebase
        search_result = search_codebase(
            client,
            owner,
            repo,
            error_pattern,
            file_pattern=None,
        )

        # Determine if the error is likely fixed based on search results
        total_count = search_result.get("total_count", 0)
        matches = search_result.get("items", [])

        is_fixed = total_count == 0

        return {
            "likely_fixed": is_fixed,
            "fixed": is_fixed,  # Alias for convenience
            "matches_found": total_count,
            "file_path": file_path,
            "error_pattern": error_pattern,
            "matches": matches,
        }

    else:
        raise ValueError(f"Unknown tool: {tool_name}")
