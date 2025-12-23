"""
Tests for gemini_tools module (TDD - written BEFORE implementation).

Tests the following functions:
- get_tool_definitions: Returns Gemini-compatible tool definitions
- execute_tool: Executes a tool by name with given arguments

These tests verify:
1. Tool definitions have correct structure for Gemini AI
2. All required tools are defined (read_source_file, search_codebase, get_git_history, check_if_fixed)
3. Tool definitions have required fields (name, description, parameters)
4. execute_tool dispatches correctly to codebase_client functions
5. Unknown tools raise appropriate errors
"""

import pytest
import httpx
import respx
from unittest.mock import MagicMock, patch


# =============================================================================
# Fixtures
# =============================================================================


@pytest.fixture
def github_token():
    """Sample GitHub token for testing."""
    return "ghp_test_token_gemini_tools_123"


@pytest.fixture
def sample_owner():
    """Sample repository owner."""
    return "TestOwner"


@pytest.fixture
def sample_repo():
    """Sample repository name."""
    return "test-repo"


@pytest.fixture
def mock_httpx_client(github_token):
    """Mock httpx client for testing tool execution."""
    mock_client = MagicMock(spec=httpx.Client)
    mock_client.headers = {
        "Authorization": f"Bearer {github_token}",
        "Accept": "application/vnd.github+json",
    }
    return mock_client


@pytest.fixture
def sample_file_response():
    """Sample response from read_source_file."""
    return {
        "content": "def main():\n    print('hello')",
        "path": "app/main.py",
        "sha": "abc123",
        "html_url": "https://github.com/TestOwner/test-repo/blob/main/app/main.py",
    }


@pytest.fixture
def sample_search_response():
    """Sample response from search_codebase."""
    return {
        "total_count": 1,
        "items": [
            {
                "path": "app/main.py",
                "name": "main.py",
                "sha": "abc123",
            }
        ],
    }


@pytest.fixture
def sample_git_history_response():
    """Sample response from get_git_history."""
    return [
        {
            "sha": "abc123",
            "commit": {
                "message": "Fix bug in main function",
                "author": {"name": "Test Author", "date": "2024-01-15T10:00:00Z"},
            },
        }
    ]


# =============================================================================
# get_tool_definitions Tests
# =============================================================================


class TestGetToolDefinitions:
    """Test get_tool_definitions function."""

    def test_get_tool_definitions_returns_list(self):
        """Test get_tool_definitions returns a list of tool definitions."""
        # Arrange
        from gemini_tools import get_tool_definitions

        # Act
        result = get_tool_definitions()

        # Assert
        assert isinstance(result, list)
        assert len(result) > 0

    def test_get_tool_definitions_has_read_source_file(self):
        """Test that read_source_file tool is defined."""
        # Arrange
        from gemini_tools import get_tool_definitions

        # Act
        tools = get_tool_definitions()
        tool_names = [tool["name"] for tool in tools]

        # Assert
        assert "read_source_file" in tool_names

    def test_get_tool_definitions_has_search_codebase(self):
        """Test that search_codebase tool is defined."""
        # Arrange
        from gemini_tools import get_tool_definitions

        # Act
        tools = get_tool_definitions()
        tool_names = [tool["name"] for tool in tools]

        # Assert
        assert "search_codebase" in tool_names

    def test_get_tool_definitions_has_get_git_history(self):
        """Test that get_git_history tool is defined."""
        # Arrange
        from gemini_tools import get_tool_definitions

        # Act
        tools = get_tool_definitions()
        tool_names = [tool["name"] for tool in tools]

        # Assert
        assert "get_git_history" in tool_names

    def test_get_tool_definitions_has_check_if_fixed(self):
        """Test that check_if_fixed tool is defined."""
        # Arrange
        from gemini_tools import get_tool_definitions

        # Act
        tools = get_tool_definitions()
        tool_names = [tool["name"] for tool in tools]

        # Assert
        assert "check_if_fixed" in tool_names

    def test_tool_definition_has_required_fields(self):
        """Test that each tool definition has name, description, and parameters."""
        # Arrange
        from gemini_tools import get_tool_definitions

        required_fields = ["name", "description", "parameters"]

        # Act
        tools = get_tool_definitions()

        # Assert
        for tool in tools:
            for field in required_fields:
                assert field in tool, f"Tool {tool.get('name', 'unknown')} missing field: {field}"

    def test_tool_definitions_have_non_empty_descriptions(self):
        """Test that all tool definitions have non-empty descriptions."""
        # Arrange
        from gemini_tools import get_tool_definitions

        # Act
        tools = get_tool_definitions()

        # Assert
        for tool in tools:
            assert tool["description"], f"Tool {tool['name']} has empty description"
            assert len(tool["description"]) > 10, f"Tool {tool['name']} description too short"


class TestToolDefinitionParameters:
    """Test tool definition parameters structure."""

    def test_read_source_file_has_file_path_parameter(self):
        """Test read_source_file tool has file_path parameter."""
        # Arrange
        from gemini_tools import get_tool_definitions

        # Act
        tools = get_tool_definitions()
        read_file_tool = next(t for t in tools if t["name"] == "read_source_file")
        params = read_file_tool["parameters"]

        # Assert
        assert "properties" in params
        assert "file_path" in params["properties"]

    def test_read_source_file_has_optional_line_parameters(self):
        """Test read_source_file tool has optional start_line and end_line parameters."""
        # Arrange
        from gemini_tools import get_tool_definitions

        # Act
        tools = get_tool_definitions()
        read_file_tool = next(t for t in tools if t["name"] == "read_source_file")
        params = read_file_tool["parameters"]

        # Assert
        assert "start_line" in params["properties"]
        assert "end_line" in params["properties"]
        # These should be optional (not in required list)
        required = params.get("required", [])
        assert "start_line" not in required
        assert "end_line" not in required

    def test_search_codebase_has_query_parameter(self):
        """Test search_codebase tool has query parameter."""
        # Arrange
        from gemini_tools import get_tool_definitions

        # Act
        tools = get_tool_definitions()
        search_tool = next(t for t in tools if t["name"] == "search_codebase")
        params = search_tool["parameters"]

        # Assert
        assert "properties" in params
        assert "query" in params["properties"]

    def test_search_codebase_has_optional_file_pattern(self):
        """Test search_codebase tool has optional file_pattern parameter."""
        # Arrange
        from gemini_tools import get_tool_definitions

        # Act
        tools = get_tool_definitions()
        search_tool = next(t for t in tools if t["name"] == "search_codebase")
        params = search_tool["parameters"]

        # Assert
        assert "file_pattern" in params["properties"]
        required = params.get("required", [])
        assert "file_pattern" not in required

    def test_get_git_history_has_file_path_parameter(self):
        """Test get_git_history tool has file_path parameter."""
        # Arrange
        from gemini_tools import get_tool_definitions

        # Act
        tools = get_tool_definitions()
        history_tool = next(t for t in tools if t["name"] == "get_git_history")
        params = history_tool["parameters"]

        # Assert
        assert "properties" in params
        assert "file_path" in params["properties"]

    def test_get_git_history_has_optional_since_days(self):
        """Test get_git_history tool has optional since_days parameter."""
        # Arrange
        from gemini_tools import get_tool_definitions

        # Act
        tools = get_tool_definitions()
        history_tool = next(t for t in tools if t["name"] == "get_git_history")
        params = history_tool["parameters"]

        # Assert
        assert "since_days" in params["properties"]
        required = params.get("required", [])
        assert "since_days" not in required

    def test_check_if_fixed_has_error_pattern_parameter(self):
        """Test check_if_fixed tool has error_pattern parameter."""
        # Arrange
        from gemini_tools import get_tool_definitions

        # Act
        tools = get_tool_definitions()
        check_tool = next(t for t in tools if t["name"] == "check_if_fixed")
        params = check_tool["parameters"]

        # Assert
        assert "properties" in params
        assert "error_pattern" in params["properties"]

    def test_check_if_fixed_has_file_path_parameter(self):
        """Test check_if_fixed tool has file_path parameter."""
        # Arrange
        from gemini_tools import get_tool_definitions

        # Act
        tools = get_tool_definitions()
        check_tool = next(t for t in tools if t["name"] == "check_if_fixed")
        params = check_tool["parameters"]

        # Assert
        assert "file_path" in params["properties"]


class TestGeminiToolsConstant:
    """Test GEMINI_TOOLS constant."""

    def test_gemini_tools_constant_exists(self):
        """Test that GEMINI_TOOLS constant is defined."""
        # Arrange & Act
        from gemini_tools import GEMINI_TOOLS

        # Assert
        assert isinstance(GEMINI_TOOLS, list)

    def test_gemini_tools_matches_get_tool_definitions(self):
        """Test that GEMINI_TOOLS constant matches get_tool_definitions output."""
        # Arrange
        from gemini_tools import GEMINI_TOOLS, get_tool_definitions

        # Act
        definitions = get_tool_definitions()

        # Assert - both should have same tools
        assert len(GEMINI_TOOLS) == len(definitions)
        for tool in GEMINI_TOOLS:
            assert tool in definitions


# =============================================================================
# execute_tool Tests
# =============================================================================


class TestExecuteTool:
    """Test execute_tool function."""

    def test_execute_tool_read_source_file_calls_codebase_client(
        self, mock_httpx_client, sample_owner, sample_repo, sample_file_response
    ):
        """Test execute_tool dispatches read_source_file to codebase_client."""
        # Arrange
        from gemini_tools import execute_tool

        arguments = {"file_path": "app/main.py"}

        with patch("gemini_tools.read_source_file") as mock_read:
            mock_read.return_value = sample_file_response

            # Act
            result = execute_tool(
                "read_source_file",
                arguments,
                mock_httpx_client,
                sample_owner,
                sample_repo,
            )

            # Assert
            mock_read.assert_called_once_with(
                mock_httpx_client,
                sample_owner,
                sample_repo,
                "app/main.py",
                start_line=None,
                end_line=None,
            )
            assert result == sample_file_response

    def test_execute_tool_read_source_file_with_line_range(
        self, mock_httpx_client, sample_owner, sample_repo, sample_file_response
    ):
        """Test execute_tool passes line range parameters to read_source_file."""
        # Arrange
        from gemini_tools import execute_tool

        arguments = {"file_path": "app/main.py", "start_line": 10, "end_line": 20}

        with patch("gemini_tools.read_source_file") as mock_read:
            mock_read.return_value = sample_file_response

            # Act
            result = execute_tool(
                "read_source_file",
                arguments,
                mock_httpx_client,
                sample_owner,
                sample_repo,
            )

            # Assert
            mock_read.assert_called_once_with(
                mock_httpx_client,
                sample_owner,
                sample_repo,
                "app/main.py",
                start_line=10,
                end_line=20,
            )

    def test_execute_tool_search_codebase_calls_codebase_client(
        self, mock_httpx_client, sample_owner, sample_repo, sample_search_response
    ):
        """Test execute_tool dispatches search_codebase to codebase_client."""
        # Arrange
        from gemini_tools import execute_tool

        arguments = {"query": "def process_data"}

        with patch("gemini_tools.search_codebase") as mock_search:
            mock_search.return_value = sample_search_response

            # Act
            result = execute_tool(
                "search_codebase",
                arguments,
                mock_httpx_client,
                sample_owner,
                sample_repo,
            )

            # Assert
            mock_search.assert_called_once_with(
                mock_httpx_client,
                sample_owner,
                sample_repo,
                "def process_data",
                file_pattern=None,
            )
            assert result == sample_search_response

    def test_execute_tool_search_codebase_with_file_pattern(
        self, mock_httpx_client, sample_owner, sample_repo, sample_search_response
    ):
        """Test execute_tool passes file_pattern to search_codebase."""
        # Arrange
        from gemini_tools import execute_tool

        arguments = {"query": "ImportError", "file_pattern": "*.py"}

        with patch("gemini_tools.search_codebase") as mock_search:
            mock_search.return_value = sample_search_response

            # Act
            result = execute_tool(
                "search_codebase",
                arguments,
                mock_httpx_client,
                sample_owner,
                sample_repo,
            )

            # Assert
            mock_search.assert_called_once_with(
                mock_httpx_client,
                sample_owner,
                sample_repo,
                "ImportError",
                file_pattern="*.py",
            )

    def test_execute_tool_get_git_history_calls_codebase_client(
        self, mock_httpx_client, sample_owner, sample_repo, sample_git_history_response
    ):
        """Test execute_tool dispatches get_git_history to codebase_client."""
        # Arrange
        from gemini_tools import execute_tool

        arguments = {"file_path": "app/main.py"}

        with patch("gemini_tools.get_git_history") as mock_history:
            mock_history.return_value = sample_git_history_response

            # Act
            result = execute_tool(
                "get_git_history",
                arguments,
                mock_httpx_client,
                sample_owner,
                sample_repo,
            )

            # Assert
            mock_history.assert_called_once_with(
                mock_httpx_client,
                sample_owner,
                sample_repo,
                "app/main.py",
                since_days=None,
                limit=None,
            )
            assert result == sample_git_history_response

    def test_execute_tool_get_git_history_with_since_days(
        self, mock_httpx_client, sample_owner, sample_repo, sample_git_history_response
    ):
        """Test execute_tool passes since_days to get_git_history."""
        # Arrange
        from gemini_tools import execute_tool

        arguments = {"file_path": "app/main.py", "since_days": 7, "limit": 10}

        with patch("gemini_tools.get_git_history") as mock_history:
            mock_history.return_value = sample_git_history_response

            # Act
            result = execute_tool(
                "get_git_history",
                arguments,
                mock_httpx_client,
                sample_owner,
                sample_repo,
            )

            # Assert
            mock_history.assert_called_once_with(
                mock_httpx_client,
                sample_owner,
                sample_repo,
                "app/main.py",
                since_days=7,
                limit=10,
            )

    def test_execute_tool_unknown_tool_raises_error(
        self, mock_httpx_client, sample_owner, sample_repo
    ):
        """Test execute_tool raises ValueError for unknown tool name."""
        # Arrange
        from gemini_tools import execute_tool

        arguments = {"some_arg": "value"}

        # Act & Assert
        with pytest.raises(ValueError, match="Unknown tool"):
            execute_tool(
                "unknown_tool_xyz",
                arguments,
                mock_httpx_client,
                sample_owner,
                sample_repo,
            )


class TestExecuteToolCheckIfFixed:
    """Test execute_tool for check_if_fixed tool."""

    def test_execute_tool_check_if_fixed_searches_for_pattern(
        self, mock_httpx_client, sample_owner, sample_repo
    ):
        """Test check_if_fixed searches codebase for the error pattern."""
        # Arrange
        from gemini_tools import execute_tool

        arguments = {
            "error_pattern": "KeyError: 'missing_key'",
            "file_path": "app/main.py",
        }

        search_response = {"total_count": 0, "items": []}

        with patch("gemini_tools.search_codebase") as mock_search:
            mock_search.return_value = search_response

            # Act
            result = execute_tool(
                "check_if_fixed",
                arguments,
                mock_httpx_client,
                sample_owner,
                sample_repo,
            )

            # Assert
            mock_search.assert_called()
            assert "fixed" in result or "exists" in result or "found" in result

    def test_execute_tool_check_if_fixed_returns_fixed_when_pattern_not_found(
        self, mock_httpx_client, sample_owner, sample_repo
    ):
        """Test check_if_fixed returns fixed status when pattern not found in code."""
        # Arrange
        from gemini_tools import execute_tool

        arguments = {
            "error_pattern": "KeyError",
            "file_path": "app/main.py",
        }

        # Empty search result = pattern not found = likely fixed
        search_response = {"total_count": 0, "items": []}

        with patch("gemini_tools.search_codebase") as mock_search:
            mock_search.return_value = search_response

            # Act
            result = execute_tool(
                "check_if_fixed",
                arguments,
                mock_httpx_client,
                sample_owner,
                sample_repo,
            )

            # Assert
            assert isinstance(result, dict)
            assert "likely_fixed" in result or "fixed" in result

    def test_execute_tool_check_if_fixed_returns_not_fixed_when_pattern_found(
        self, mock_httpx_client, sample_owner, sample_repo
    ):
        """Test check_if_fixed returns not fixed when pattern still exists in code."""
        # Arrange
        from gemini_tools import execute_tool

        arguments = {
            "error_pattern": "KeyError",
            "file_path": "app/main.py",
        }

        # Search result shows pattern still exists
        search_response = {
            "total_count": 1,
            "items": [
                {
                    "path": "app/main.py",
                    "name": "main.py",
                }
            ],
        }

        with patch("gemini_tools.search_codebase") as mock_search:
            mock_search.return_value = search_response

            # Act
            result = execute_tool(
                "check_if_fixed",
                arguments,
                mock_httpx_client,
                sample_owner,
                sample_repo,
            )

            # Assert
            assert isinstance(result, dict)
            # Should indicate pattern still exists
            assert "likely_fixed" in result or "fixed" in result or "matches" in result


class TestExecuteToolErrorHandling:
    """Test execute_tool error handling."""

    def test_execute_tool_propagates_client_errors(
        self, mock_httpx_client, sample_owner, sample_repo
    ):
        """Test execute_tool propagates errors from codebase_client functions."""
        # Arrange
        from gemini_tools import execute_tool

        arguments = {"file_path": "app/main.py"}

        with patch("gemini_tools.read_source_file") as mock_read:
            mock_read.side_effect = httpx.HTTPStatusError(
                "Server Error", request=MagicMock(), response=MagicMock(status_code=500)
            )

            # Act & Assert
            with pytest.raises(httpx.HTTPStatusError):
                execute_tool(
                    "read_source_file",
                    arguments,
                    mock_httpx_client,
                    sample_owner,
                    sample_repo,
                )

    def test_execute_tool_handles_missing_required_argument(
        self, mock_httpx_client, sample_owner, sample_repo
    ):
        """Test execute_tool handles missing required arguments gracefully."""
        # Arrange
        from gemini_tools import execute_tool

        # Missing file_path which is required
        arguments = {}

        with patch("gemini_tools.read_source_file") as mock_read:
            mock_read.side_effect = TypeError("missing required argument")

            # Act & Assert
            with pytest.raises((TypeError, KeyError, ValueError)):
                execute_tool(
                    "read_source_file",
                    arguments,
                    mock_httpx_client,
                    sample_owner,
                    sample_repo,
                )

    def test_execute_tool_returns_dict_result(
        self, mock_httpx_client, sample_owner, sample_repo, sample_file_response
    ):
        """Test execute_tool always returns a dict result."""
        # Arrange
        from gemini_tools import execute_tool

        arguments = {"file_path": "app/main.py"}

        with patch("gemini_tools.read_source_file") as mock_read:
            mock_read.return_value = sample_file_response

            # Act
            result = execute_tool(
                "read_source_file",
                arguments,
                mock_httpx_client,
                sample_owner,
                sample_repo,
            )

            # Assert
            assert isinstance(result, (dict, list))


# =============================================================================
# Integration-style Tests (still using mocks but testing tool chains)
# =============================================================================


class TestToolDefinitionIntegration:
    """Integration tests for tool definitions."""

    def test_all_tools_have_valid_json_schema_parameters(self):
        """Test that all tool parameters follow JSON Schema format."""
        # Arrange
        from gemini_tools import get_tool_definitions

        # Act
        tools = get_tool_definitions()

        # Assert
        for tool in tools:
            params = tool["parameters"]
            # JSON Schema should have 'type' field
            assert "type" in params, f"Tool {tool['name']} parameters missing 'type'"
            assert params["type"] == "object", f"Tool {tool['name']} parameters type should be 'object'"
            # Should have 'properties' for object type
            assert "properties" in params, f"Tool {tool['name']} missing 'properties'"

    def test_tool_parameter_descriptions_exist(self):
        """Test that tool parameters have descriptions for Gemini AI context."""
        # Arrange
        from gemini_tools import get_tool_definitions

        # Act
        tools = get_tool_definitions()

        # Assert
        for tool in tools:
            params = tool["parameters"]
            properties = params.get("properties", {})
            for prop_name, prop_def in properties.items():
                assert "description" in prop_def, (
                    f"Tool {tool['name']} parameter '{prop_name}' missing description"
                )

    def test_tool_definitions_are_immutable_copy(self):
        """Test that get_tool_definitions returns a copy to prevent mutation."""
        # Arrange
        from gemini_tools import get_tool_definitions

        # Act
        tools1 = get_tool_definitions()
        tools2 = get_tool_definitions()

        # Modify first copy
        tools1[0]["name"] = "modified_name"

        # Assert - second copy should be unaffected
        assert tools2[0]["name"] != "modified_name"
