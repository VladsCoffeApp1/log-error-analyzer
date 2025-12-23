"""
Tests for Gemini AI client module.

Tests the following functions written TDD-style before implementation:
- build_client: Creates and configures google-genai Client
- build_analysis_prompt: Builds prompt string from ErrorGroup data
- analyze_error_group: Calls Gemini API and returns structured analysis

These tests verify:
1. Client creation with proper configuration
2. Prompt building includes all required information
3. API calls are made with correct parameters
4. Response handling returns proper GeminiIssueAnalysis object
"""

import pytest
from datetime import datetime, timezone
from unittest.mock import MagicMock, patch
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
        canonical_error="RuntimeError: Connection timeout to BigQuery",
    )


@pytest.fixture
def sample_error_group(sample_error_group_key):
    """Create a sample ErrorGroup for testing prompt building."""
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
            "RuntimeError: Connection timeout to BigQuery after 30s",
            "RuntimeError: Connection timeout to BigQuery after 30s (retry 1)",
            "RuntimeError: Connection timeout to BigQuery after 30s (retry 2)",
        ],
        sample_stack_traces=[
            """Traceback (most recent call last):
  File "/app/main.py", line 45, in process_data
    result = client.query(sql)
  File "/app/bigquery.py", line 123, in query
    raise RuntimeError("Connection timeout to BigQuery")
RuntimeError: Connection timeout to BigQuery after 30s""",
            """Traceback (most recent call last):
  File "/app/main.py", line 45, in process_data
    result = client.query(sql)
RuntimeError: Connection timeout to BigQuery after 30s (retry 1)""",
        ],
    )


@pytest.fixture
def sample_error_group_minimal():
    """Create a minimal ErrorGroup with empty samples."""
    from models import ErrorGroup, ErrorGroupKey

    key = ErrorGroupKey(
        service_name="minimal-service",
        canonical_error="ValueError: Invalid input",
    )
    timestamp = datetime(2024, 1, 15, 10, 0, 0, tzinfo=timezone.utc)

    return ErrorGroup(
        key=key,
        fingerprint="000000000000",
        count=1,
        first_seen=timestamp,
        last_seen=timestamp,
        sample_messages=[],
        sample_stack_traces=[],
    )


@pytest.fixture
def mock_genai_client():
    """Create a mock genai.Client for testing."""
    mock_client = MagicMock()
    return mock_client


@pytest.fixture
def sample_gemini_response():
    """Create a sample GeminiIssueAnalysis response data."""
    return {
        "title": "BigQuery Connection Timeout in import-delta",
        "summary": "The import-delta function is experiencing connection timeouts when querying BigQuery.",
        "root_cause": "Network latency or BigQuery service overload causing connection pool exhaustion.",
        "suggested_fix": "Implement exponential backoff retry logic and increase connection timeout.",
        "test_suggestions": "Add integration tests with mock BigQuery responses and timeout simulation.",
        "severity": "high",
        "probable_cause_type": "infrastructure",
        "should_open_issue": True,
        "should_append_comment": False,
        "should_attempt_pr": False,
    }


# =============================================================================
# build_client Tests
# =============================================================================


class TestBuildClient:
    """Test build_client function."""

    def test_build_client_returns_genai_client_instance(self):
        """Test build_client returns a genai.Client instance."""
        # Arrange
        with patch("gemini_client.genai") as mock_genai:
            mock_client_instance = MagicMock()
            mock_genai.Client.return_value = mock_client_instance

            # Act
            from gemini_client import build_client

            result = build_client(api_key="test-api-key")

            # Assert
            assert result == mock_client_instance
            mock_genai.Client.assert_called_once_with(api_key="test-api-key")

    def test_build_client_uses_environment_api_key(self):
        """Test build_client uses API key from environment when not provided explicitly."""
        # Arrange
        with patch("gemini_client.genai") as mock_genai:
            with patch.dict(os.environ, {"GEMINI_API_KEY": "env-api-key"}):
                mock_client_instance = MagicMock()
                mock_genai.Client.return_value = mock_client_instance

                # Act
                from gemini_client import build_client

                result = build_client()

                # Assert
                assert result == mock_client_instance
                mock_genai.Client.assert_called_once_with(api_key="env-api-key")

    def test_build_client_raises_without_api_key(self):
        """Test build_client raises ValueError when no API key is available."""
        # Arrange - ensure no API keys in environment
        with patch.dict(os.environ, {}, clear=True):
            # Remove any existing API key env vars
            env_without_keys = {k: v for k, v in os.environ.items() if k not in ("GEMINI_API_KEY", "GOOGLE_API_KEY")}
            with patch.dict(os.environ, env_without_keys, clear=True):
                # Act & Assert
                from gemini_client import build_client

                with pytest.raises(ValueError, match="No Gemini API key available"):
                    build_client()


# =============================================================================
# build_analysis_prompt Tests
# =============================================================================


class TestBuildAnalysisPrompt:
    """Test build_analysis_prompt function."""

    def test_build_analysis_prompt_includes_service_name(self, sample_error_group):
        """Test prompt includes the service name."""
        # Act
        from gemini_client import build_analysis_prompt

        prompt = build_analysis_prompt(sample_error_group)

        # Assert
        assert "import-delta" in prompt

    def test_build_analysis_prompt_includes_fingerprint(self, sample_error_group):
        """Test prompt includes the error fingerprint."""
        # Act
        from gemini_client import build_analysis_prompt

        prompt = build_analysis_prompt(sample_error_group)

        # Assert
        assert "abc123def456" in prompt

    def test_build_analysis_prompt_includes_count(self, sample_error_group):
        """Test prompt includes the occurrence count."""
        # Act
        from gemini_client import build_analysis_prompt

        prompt = build_analysis_prompt(sample_error_group)

        # Assert
        assert "42" in prompt

    def test_build_analysis_prompt_includes_time_range(self, sample_error_group):
        """Test prompt includes first_seen and last_seen timestamps."""
        # Act
        from gemini_client import build_analysis_prompt

        prompt = build_analysis_prompt(sample_error_group)

        # Assert - should contain both dates in some format
        assert "2024-01-15" in prompt or "2024" in prompt
        # Check time range is indicated
        assert "10:00" in prompt or "first" in prompt.lower()
        assert "14:30" in prompt or "last" in prompt.lower()

    def test_build_analysis_prompt_includes_sample_messages(self, sample_error_group):
        """Test prompt includes sample error messages."""
        # Act
        from gemini_client import build_analysis_prompt

        prompt = build_analysis_prompt(sample_error_group)

        # Assert - at least one sample message should be in prompt
        assert "Connection timeout to BigQuery after 30s" in prompt

    def test_build_analysis_prompt_includes_sample_stack_traces(self, sample_error_group):
        """Test prompt includes sample stack traces."""
        # Act
        from gemini_client import build_analysis_prompt

        prompt = build_analysis_prompt(sample_error_group)

        # Assert - stack trace content should be in prompt
        assert "Traceback" in prompt
        assert "main.py" in prompt or "process_data" in prompt

    def test_build_analysis_prompt_includes_canonical_error(self, sample_error_group):
        """Test prompt includes the canonical error message."""
        # Act
        from gemini_client import build_analysis_prompt

        prompt = build_analysis_prompt(sample_error_group)

        # Assert
        assert "RuntimeError: Connection timeout to BigQuery" in prompt

    def test_build_analysis_prompt_handles_empty_sample_messages(self, sample_error_group_minimal):
        """Test prompt handles ErrorGroup with no sample messages gracefully."""
        # Act
        from gemini_client import build_analysis_prompt

        prompt = build_analysis_prompt(sample_error_group_minimal)

        # Assert - should still produce valid prompt without errors
        assert "minimal-service" in prompt
        assert isinstance(prompt, str)
        assert len(prompt) > 0

    def test_build_analysis_prompt_handles_empty_stack_traces(self, sample_error_group_minimal):
        """Test prompt handles ErrorGroup with no stack traces gracefully."""
        # Act
        from gemini_client import build_analysis_prompt

        prompt = build_analysis_prompt(sample_error_group_minimal)

        # Assert - should still produce valid prompt without errors
        assert "ValueError: Invalid input" in prompt
        assert isinstance(prompt, str)

    def test_build_analysis_prompt_returns_string(self, sample_error_group):
        """Test build_analysis_prompt returns a string."""
        # Act
        from gemini_client import build_analysis_prompt

        prompt = build_analysis_prompt(sample_error_group)

        # Assert
        assert isinstance(prompt, str)
        assert len(prompt) > 100  # Should be substantial prompt


# =============================================================================
# analyze_error_group Tests
# =============================================================================


class TestAnalyzeErrorGroup:
    """Test analyze_error_group function."""

    def test_analyze_error_group_calls_generate_content_with_correct_model(
        self, mock_genai_client, sample_error_group, sample_gemini_response
    ):
        """Test analyze_error_group calls generate_content with specified model."""
        # Arrange
        from models import GeminiIssueAnalysis

        mock_response = MagicMock()
        mock_response.parsed = GeminiIssueAnalysis(**sample_gemini_response)
        mock_genai_client.models.generate_content.return_value = mock_response

        model_name = "gemini-2.5-pro"

        # Act
        from gemini_client import analyze_error_group

        with patch("gemini_client.build_analysis_prompt") as mock_build_prompt:
            mock_build_prompt.return_value = "test prompt"
            result = analyze_error_group(mock_genai_client, model_name, sample_error_group)

        # Assert
        mock_genai_client.models.generate_content.assert_called_once()
        call_kwargs = mock_genai_client.models.generate_content.call_args
        assert call_kwargs.kwargs.get("model") == model_name or model_name in str(call_kwargs)

    def test_analyze_error_group_uses_response_schema(self, mock_genai_client, sample_error_group, sample_gemini_response):
        """Test analyze_error_group uses GeminiIssueAnalysis as response_schema."""
        # Arrange
        from models import GeminiIssueAnalysis

        mock_response = MagicMock()
        mock_response.parsed = GeminiIssueAnalysis(**sample_gemini_response)
        mock_genai_client.models.generate_content.return_value = mock_response

        # Act
        from gemini_client import analyze_error_group

        with patch("gemini_client.build_analysis_prompt") as mock_build_prompt:
            mock_build_prompt.return_value = "test prompt"
            result = analyze_error_group(mock_genai_client, "gemini-2.5-pro", sample_error_group)

        # Assert
        call_kwargs = mock_genai_client.models.generate_content.call_args
        # Check that response_schema or config with response_schema was passed
        assert call_kwargs is not None
        # The config should contain response_schema=GeminiIssueAnalysis
        config = call_kwargs.kwargs.get("config")
        if config:
            assert hasattr(config, "response_schema") or "response_schema" in str(config)

    def test_analyze_error_group_returns_gemini_issue_analysis(self, mock_genai_client, sample_error_group, sample_gemini_response):
        """Test analyze_error_group returns GeminiIssueAnalysis object."""
        # Arrange
        from models import GeminiIssueAnalysis

        mock_response = MagicMock()
        mock_response.parsed = GeminiIssueAnalysis(**sample_gemini_response)
        mock_genai_client.models.generate_content.return_value = mock_response

        # Act
        from gemini_client import analyze_error_group

        with patch("gemini_client.build_analysis_prompt") as mock_build_prompt:
            mock_build_prompt.return_value = "test prompt"
            result = analyze_error_group(mock_genai_client, "gemini-2.5-pro", sample_error_group)

        # Assert
        assert isinstance(result, GeminiIssueAnalysis)

    def test_analyze_error_group_handles_api_response_correctly(self, mock_genai_client, sample_error_group, sample_gemini_response):
        """Test analyze_error_group correctly parses API response fields."""
        # Arrange
        from models import GeminiIssueAnalysis

        expected_analysis = GeminiIssueAnalysis(**sample_gemini_response)
        mock_response = MagicMock()
        mock_response.parsed = expected_analysis
        mock_genai_client.models.generate_content.return_value = mock_response

        # Act
        from gemini_client import analyze_error_group

        with patch("gemini_client.build_analysis_prompt") as mock_build_prompt:
            mock_build_prompt.return_value = "test prompt"
            result = analyze_error_group(mock_genai_client, "gemini-2.5-pro", sample_error_group)

        # Assert - verify all fields are correctly passed through
        assert result.title == "BigQuery Connection Timeout in import-delta"
        assert result.severity == "high"
        assert result.probable_cause_type == "infrastructure"
        assert result.should_open_issue is True
        assert result.should_append_comment is False
        assert result.should_attempt_pr is False

    def test_analyze_error_group_passes_prompt_to_generate_content(self, mock_genai_client, sample_error_group, sample_gemini_response):
        """Test analyze_error_group passes built prompt to generate_content."""
        # Arrange
        from models import GeminiIssueAnalysis

        mock_response = MagicMock()
        mock_response.parsed = GeminiIssueAnalysis(**sample_gemini_response)
        mock_genai_client.models.generate_content.return_value = mock_response

        expected_prompt = "This is the expected prompt content"

        # Act
        from gemini_client import analyze_error_group

        with patch("gemini_client.build_analysis_prompt") as mock_build_prompt:
            mock_build_prompt.return_value = expected_prompt
            result = analyze_error_group(mock_genai_client, "gemini-2.5-pro", sample_error_group)

        # Assert
        call_args = mock_genai_client.models.generate_content.call_args
        # The prompt should be passed as contents parameter
        assert expected_prompt in str(call_args)


# =============================================================================
# Integration-style Tests (still mocked, but testing workflow)
# =============================================================================


class TestGeminiClientIntegration:
    """Integration-style tests for the gemini_client module workflow."""

    def test_full_analysis_workflow(self, sample_error_group, sample_gemini_response):
        """Test the full workflow from ErrorGroup to GeminiIssueAnalysis."""
        # Arrange
        from models import GeminiIssueAnalysis

        with patch("gemini_client.genai") as mock_genai:
            mock_client = MagicMock()
            mock_genai.Client.return_value = mock_client

            mock_response = MagicMock()
            mock_response.parsed = GeminiIssueAnalysis(**sample_gemini_response)
            mock_client.models.generate_content.return_value = mock_response

            # Act
            from gemini_client import build_client, build_analysis_prompt, analyze_error_group

            client = build_client(api_key="test-api-key")
            prompt = build_analysis_prompt(sample_error_group)
            result = analyze_error_group(client, "gemini-2.5-pro", sample_error_group)

            # Assert
            assert client is not None
            assert isinstance(prompt, str)
            assert len(prompt) > 0
            assert isinstance(result, GeminiIssueAnalysis)
            assert result.title is not None
            assert result.severity in ["critical", "high", "medium", "low"]

    def test_analyze_different_severity_levels(self, mock_genai_client, sample_error_group):
        """Test analysis correctly handles different severity levels."""
        from models import GeminiIssueAnalysis

        severity_levels = ["critical", "high", "medium", "low"]

        for severity in severity_levels:
            # Arrange
            response_data = {
                "title": "Test Issue",
                "summary": "Test summary",
                "root_cause": "Test cause",
                "suggested_fix": "Test fix",
                "test_suggestions": "Test suggestions",
                "severity": severity,
                "probable_cause_type": "code",
                "should_open_issue": True,
                "should_append_comment": False,
                "should_attempt_pr": False,
            }
            mock_response = MagicMock()
            mock_response.parsed = GeminiIssueAnalysis(**response_data)
            mock_genai_client.models.generate_content.return_value = mock_response

            # Act
            from gemini_client import analyze_error_group

            with patch("gemini_client.build_analysis_prompt") as mock_build_prompt:
                mock_build_prompt.return_value = "test prompt"
                result = analyze_error_group(mock_genai_client, "gemini-2.5-pro", sample_error_group)

            # Assert
            assert result.severity == severity
