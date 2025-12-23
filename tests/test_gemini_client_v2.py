"""
Tests for Gemini AI client v2 module - Enhanced Tool Calling (TDD).

These tests are written BEFORE implementation and verify:
1. build_analysis_prompt_v2 includes disposition instructions
2. build_analysis_prompt_v2 includes tool usage instructions
3. analyze_error_group_with_tools passes tool definitions to Gemini
4. analyze_error_group_with_tools handles tool call responses
5. analyze_error_group_with_tools returns enhanced v2 analysis
6. analyze_error_group_with_tools handles no tool calls gracefully
7. analyze_error_group_with_tools respects max_tool_rounds limit

Track H: Enhanced Gemini tool calling in log-error-analyzer v2.
"""

import pytest
from datetime import datetime, timezone
from unittest.mock import MagicMock, patch, call
import sys
import os

# Add app directory to path for imports
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "app"))


# =============================================================================
# Fixtures
# =============================================================================


@pytest.fixture
def sample_error_group_key():
    """Create a sample ErrorGroupKey for testing."""
    from models import ErrorGroupKey

    return ErrorGroupKey(
        service_name="import-delta",
        canonical_error="KeyError: 'missing_field' in data processing",
    )


@pytest.fixture
def sample_error_group(sample_error_group_key):
    """Create a sample ErrorGroup for testing v2 prompt building."""
    from models import ErrorGroup

    first_seen = datetime(2024, 1, 15, 10, 0, 0, tzinfo=timezone.utc)
    last_seen = datetime(2024, 1, 15, 14, 30, 0, tzinfo=timezone.utc)

    return ErrorGroup(
        key=sample_error_group_key,
        fingerprint="abc123def456",
        count=42,
        first_seen=first_seen,
        last_seen=last_seen,
        sample_messages=[
            "KeyError: 'missing_field' in data processing at line 45",
            "KeyError: 'missing_field' in data processing at line 45 (retry 1)",
        ],
        sample_stack_traces=[
            """Traceback (most recent call last):
  File "/app/main.py", line 45, in process_data
    value = data['missing_field']
KeyError: 'missing_field'""",
        ],
    )


@pytest.fixture
def mock_genai_client():
    """Create a mock genai.Client for testing."""
    mock_client = MagicMock()
    return mock_client


@pytest.fixture
def mock_httpx_client():
    """Mock httpx client for codebase API calls."""
    mock_client = MagicMock()
    mock_client.headers = {
        "Authorization": "Bearer ghp_test_token",
        "Accept": "application/vnd.github+json",
    }
    return mock_client


@pytest.fixture
def sample_gemini_response_v2():
    """Create a sample GeminiIssueAnalysis response with v2 fields."""
    return {
        "title": "KeyError in import-delta data processing",
        "summary": "The import-delta function encounters KeyError when accessing 'missing_field'.",
        "root_cause": "Missing field validation before accessing dictionary keys.",
        "suggested_fix": "Add .get() with default value or explicit key existence check.",
        "test_suggestions": "Add unit tests for missing field scenarios.",
        "severity": "medium",
        "probable_cause_type": "code",
        "should_open_issue": True,
        "should_append_comment": False,
        "should_attempt_pr": False,
        # v2 fields
        "disposition": "actionable",
        "disposition_reason": "This is a code bug that needs to be fixed.",
        "likely_already_fixed": False,
        "related_files": ["app/main.py", "app/data_processor.py"],
    }


@pytest.fixture
def sample_gemini_response_with_tool_calls():
    """
    Create a mock Gemini response that includes tool calls.

    Simulates Gemini requesting to read a source file before finalizing analysis.
    """
    # First response: Gemini wants to call a tool
    tool_call_response = MagicMock()
    tool_call_response.candidates = [MagicMock()]
    tool_call_response.candidates[0].content = MagicMock()
    tool_call_response.candidates[0].content.parts = [MagicMock()]

    # Set up function_call attribute
    function_call = MagicMock()
    function_call.name = "read_source_file"
    function_call.args = {"file_path": "app/main.py", "start_line": 40, "end_line": 50}
    tool_call_response.candidates[0].content.parts[0].function_call = function_call
    tool_call_response.candidates[0].content.parts[0].text = None

    return tool_call_response


@pytest.fixture
def sample_tool_execution_result():
    """Sample result from executing a tool."""
    return {
        "content": "def process_data(data):\n    value = data['missing_field']\n    return value",
        "path": "app/main.py",
        "sha": "abc123",
        "html_url": "https://github.com/owner/repo/blob/main/app/main.py",
        "start_line": 40,
        "end_line": 50,
    }


@pytest.fixture
def sample_final_response_after_tool(sample_gemini_response_v2):
    """
    Create a mock Gemini final response after tool execution.

    This response contains the actual analysis (no more tool calls).
    """
    from models import GeminiIssueAnalysis

    final_response = MagicMock()
    final_response.parsed = GeminiIssueAnalysis(**sample_gemini_response_v2)
    final_response.candidates = [MagicMock()]
    final_response.candidates[0].content = MagicMock()
    final_response.candidates[0].content.parts = [MagicMock()]
    final_response.candidates[0].content.parts[0].function_call = None
    final_response.candidates[0].content.parts[0].text = "Analysis complete"

    return final_response


# =============================================================================
# build_analysis_prompt_v2 Tests
# =============================================================================


class TestBuildAnalysisPromptV2:
    """Test build_analysis_prompt_v2 function (TDD - tests fail initially)."""

    def test_build_analysis_prompt_v2_includes_disposition_instructions(self, sample_error_group):
        """Test v2 prompt includes instructions for disposition output."""
        # Arrange
        from gemini_client import build_analysis_prompt_v2

        # Act
        prompt = build_analysis_prompt_v2(sample_error_group)

        # Assert - prompt should ask for disposition classification
        assert "disposition" in prompt.lower()
        # Should mention the possible disposition values
        assert any(
            val in prompt.lower()
            for val in ["actionable", "accepted", "temporary", "resolved"]
        )

    def test_build_analysis_prompt_v2_includes_tool_usage_instructions(self, sample_error_group):
        """Test v2 prompt includes instructions for using available tools."""
        # Arrange
        from gemini_client import build_analysis_prompt_v2

        # Act
        prompt = build_analysis_prompt_v2(sample_error_group)

        # Assert - prompt should mention tools are available
        assert "tool" in prompt.lower()
        # Should mention specific tools or tool usage guidance
        assert any(
            tool in prompt.lower()
            for tool in ["read_source_file", "search_codebase", "check_if_fixed", "get_git_history"]
        )

    def test_build_analysis_prompt_v2_includes_related_files_instruction(self, sample_error_group):
        """Test v2 prompt asks for related files in output."""
        # Arrange
        from gemini_client import build_analysis_prompt_v2

        # Act
        prompt = build_analysis_prompt_v2(sample_error_group)

        # Assert
        assert "related_files" in prompt.lower() or "related files" in prompt.lower()

    def test_build_analysis_prompt_v2_includes_likely_fixed_instruction(self, sample_error_group):
        """Test v2 prompt asks to determine if error is likely already fixed."""
        # Arrange
        from gemini_client import build_analysis_prompt_v2

        # Act
        prompt = build_analysis_prompt_v2(sample_error_group)

        # Assert
        assert "likely_already_fixed" in prompt.lower() or "already fixed" in prompt.lower()

    def test_build_analysis_prompt_v2_includes_original_error_info(self, sample_error_group):
        """Test v2 prompt includes all original error information from ErrorGroup."""
        # Arrange
        from gemini_client import build_analysis_prompt_v2

        # Act
        prompt = build_analysis_prompt_v2(sample_error_group)

        # Assert - should include key error information
        assert "import-delta" in prompt
        assert "abc123def456" in prompt
        assert "42" in prompt or "occurrences" in prompt.lower()
        assert "KeyError" in prompt


# =============================================================================
# analyze_error_group_with_tools Tests
# =============================================================================


class TestAnalyzeErrorGroupWithToolsPasses:
    """Test analyze_error_group_with_tools passes tool definitions to Gemini."""

    def test_analyze_error_group_with_tools_passes_tool_definitions(
        self,
        mock_genai_client,
        mock_httpx_client,
        sample_error_group,
        sample_gemini_response_v2,
    ):
        """Test that tool definitions are passed to Gemini generate_content."""
        # Arrange
        from models import GeminiIssueAnalysis

        mock_response = MagicMock()
        mock_response.parsed = GeminiIssueAnalysis(**sample_gemini_response_v2)
        mock_response.candidates = [MagicMock()]
        mock_response.candidates[0].content.parts = [MagicMock()]
        mock_response.candidates[0].content.parts[0].function_call = None
        mock_genai_client.models.generate_content.return_value = mock_response

        owner = "TestOwner"
        repo = "test-repo"
        model_name = "gemini-2.5-pro"

        # Act
        from gemini_client import analyze_error_group_with_tools

        with patch("gemini_client.build_analysis_prompt_v2") as mock_build_prompt:
            mock_build_prompt.return_value = "v2 test prompt"
            result = analyze_error_group_with_tools(
                client=mock_genai_client,
                model_name=model_name,
                group=sample_error_group,
                codebase_client=mock_httpx_client,
                owner=owner,
                repo=repo,
            )

        # Assert - verify generate_content was called with tools parameter
        mock_genai_client.models.generate_content.assert_called()
        call_kwargs = mock_genai_client.models.generate_content.call_args

        # Tools should be passed in the call
        assert call_kwargs is not None
        # Check that 'tools' parameter was included
        config = call_kwargs.kwargs.get("config", {})
        tools_param = call_kwargs.kwargs.get("tools") or (config.get("tools") if isinstance(config, dict) else None)
        assert tools_param is not None or "tools" in str(call_kwargs)


class TestAnalyzeErrorGroupWithToolsHandlesToolCalls:
    """Test analyze_error_group_with_tools handles tool call execution."""

    def test_analyze_error_group_with_tools_handles_tool_calls(
        self,
        mock_genai_client,
        mock_httpx_client,
        sample_error_group,
        sample_gemini_response_with_tool_calls,
        sample_tool_execution_result,
        sample_final_response_after_tool,
        sample_gemini_response_v2,
    ):
        """Test that tool calls from Gemini are executed and results returned."""
        # Arrange
        from models import GeminiIssueAnalysis

        # First call returns tool request, second call returns final analysis
        mock_genai_client.models.generate_content.side_effect = [
            sample_gemini_response_with_tool_calls,
            sample_final_response_after_tool,
        ]

        owner = "TestOwner"
        repo = "test-repo"
        model_name = "gemini-2.5-pro"

        # Act
        from gemini_client import analyze_error_group_with_tools

        with patch("gemini_client.build_analysis_prompt_v2") as mock_build_prompt:
            mock_build_prompt.return_value = "v2 test prompt"
            with patch("gemini_client.execute_tool") as mock_execute:
                mock_execute.return_value = sample_tool_execution_result

                result = analyze_error_group_with_tools(
                    client=mock_genai_client,
                    model_name=model_name,
                    group=sample_error_group,
                    codebase_client=mock_httpx_client,
                    owner=owner,
                    repo=repo,
                )

        # Assert - tool should have been executed
        mock_execute.assert_called_once()
        call_args = mock_execute.call_args
        assert call_args[0][0] == "read_source_file"  # tool name

        # Gemini should have been called twice (initial + after tool result)
        assert mock_genai_client.models.generate_content.call_count == 2

    def test_analyze_error_group_with_tools_returns_tool_result_to_gemini(
        self,
        mock_genai_client,
        mock_httpx_client,
        sample_error_group,
        sample_gemini_response_with_tool_calls,
        sample_tool_execution_result,
        sample_final_response_after_tool,
    ):
        """Test that tool execution results are sent back to Gemini."""
        # Arrange
        mock_genai_client.models.generate_content.side_effect = [
            sample_gemini_response_with_tool_calls,
            sample_final_response_after_tool,
        ]

        owner = "TestOwner"
        repo = "test-repo"
        model_name = "gemini-2.5-pro"

        # Act
        from gemini_client import analyze_error_group_with_tools

        with patch("gemini_client.build_analysis_prompt_v2") as mock_build_prompt:
            mock_build_prompt.return_value = "v2 test prompt"
            with patch("gemini_client.execute_tool") as mock_execute:
                mock_execute.return_value = sample_tool_execution_result

                result = analyze_error_group_with_tools(
                    client=mock_genai_client,
                    model_name=model_name,
                    group=sample_error_group,
                    codebase_client=mock_httpx_client,
                    owner=owner,
                    repo=repo,
                )

        # Assert - second call should include tool result in contents
        second_call = mock_genai_client.models.generate_content.call_args_list[1]
        contents = second_call.kwargs.get("contents") or second_call.args[0] if second_call.args else None
        # The tool result should be included in the conversation
        assert contents is not None


class TestAnalyzeErrorGroupWithToolsReturnsEnhancedAnalysis:
    """Test analyze_error_group_with_tools returns v2 enhanced analysis."""

    def test_analyze_error_group_with_tools_returns_enhanced_analysis(
        self,
        mock_genai_client,
        mock_httpx_client,
        sample_error_group,
        sample_gemini_response_v2,
    ):
        """Test that v2 fields (disposition, related_files) are populated."""
        # Arrange
        from models import GeminiIssueAnalysis

        mock_response = MagicMock()
        mock_response.parsed = GeminiIssueAnalysis(**sample_gemini_response_v2)
        mock_response.candidates = [MagicMock()]
        mock_response.candidates[0].content.parts = [MagicMock()]
        mock_response.candidates[0].content.parts[0].function_call = None
        mock_genai_client.models.generate_content.return_value = mock_response

        owner = "TestOwner"
        repo = "test-repo"
        model_name = "gemini-2.5-pro"

        # Act
        from gemini_client import analyze_error_group_with_tools

        with patch("gemini_client.build_analysis_prompt_v2") as mock_build_prompt:
            mock_build_prompt.return_value = "v2 test prompt"
            result = analyze_error_group_with_tools(
                client=mock_genai_client,
                model_name=model_name,
                group=sample_error_group,
                codebase_client=mock_httpx_client,
                owner=owner,
                repo=repo,
            )

        # Assert - verify v2 fields are populated
        assert isinstance(result, GeminiIssueAnalysis)
        assert result.disposition == "actionable"
        assert result.disposition_reason is not None
        assert result.likely_already_fixed is False
        assert result.related_files == ["app/main.py", "app/data_processor.py"]

    def test_analyze_error_group_with_tools_returns_all_standard_fields(
        self,
        mock_genai_client,
        mock_httpx_client,
        sample_error_group,
        sample_gemini_response_v2,
    ):
        """Test that standard v1 fields are still populated correctly."""
        # Arrange
        from models import GeminiIssueAnalysis

        mock_response = MagicMock()
        mock_response.parsed = GeminiIssueAnalysis(**sample_gemini_response_v2)
        mock_response.candidates = [MagicMock()]
        mock_response.candidates[0].content.parts = [MagicMock()]
        mock_response.candidates[0].content.parts[0].function_call = None
        mock_genai_client.models.generate_content.return_value = mock_response

        owner = "TestOwner"
        repo = "test-repo"
        model_name = "gemini-2.5-pro"

        # Act
        from gemini_client import analyze_error_group_with_tools

        with patch("gemini_client.build_analysis_prompt_v2") as mock_build_prompt:
            mock_build_prompt.return_value = "v2 test prompt"
            result = analyze_error_group_with_tools(
                client=mock_genai_client,
                model_name=model_name,
                group=sample_error_group,
                codebase_client=mock_httpx_client,
                owner=owner,
                repo=repo,
            )

        # Assert - verify standard fields
        assert result.title == "KeyError in import-delta data processing"
        assert result.severity == "medium"
        assert result.probable_cause_type == "code"
        assert result.should_open_issue is True


class TestAnalyzeErrorGroupWithToolsNoToolCalls:
    """Test edge case: Gemini returns analysis without calling any tools."""

    def test_analyze_error_group_with_tools_handles_no_tool_calls(
        self,
        mock_genai_client,
        mock_httpx_client,
        sample_error_group,
        sample_gemini_response_v2,
    ):
        """Test graceful handling when Gemini doesn't use any tools."""
        # Arrange
        from models import GeminiIssueAnalysis

        # Response without any tool calls - direct analysis
        mock_response = MagicMock()
        mock_response.parsed = GeminiIssueAnalysis(**sample_gemini_response_v2)
        mock_response.candidates = [MagicMock()]
        mock_response.candidates[0].content.parts = [MagicMock()]
        mock_response.candidates[0].content.parts[0].function_call = None
        mock_response.candidates[0].content.parts[0].text = "Direct analysis without tools"
        mock_genai_client.models.generate_content.return_value = mock_response

        owner = "TestOwner"
        repo = "test-repo"
        model_name = "gemini-2.5-pro"

        # Act
        from gemini_client import analyze_error_group_with_tools

        with patch("gemini_client.build_analysis_prompt_v2") as mock_build_prompt:
            mock_build_prompt.return_value = "v2 test prompt"
            with patch("gemini_client.execute_tool") as mock_execute:
                result = analyze_error_group_with_tools(
                    client=mock_genai_client,
                    model_name=model_name,
                    group=sample_error_group,
                    codebase_client=mock_httpx_client,
                    owner=owner,
                    repo=repo,
                )

        # Assert - no tools should have been executed
        mock_execute.assert_not_called()
        # But should still return valid analysis
        assert isinstance(result, GeminiIssueAnalysis)
        assert result.title is not None
        # Only one call to generate_content (no tool loop)
        assert mock_genai_client.models.generate_content.call_count == 1


class TestAnalyzeErrorGroupWithToolsMaxRounds:
    """Test max_tool_rounds limit is honored."""

    def test_analyze_error_group_with_tools_respects_max_rounds(
        self,
        mock_genai_client,
        mock_httpx_client,
        sample_error_group,
        sample_gemini_response_with_tool_calls,
        sample_tool_execution_result,
        sample_gemini_response_v2,
    ):
        """Test that tool calling stops after max_tool_rounds iterations."""
        # Arrange
        from models import GeminiIssueAnalysis

        # Gemini keeps requesting tools indefinitely (simulated)
        tool_response = sample_gemini_response_with_tool_calls

        # Final response with analysis
        final_response = MagicMock()
        final_response.parsed = GeminiIssueAnalysis(**sample_gemini_response_v2)
        final_response.candidates = [MagicMock()]
        final_response.candidates[0].content.parts = [MagicMock()]
        final_response.candidates[0].content.parts[0].function_call = None

        # Return tool request 5 times, then final response
        mock_genai_client.models.generate_content.side_effect = [
            tool_response,
            tool_response,
            tool_response,
            tool_response,
            tool_response,
            final_response,
        ]

        owner = "TestOwner"
        repo = "test-repo"
        model_name = "gemini-2.5-pro"
        max_rounds = 3  # Limit to 3 rounds

        # Act
        from gemini_client import analyze_error_group_with_tools

        with patch("gemini_client.build_analysis_prompt_v2") as mock_build_prompt:
            mock_build_prompt.return_value = "v2 test prompt"
            with patch("gemini_client.execute_tool") as mock_execute:
                mock_execute.return_value = sample_tool_execution_result

                result = analyze_error_group_with_tools(
                    client=mock_genai_client,
                    model_name=model_name,
                    group=sample_error_group,
                    codebase_client=mock_httpx_client,
                    owner=owner,
                    repo=repo,
                    max_tool_rounds=max_rounds,
                )

        # Assert - should not exceed max_rounds tool executions
        assert mock_execute.call_count <= max_rounds

    def test_analyze_error_group_with_tools_default_max_rounds(
        self,
        mock_genai_client,
        mock_httpx_client,
        sample_error_group,
        sample_gemini_response_v2,
    ):
        """Test that default max_tool_rounds is reasonable (e.g., 5)."""
        # Arrange
        from models import GeminiIssueAnalysis

        mock_response = MagicMock()
        mock_response.parsed = GeminiIssueAnalysis(**sample_gemini_response_v2)
        mock_response.candidates = [MagicMock()]
        mock_response.candidates[0].content.parts = [MagicMock()]
        mock_response.candidates[0].content.parts[0].function_call = None
        mock_genai_client.models.generate_content.return_value = mock_response

        owner = "TestOwner"
        repo = "test-repo"
        model_name = "gemini-2.5-pro"

        # Act - call without specifying max_tool_rounds
        from gemini_client import analyze_error_group_with_tools
        import inspect

        # Check the function signature for default value
        sig = inspect.signature(analyze_error_group_with_tools)
        params = sig.parameters

        # Assert - max_tool_rounds should have a default value
        assert "max_tool_rounds" in params
        default_value = params["max_tool_rounds"].default
        assert default_value != inspect.Parameter.empty
        assert isinstance(default_value, int)
        assert default_value >= 1  # At least 1 round allowed


class TestAnalyzeErrorGroupWithToolsErrorHandling:
    """Test error handling in tool execution."""

    def test_analyze_error_group_with_tools_handles_tool_execution_error(
        self,
        mock_genai_client,
        mock_httpx_client,
        sample_error_group,
        sample_gemini_response_with_tool_calls,
        sample_final_response_after_tool,
    ):
        """Test graceful handling when tool execution fails."""
        # Arrange
        mock_genai_client.models.generate_content.side_effect = [
            sample_gemini_response_with_tool_calls,
            sample_final_response_after_tool,
        ]

        owner = "TestOwner"
        repo = "test-repo"
        model_name = "gemini-2.5-pro"

        # Act
        from gemini_client import analyze_error_group_with_tools

        with patch("gemini_client.build_analysis_prompt_v2") as mock_build_prompt:
            mock_build_prompt.return_value = "v2 test prompt"
            with patch("gemini_client.execute_tool") as mock_execute:
                # Tool execution fails
                mock_execute.side_effect = ValueError("File not found")

                # Should handle the error and continue (or re-raise appropriately)
                try:
                    result = analyze_error_group_with_tools(
                        client=mock_genai_client,
                        model_name=model_name,
                        group=sample_error_group,
                        codebase_client=mock_httpx_client,
                        owner=owner,
                        repo=repo,
                    )
                    # If it doesn't raise, it should still return an error result to Gemini
                    # and continue the conversation
                    assert result is not None
                except ValueError:
                    # Alternatively, the error might propagate - that's also valid behavior
                    pass

    def test_analyze_error_group_with_tools_handles_unknown_tool_name(
        self,
        mock_genai_client,
        mock_httpx_client,
        sample_error_group,
        sample_final_response_after_tool,
    ):
        """Test handling when Gemini requests an unknown tool."""
        # Arrange
        # Create response with unknown tool
        unknown_tool_response = MagicMock()
        unknown_tool_response.candidates = [MagicMock()]
        unknown_tool_response.candidates[0].content = MagicMock()
        unknown_tool_response.candidates[0].content.parts = [MagicMock()]

        function_call = MagicMock()
        function_call.name = "unknown_nonexistent_tool"
        function_call.args = {"arg": "value"}
        unknown_tool_response.candidates[0].content.parts[0].function_call = function_call
        unknown_tool_response.candidates[0].content.parts[0].text = None

        mock_genai_client.models.generate_content.side_effect = [
            unknown_tool_response,
            sample_final_response_after_tool,
        ]

        owner = "TestOwner"
        repo = "test-repo"
        model_name = "gemini-2.5-pro"

        # Act & Assert
        from gemini_client import analyze_error_group_with_tools

        with patch("gemini_client.build_analysis_prompt_v2") as mock_build_prompt:
            mock_build_prompt.return_value = "v2 test prompt"
            # Should either handle gracefully or raise ValueError
            try:
                result = analyze_error_group_with_tools(
                    client=mock_genai_client,
                    model_name=model_name,
                    group=sample_error_group,
                    codebase_client=mock_httpx_client,
                    owner=owner,
                    repo=repo,
                )
            except ValueError as e:
                assert "unknown" in str(e).lower() or "tool" in str(e).lower()


class TestAnalyzeErrorGroupWithToolsMultipleTools:
    """Test handling multiple tool calls in sequence."""

    def test_analyze_error_group_with_tools_handles_multiple_sequential_tools(
        self,
        mock_genai_client,
        mock_httpx_client,
        sample_error_group,
        sample_gemini_response_v2,
    ):
        """Test execution of multiple tools in sequence."""
        # Arrange
        from models import GeminiIssueAnalysis

        # First tool call: read_source_file
        tool_call_1 = MagicMock()
        tool_call_1.candidates = [MagicMock()]
        tool_call_1.candidates[0].content = MagicMock()
        tool_call_1.candidates[0].content.parts = [MagicMock()]
        fc1 = MagicMock()
        fc1.name = "read_source_file"
        fc1.args = {"file_path": "app/main.py"}
        tool_call_1.candidates[0].content.parts[0].function_call = fc1
        tool_call_1.candidates[0].content.parts[0].text = None

        # Second tool call: check_if_fixed
        tool_call_2 = MagicMock()
        tool_call_2.candidates = [MagicMock()]
        tool_call_2.candidates[0].content = MagicMock()
        tool_call_2.candidates[0].content.parts = [MagicMock()]
        fc2 = MagicMock()
        fc2.name = "check_if_fixed"
        fc2.args = {"error_pattern": "KeyError", "file_path": "app/main.py"}
        tool_call_2.candidates[0].content.parts[0].function_call = fc2
        tool_call_2.candidates[0].content.parts[0].text = None

        # Final response
        final_response = MagicMock()
        final_response.parsed = GeminiIssueAnalysis(**sample_gemini_response_v2)
        final_response.candidates = [MagicMock()]
        final_response.candidates[0].content.parts = [MagicMock()]
        final_response.candidates[0].content.parts[0].function_call = None

        mock_genai_client.models.generate_content.side_effect = [
            tool_call_1,
            tool_call_2,
            final_response,
        ]

        owner = "TestOwner"
        repo = "test-repo"
        model_name = "gemini-2.5-pro"

        # Act
        from gemini_client import analyze_error_group_with_tools

        with patch("gemini_client.build_analysis_prompt_v2") as mock_build_prompt:
            mock_build_prompt.return_value = "v2 test prompt"
            with patch("gemini_client.execute_tool") as mock_execute:
                mock_execute.side_effect = [
                    {"content": "source code here", "path": "app/main.py"},
                    {"likely_fixed": False, "matches_found": 1},
                ]

                result = analyze_error_group_with_tools(
                    client=mock_genai_client,
                    model_name=model_name,
                    group=sample_error_group,
                    codebase_client=mock_httpx_client,
                    owner=owner,
                    repo=repo,
                )

        # Assert - both tools should have been executed
        assert mock_execute.call_count == 2
        # Final result should be valid
        assert isinstance(result, GeminiIssueAnalysis)


# =============================================================================
# Integration-style Tests
# =============================================================================


class TestAnalyzeErrorGroupWithToolsIntegration:
    """Integration-style tests for the v2 workflow."""

    def test_full_v2_analysis_workflow_without_tools(
        self,
        sample_error_group,
        sample_gemini_response_v2,
    ):
        """Test full workflow when Gemini doesn't use tools."""
        # Arrange
        from models import GeminiIssueAnalysis

        with patch("gemini_client.genai") as mock_genai:
            mock_client = MagicMock()
            mock_genai.Client.return_value = mock_client

            mock_response = MagicMock()
            mock_response.parsed = GeminiIssueAnalysis(**sample_gemini_response_v2)
            mock_response.candidates = [MagicMock()]
            mock_response.candidates[0].content.parts = [MagicMock()]
            mock_response.candidates[0].content.parts[0].function_call = None
            mock_client.models.generate_content.return_value = mock_response

            mock_httpx_client = MagicMock()

            # Act
            from gemini_client import (
                build_client,
                build_analysis_prompt_v2,
                analyze_error_group_with_tools,
            )

            client = build_client()
            prompt = build_analysis_prompt_v2(sample_error_group)
            result = analyze_error_group_with_tools(
                client=client,
                model_name="gemini-2.5-pro",
                group=sample_error_group,
                codebase_client=mock_httpx_client,
                owner="TestOwner",
                repo="test-repo",
            )

            # Assert
            assert client is not None
            assert isinstance(prompt, str)
            assert "disposition" in prompt.lower()
            assert isinstance(result, GeminiIssueAnalysis)
            assert result.disposition is not None
            assert result.related_files is not None
