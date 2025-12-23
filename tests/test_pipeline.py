"""
Tests for run_daily_log_analysis orchestration function in pipeline.py.

TDD tests written BEFORE implementation. These tests verify:
- run_daily_log_analysis: Orchestrates the full daily log analysis pipeline

The orchestration function (v2):
1. Computes time window using get_error_time_window()
2. Calls fetch_error_entries to get logs
3. Calls parse_log_entry for each entry
4. Calls group_errors to group entries
5. Calls ensure_table_exists() for BigQuery tracking table
6. Calls bulk_get_tracking() for existing tracking records
7. For each ErrorGroup:
   - Calls triage() to determine action
   - If ANALYZE_NEW/ANALYZE_REGRESSION: Calls analyze_error_group with Gemini
   - If should_open_issue or should_append_comment:
     - Calls find_existing_issue_by_fingerprint
     - If found and should_append_comment: append_comment_to_issue
     - If not found and should_open_issue: create_issue with formatted body
   - Calls upsert_tracking() to update BigQuery
8. Returns summary dict with: logs_fetched, groups_found, issues_created, issues_updated

These tests follow Arrange-Act-Assert (AAA) pattern and cover:
1. Happy path scenarios
2. Edge cases (empty inputs, no issues to create)
3. Error conditions (Gemini failures)
4. Time window computation
5. Issue creation and update logic
"""

import pytest
from datetime import datetime, timezone, timedelta
from unittest.mock import MagicMock, patch
from freezegun import freeze_time
import sys
import os

# Add app directory to path for imports
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "app"))

# Import TriageResult for v2 mocking
from models import TriageResult


# =============================================================================
# Fixtures
# =============================================================================


@pytest.fixture
def mock_settings():
    """Create a mock Settings object for testing (v2 compatible)."""
    settings = MagicMock()
    settings.project_id = "test-project"
    settings.log_lookback_hours = 24
    settings.log_skip_recent_hours = 1  # v2: skip recent hour
    settings.log_severity_min = "ERROR"
    settings.gemini_model = "gemini-2.5-flash"
    settings.github_token = "ghp_test_token_abc123"
    settings.github_repo_owner = "TestOwner"
    settings.github_repo_name = "test-repo"
    # v2: BigQuery tracking config
    settings.bigquery_dataset = "error_tracking"
    settings.bigquery_error_table = "error_tracking"
    settings.max_analyses_per_run = 10  # v2: cost control limit
    return settings


@pytest.fixture
def sample_raw_log_entries():
    """Create sample raw log entries as returned by fetch_error_entries."""
    return [
        {
            "timestamp": "2024-01-15T10:30:00Z",
            "severity": "ERROR",
            "textPayload": "RuntimeError: Connection timeout to BigQuery",
            "resource": {
                "type": "cloud_function",
                "labels": {"function_name": "import-delta"},
            },
            "insertId": "id1",
        },
        {
            "timestamp": "2024-01-15T11:00:00Z",
            "severity": "ERROR",
            "textPayload": "RuntimeError: Connection timeout to BigQuery",
            "resource": {
                "type": "cloud_function",
                "labels": {"function_name": "import-delta"},
            },
            "insertId": "id2",
        },
        {
            "timestamp": "2024-01-15T12:00:00Z",
            "severity": "ERROR",
            "textPayload": "ValueError: Invalid data format",
            "resource": {
                "type": "cloud_function",
                "labels": {"function_name": "import-gps"},
            },
            "insertId": "id3",
        },
    ]


@pytest.fixture
def sample_log_entries():
    """Create sample LogEntry objects."""
    from models import LogEntry

    return [
        LogEntry(
            timestamp=datetime(2024, 1, 15, 10, 30, 0, tzinfo=timezone.utc),
            severity="ERROR",
            message="RuntimeError: Connection timeout to BigQuery",
            resource_type="cloud_function",
            resource_name="import-delta",
            insert_id="id1",
            labels={"function_name": "import-delta"},
        ),
        LogEntry(
            timestamp=datetime(2024, 1, 15, 11, 0, 0, tzinfo=timezone.utc),
            severity="ERROR",
            message="RuntimeError: Connection timeout to BigQuery",
            resource_type="cloud_function",
            resource_name="import-delta",
            insert_id="id2",
            labels={"function_name": "import-delta"},
        ),
        LogEntry(
            timestamp=datetime(2024, 1, 15, 12, 0, 0, tzinfo=timezone.utc),
            severity="ERROR",
            message="ValueError: Invalid data format",
            resource_type="cloud_function",
            resource_name="import-gps",
            insert_id="id3",
            labels={"function_name": "import-gps"},
        ),
    ]


@pytest.fixture
def sample_error_groups():
    """Create sample ErrorGroup objects."""
    from models import ErrorGroup, ErrorGroupKey

    group1_key = ErrorGroupKey(
        service_name="import-delta",
        canonical_error="RuntimeError: Connection timeout to BigQuery",
    )
    group2_key = ErrorGroupKey(
        service_name="import-gps",
        canonical_error="ValueError: Invalid data format",
    )

    timestamp = datetime(2024, 1, 15, 10, 0, 0, tzinfo=timezone.utc)

    return [
        ErrorGroup(
            key=group1_key,
            fingerprint="abc123def456",
            count=2,
            first_seen=timestamp,
            last_seen=timestamp + timedelta(hours=1),
            sample_messages=["RuntimeError: Connection timeout to BigQuery"],
            sample_stack_traces=[],
        ),
        ErrorGroup(
            key=group2_key,
            fingerprint="def789abc012",
            count=1,
            first_seen=timestamp + timedelta(hours=2),
            last_seen=timestamp + timedelta(hours=2),
            sample_messages=["ValueError: Invalid data format"],
            sample_stack_traces=[],
        ),
    ]


@pytest.fixture
def sample_gemini_analysis_open_issue():
    """Create a sample GeminiIssueAnalysis that suggests opening an issue."""
    from models import GeminiIssueAnalysis

    return GeminiIssueAnalysis(
        title="BigQuery Connection Timeout in import-delta",
        summary="Connection timeouts occurring when querying BigQuery.",
        root_cause="Network latency or connection pool exhaustion.",
        suggested_fix="Implement retry logic with exponential backoff.",
        test_suggestions="Add integration tests with mock timeouts.",
        severity="high",
        probable_cause_type="infrastructure",
        should_open_issue=True,
        should_append_comment=False,
        should_attempt_pr=False,
    )


@pytest.fixture
def sample_gemini_analysis_append_comment():
    """Create a sample GeminiIssueAnalysis that suggests appending a comment."""
    from models import GeminiIssueAnalysis

    return GeminiIssueAnalysis(
        title="Known Issue: Data Format Error",
        summary="This is a recurrence of a known issue.",
        root_cause="Invalid JSON in input data.",
        suggested_fix="Add input validation.",
        test_suggestions="Add tests for malformed JSON.",
        severity="medium",
        probable_cause_type="data",
        should_open_issue=False,
        should_append_comment=True,
        should_attempt_pr=False,
    )


@pytest.fixture
def sample_gemini_analysis_no_action():
    """Create a sample GeminiIssueAnalysis that suggests no action."""
    from models import GeminiIssueAnalysis

    return GeminiIssueAnalysis(
        title="Transient Error",
        summary="This appears to be a transient error.",
        root_cause="Temporary network glitch.",
        suggested_fix="No fix needed, resolved automatically.",
        test_suggestions="Monitor for recurrence.",
        severity="low",
        probable_cause_type="infrastructure",
        should_open_issue=False,
        should_append_comment=False,
        should_attempt_pr=False,
    )


@pytest.fixture
def sample_existing_issue():
    """Create a sample existing GitHub issue."""
    return {
        "id": 123456789,
        "number": 42,
        "title": "BigQuery Connection Timeout in import-delta",
        "body": "Error fingerprint: abc123def456\n\nDetails here...",
        "state": "open",
        "html_url": "https://github.com/TestOwner/test-repo/issues/42",
    }


@pytest.fixture
def sample_created_issue():
    """Create a sample newly created GitHub issue."""
    return {
        "id": 999999999,
        "number": 100,
        "title": "BigQuery Connection Timeout in import-delta",
        "body": "Error fingerprint: abc123def456\n\n...",
        "state": "open",
        "html_url": "https://github.com/TestOwner/test-repo/issues/100",
    }


@pytest.fixture
def sample_created_comment():
    """Create a sample newly created GitHub comment."""
    return {
        "id": 888888888,
        "body": "New occurrence detected...",
        "html_url": "https://github.com/TestOwner/test-repo/issues/42#issuecomment-888888888",
    }


# =============================================================================
# Test 1: run_daily_log_analysis computes correct time window
# =============================================================================


class TestTimeWindowComputation:
    """Test run_daily_log_analysis computes correct time window."""

    @freeze_time("2024-01-15T14:00:00Z")
    @patch("pipeline.get_error_time_window")
    @patch("pipeline.fetch_error_entries")
    @patch("pipeline.build_github_client")
    @patch("pipeline.build_client")
    def test_computes_end_time_as_now(self, mock_build_gemini, mock_build_github, mock_fetch, mock_get_time_window, mock_settings):
        """Test end time is set to current time (now) via get_error_time_window."""
        from pipeline import run_daily_log_analysis

        # Arrange
        expected_end = datetime(2024, 1, 15, 14, 0, 0, tzinfo=timezone.utc)
        expected_start = datetime(2024, 1, 14, 14, 0, 0, tzinfo=timezone.utc)
        mock_get_time_window.return_value = (expected_start, expected_end)
        mock_fetch.return_value = []
        mock_settings.log_lookback_hours = 24

        # Act
        run_daily_log_analysis(mock_settings)

        # Assert
        call_kwargs = mock_fetch.call_args.kwargs
        end_time = call_kwargs.get("end")
        assert end_time == expected_end

    @freeze_time("2024-01-15T14:00:00Z")
    @patch("pipeline.get_error_time_window")
    @patch("pipeline.fetch_error_entries")
    @patch("pipeline.build_github_client")
    @patch("pipeline.build_client")
    def test_computes_start_time_as_end_minus_lookback_hours(
        self, mock_build_gemini, mock_build_github, mock_fetch, mock_get_time_window, mock_settings
    ):
        """Test start time is end - lookback_hours."""
        from pipeline import run_daily_log_analysis

        # Arrange
        expected_end = datetime(2024, 1, 15, 14, 0, 0, tzinfo=timezone.utc)
        expected_start = datetime(2024, 1, 14, 14, 0, 0, tzinfo=timezone.utc)
        mock_get_time_window.return_value = (expected_start, expected_end)
        mock_fetch.return_value = []
        mock_settings.log_lookback_hours = 24

        # Act
        run_daily_log_analysis(mock_settings)

        # Assert
        call_kwargs = mock_fetch.call_args.kwargs
        start_time = call_kwargs.get("start")
        assert start_time == expected_start

    @freeze_time("2024-01-15T14:00:00Z")
    @patch("pipeline.get_error_time_window")
    @patch("pipeline.fetch_error_entries")
    @patch("pipeline.build_github_client")
    @patch("pipeline.build_client")
    def test_computes_time_window_with_custom_lookback_hours(
        self, mock_build_gemini, mock_build_github, mock_fetch, mock_get_time_window, mock_settings
    ):
        """Test time window with different lookback_hours value."""
        from pipeline import run_daily_log_analysis

        # Arrange
        # With 48 hour lookback
        expected_end = datetime(2024, 1, 15, 14, 0, 0, tzinfo=timezone.utc)
        expected_start = datetime(2024, 1, 13, 14, 0, 0, tzinfo=timezone.utc)
        mock_get_time_window.return_value = (expected_start, expected_end)
        mock_fetch.return_value = []
        mock_settings.log_lookback_hours = 48  # 2 days

        # Act
        run_daily_log_analysis(mock_settings)

        # Assert
        call_kwargs = mock_fetch.call_args.kwargs
        start_time = call_kwargs.get("start")
        end_time = call_kwargs.get("end")

        assert start_time == expected_start
        assert end_time == expected_end


# =============================================================================
# Test 2: run_daily_log_analysis calls fetch_error_entries with config
# =============================================================================


class TestFetchErrorEntriesCall:
    """Test run_daily_log_analysis calls fetch_error_entries correctly."""

    @freeze_time("2024-01-15T14:00:00Z")
    @patch("pipeline.get_error_time_window")
    @patch("pipeline.fetch_error_entries")
    @patch("pipeline.build_github_client")
    @patch("pipeline.build_client")
    def test_calls_fetch_error_entries_with_project_id(
        self, mock_build_gemini, mock_build_github, mock_fetch, mock_get_time_window, mock_settings
    ):
        """Test fetch_error_entries is called with correct project_id."""
        from pipeline import run_daily_log_analysis

        # Arrange
        mock_get_time_window.return_value = (
            datetime(2024, 1, 14, 14, 0, 0, tzinfo=timezone.utc),
            datetime(2024, 1, 15, 14, 0, 0, tzinfo=timezone.utc),
        )
        mock_fetch.return_value = []
        mock_settings.project_id = "my-test-project"

        # Act
        run_daily_log_analysis(mock_settings)

        # Assert
        call_kwargs = mock_fetch.call_args.kwargs
        assert call_kwargs.get("project_id") == "my-test-project"

    @freeze_time("2024-01-15T14:00:00Z")
    @patch("pipeline.get_error_time_window")
    @patch("pipeline.fetch_error_entries")
    @patch("pipeline.build_github_client")
    @patch("pipeline.build_client")
    def test_calls_fetch_error_entries_with_min_severity(
        self, mock_build_gemini, mock_build_github, mock_fetch, mock_get_time_window, mock_settings
    ):
        """Test fetch_error_entries is called with correct min_severity."""
        from pipeline import run_daily_log_analysis

        # Arrange
        mock_get_time_window.return_value = (
            datetime(2024, 1, 14, 14, 0, 0, tzinfo=timezone.utc),
            datetime(2024, 1, 15, 14, 0, 0, tzinfo=timezone.utc),
        )
        mock_fetch.return_value = []
        mock_settings.log_severity_min = "WARNING"

        # Act
        run_daily_log_analysis(mock_settings)

        # Assert
        call_kwargs = mock_fetch.call_args.kwargs
        assert call_kwargs.get("min_severity") == "WARNING"

    @freeze_time("2024-01-15T14:00:00Z")
    @patch("pipeline.get_error_time_window")
    @patch("pipeline.fetch_error_entries")
    @patch("pipeline.build_github_client")
    @patch("pipeline.build_client")
    def test_calls_fetch_error_entries_once(self, mock_build_gemini, mock_build_github, mock_fetch, mock_get_time_window, mock_settings):
        """Test fetch_error_entries is called exactly once."""
        from pipeline import run_daily_log_analysis

        # Arrange
        mock_get_time_window.return_value = (
            datetime(2024, 1, 14, 14, 0, 0, tzinfo=timezone.utc),
            datetime(2024, 1, 15, 14, 0, 0, tzinfo=timezone.utc),
        )
        mock_fetch.return_value = []

        # Act
        run_daily_log_analysis(mock_settings)

        # Assert
        mock_fetch.assert_called_once()


# =============================================================================
# Test 3: run_daily_log_analysis groups entries correctly
# =============================================================================


class TestGroupingEntries:
    """Test run_daily_log_analysis groups log entries correctly."""

    @freeze_time("2024-01-15T14:00:00Z")
    @patch("pipeline.get_error_time_window")
    @patch("pipeline.group_errors")
    @patch("pipeline.parse_log_entry")
    @patch("pipeline.fetch_error_entries")
    @patch("pipeline.build_github_client")
    @patch("pipeline.build_client")
    def test_calls_parse_log_entry_for_each_raw_entry(
        self,
        mock_build_gemini,
        mock_build_github,
        mock_fetch,
        mock_parse,
        mock_group,
        mock_get_time_window,
        mock_settings,
        sample_raw_log_entries,
        sample_log_entries,
    ):
        """Test parse_log_entry is called for each raw log entry."""
        from pipeline import run_daily_log_analysis

        # Arrange
        mock_get_time_window.return_value = (
            datetime(2024, 1, 14, 14, 0, 0, tzinfo=timezone.utc),
            datetime(2024, 1, 15, 14, 0, 0, tzinfo=timezone.utc),
        )
        mock_fetch.return_value = sample_raw_log_entries
        mock_parse.side_effect = sample_log_entries
        mock_group.return_value = []

        # Act
        run_daily_log_analysis(mock_settings)

        # Assert
        assert mock_parse.call_count == len(sample_raw_log_entries)

    @freeze_time("2024-01-15T14:00:00Z")
    @patch("pipeline.get_error_time_window")
    @patch("pipeline.group_errors")
    @patch("pipeline.parse_log_entry")
    @patch("pipeline.fetch_error_entries")
    @patch("pipeline.build_github_client")
    @patch("pipeline.build_client")
    def test_calls_group_errors_with_parsed_entries(
        self,
        mock_build_gemini,
        mock_build_github,
        mock_fetch,
        mock_parse,
        mock_group,
        mock_get_time_window,
        mock_settings,
        sample_raw_log_entries,
        sample_log_entries,
    ):
        """Test group_errors is called with all parsed LogEntry objects."""
        from pipeline import run_daily_log_analysis

        # Arrange
        mock_get_time_window.return_value = (
            datetime(2024, 1, 14, 14, 0, 0, tzinfo=timezone.utc),
            datetime(2024, 1, 15, 14, 0, 0, tzinfo=timezone.utc),
        )
        mock_fetch.return_value = sample_raw_log_entries
        mock_parse.side_effect = sample_log_entries
        mock_group.return_value = []

        # Act
        run_daily_log_analysis(mock_settings)

        # Assert
        mock_group.assert_called_once()
        call_args = mock_group.call_args[0][0]
        assert len(call_args) == len(sample_log_entries)


# =============================================================================
# Test 4: run_daily_log_analysis calls Gemini for each group
# =============================================================================


class TestGeminiAnalysisCall:
    """Test run_daily_log_analysis calls Gemini for each error group."""

    @freeze_time("2024-01-15T14:00:00Z")
    @patch("pipeline.upsert_tracking")
    @patch("pipeline.triage")
    @patch("pipeline.bulk_get_tracking")
    @patch("pipeline.ensure_table_exists")
    @patch("pipeline.get_error_time_window")
    @patch("pipeline.analyze_error_group")
    @patch("pipeline.group_errors")
    @patch("pipeline.parse_log_entry")
    @patch("pipeline.fetch_error_entries")
    @patch("pipeline.build_github_client")
    @patch("pipeline.build_client")
    def test_calls_analyze_error_group_for_each_group(
        self,
        mock_build_gemini,
        mock_build_github,
        mock_fetch,
        mock_parse,
        mock_group,
        mock_analyze,
        mock_get_time_window,
        mock_ensure_table,
        mock_bulk_get,
        mock_triage,
        mock_upsert,
        mock_settings,
        sample_error_groups,
        sample_gemini_analysis_no_action,
    ):
        """Test analyze_error_group is called for each ErrorGroup (that needs analysis)."""
        from pipeline import run_daily_log_analysis

        # Arrange
        mock_get_time_window.return_value = (
            datetime(2024, 1, 14, 14, 0, 0, tzinfo=timezone.utc),
            datetime(2024, 1, 15, 14, 0, 0, tzinfo=timezone.utc),
        )
        mock_fetch.return_value = []
        mock_group.return_value = sample_error_groups
        mock_bulk_get.return_value = {}
        mock_triage.return_value = TriageResult.ANALYZE_NEW  # All groups need analysis
        mock_analyze.return_value = sample_gemini_analysis_no_action

        # Act
        run_daily_log_analysis(mock_settings)

        # Assert
        assert mock_analyze.call_count == len(sample_error_groups)

    @freeze_time("2024-01-15T14:00:00Z")
    @patch("pipeline.upsert_tracking")
    @patch("pipeline.triage")
    @patch("pipeline.bulk_get_tracking")
    @patch("pipeline.ensure_table_exists")
    @patch("pipeline.get_error_time_window")
    @patch("pipeline.analyze_error_group")
    @patch("pipeline.group_errors")
    @patch("pipeline.parse_log_entry")
    @patch("pipeline.fetch_error_entries")
    @patch("pipeline.build_github_client")
    @patch("pipeline.build_client")
    def test_passes_correct_model_to_analyze_error_group(
        self,
        mock_build_gemini,
        mock_build_github,
        mock_fetch,
        mock_parse,
        mock_group,
        mock_analyze,
        mock_get_time_window,
        mock_ensure_table,
        mock_bulk_get,
        mock_triage,
        mock_upsert,
        mock_settings,
        sample_error_groups,
        sample_gemini_analysis_no_action,
    ):
        """Test analyze_error_group is called with correct model name."""
        from pipeline import run_daily_log_analysis

        # Arrange
        mock_get_time_window.return_value = (
            datetime(2024, 1, 14, 14, 0, 0, tzinfo=timezone.utc),
            datetime(2024, 1, 15, 14, 0, 0, tzinfo=timezone.utc),
        )
        mock_fetch.return_value = []
        mock_group.return_value = sample_error_groups[:1]  # Just one group
        mock_bulk_get.return_value = {}
        mock_triage.return_value = TriageResult.ANALYZE_NEW
        mock_analyze.return_value = sample_gemini_analysis_no_action
        mock_settings.gemini_model = "gemini-2.5-pro"

        # Act
        run_daily_log_analysis(mock_settings)

        # Assert
        call_args = mock_analyze.call_args
        # Model should be second positional arg or in kwargs
        assert "gemini-2.5-pro" in str(call_args)

    @freeze_time("2024-01-15T14:00:00Z")
    @patch("pipeline.upsert_tracking")
    @patch("pipeline.triage")
    @patch("pipeline.bulk_get_tracking")
    @patch("pipeline.ensure_table_exists")
    @patch("pipeline.get_error_time_window")
    @patch("pipeline.analyze_error_group")
    @patch("pipeline.group_errors")
    @patch("pipeline.parse_log_entry")
    @patch("pipeline.fetch_error_entries")
    @patch("pipeline.build_github_client")
    @patch("pipeline.build_client")
    def test_passes_error_group_to_analyze_error_group(
        self,
        mock_build_gemini,
        mock_build_github,
        mock_fetch,
        mock_parse,
        mock_group,
        mock_analyze,
        mock_get_time_window,
        mock_ensure_table,
        mock_bulk_get,
        mock_triage,
        mock_upsert,
        mock_settings,
        sample_error_groups,
        sample_gemini_analysis_no_action,
    ):
        """Test analyze_error_group receives the ErrorGroup object."""
        from pipeline import run_daily_log_analysis

        # Arrange
        mock_get_time_window.return_value = (
            datetime(2024, 1, 14, 14, 0, 0, tzinfo=timezone.utc),
            datetime(2024, 1, 15, 14, 0, 0, tzinfo=timezone.utc),
        )
        mock_fetch.return_value = []
        mock_group.return_value = sample_error_groups[:1]
        mock_bulk_get.return_value = {}
        mock_triage.return_value = TriageResult.ANALYZE_NEW
        mock_analyze.return_value = sample_gemini_analysis_no_action

        # Act
        run_daily_log_analysis(mock_settings)

        # Assert
        call_args = mock_analyze.call_args
        # ErrorGroup should be in kwargs as 'group'
        assert call_args.kwargs.get("group") == sample_error_groups[0]


# =============================================================================
# Test 5: run_daily_log_analysis creates new issue when no existing found
# =============================================================================


class TestIssueCreation:
    """Test run_daily_log_analysis creates new issues correctly."""

    @freeze_time("2024-01-15T14:00:00Z")
    @patch("pipeline.upsert_tracking")
    @patch("pipeline.triage")
    @patch("pipeline.bulk_get_tracking")
    @patch("pipeline.ensure_table_exists")
    @patch("pipeline.get_error_time_window")
    @patch("pipeline.create_issue")
    @patch("pipeline.find_existing_issue_by_fingerprint")
    @patch("pipeline.analyze_error_group")
    @patch("pipeline.group_errors")
    @patch("pipeline.parse_log_entry")
    @patch("pipeline.fetch_error_entries")
    @patch("pipeline.build_github_client")
    @patch("pipeline.build_client")
    def test_creates_issue_when_should_open_and_no_existing(
        self,
        mock_build_gemini,
        mock_build_github,
        mock_fetch,
        mock_parse,
        mock_group,
        mock_analyze,
        mock_find,
        mock_create,
        mock_get_time_window,
        mock_ensure_table,
        mock_bulk_get,
        mock_triage,
        mock_upsert,
        mock_settings,
        sample_error_groups,
        sample_gemini_analysis_open_issue,
        sample_created_issue,
    ):
        """Test creates new issue when should_open_issue=True and no existing issue."""
        from pipeline import run_daily_log_analysis

        # Arrange
        mock_get_time_window.return_value = (
            datetime(2024, 1, 14, 14, 0, 0, tzinfo=timezone.utc),
            datetime(2024, 1, 15, 14, 0, 0, tzinfo=timezone.utc),
        )
        mock_fetch.return_value = []
        mock_group.return_value = sample_error_groups[:1]  # One group
        mock_bulk_get.return_value = {}
        mock_triage.return_value = TriageResult.ANALYZE_NEW
        mock_analyze.return_value = sample_gemini_analysis_open_issue
        mock_find.return_value = None  # No existing issue
        mock_create.return_value = sample_created_issue

        # Act
        run_daily_log_analysis(mock_settings)

        # Assert
        mock_create.assert_called_once()

    @freeze_time("2024-01-15T14:00:00Z")
    @patch("pipeline.upsert_tracking")
    @patch("pipeline.triage")
    @patch("pipeline.bulk_get_tracking")
    @patch("pipeline.ensure_table_exists")
    @patch("pipeline.get_error_time_window")
    @patch("pipeline.create_issue")
    @patch("pipeline.find_existing_issue_by_fingerprint")
    @patch("pipeline.analyze_error_group")
    @patch("pipeline.group_errors")
    @patch("pipeline.parse_log_entry")
    @patch("pipeline.fetch_error_entries")
    @patch("pipeline.build_github_client")
    @patch("pipeline.build_client")
    def test_create_issue_called_with_correct_title(
        self,
        mock_build_gemini,
        mock_build_github,
        mock_fetch,
        mock_parse,
        mock_group,
        mock_analyze,
        mock_find,
        mock_create,
        mock_get_time_window,
        mock_ensure_table,
        mock_bulk_get,
        mock_triage,
        mock_upsert,
        mock_settings,
        sample_error_groups,
        sample_gemini_analysis_open_issue,
        sample_created_issue,
    ):
        """Test create_issue is called with title from Gemini analysis."""
        from pipeline import run_daily_log_analysis

        # Arrange
        mock_get_time_window.return_value = (
            datetime(2024, 1, 14, 14, 0, 0, tzinfo=timezone.utc),
            datetime(2024, 1, 15, 14, 0, 0, tzinfo=timezone.utc),
        )
        mock_fetch.return_value = []
        mock_group.return_value = sample_error_groups[:1]
        mock_bulk_get.return_value = {}
        mock_triage.return_value = TriageResult.ANALYZE_NEW
        mock_analyze.return_value = sample_gemini_analysis_open_issue
        mock_find.return_value = None
        mock_create.return_value = sample_created_issue

        # Act
        run_daily_log_analysis(mock_settings)

        # Assert
        call_kwargs = mock_create.call_args.kwargs
        assert call_kwargs.get("title") == sample_gemini_analysis_open_issue.title

    @freeze_time("2024-01-15T14:00:00Z")
    @patch("pipeline.upsert_tracking")
    @patch("pipeline.triage")
    @patch("pipeline.bulk_get_tracking")
    @patch("pipeline.ensure_table_exists")
    @patch("pipeline.get_error_time_window")
    @patch("pipeline.create_issue")
    @patch("pipeline.find_existing_issue_by_fingerprint")
    @patch("pipeline.analyze_error_group")
    @patch("pipeline.group_errors")
    @patch("pipeline.parse_log_entry")
    @patch("pipeline.fetch_error_entries")
    @patch("pipeline.build_github_client")
    @patch("pipeline.build_client")
    def test_create_issue_body_contains_fingerprint(
        self,
        mock_build_gemini,
        mock_build_github,
        mock_fetch,
        mock_parse,
        mock_group,
        mock_analyze,
        mock_find,
        mock_create,
        mock_get_time_window,
        mock_ensure_table,
        mock_bulk_get,
        mock_triage,
        mock_upsert,
        mock_settings,
        sample_error_groups,
        sample_gemini_analysis_open_issue,
        sample_created_issue,
    ):
        """Test create_issue body contains the error fingerprint."""
        from pipeline import run_daily_log_analysis

        # Arrange
        mock_get_time_window.return_value = (
            datetime(2024, 1, 14, 14, 0, 0, tzinfo=timezone.utc),
            datetime(2024, 1, 15, 14, 0, 0, tzinfo=timezone.utc),
        )
        mock_fetch.return_value = []
        mock_group.return_value = sample_error_groups[:1]
        mock_bulk_get.return_value = {}
        mock_triage.return_value = TriageResult.ANALYZE_NEW
        mock_analyze.return_value = sample_gemini_analysis_open_issue
        mock_find.return_value = None
        mock_create.return_value = sample_created_issue

        # Act
        run_daily_log_analysis(mock_settings)

        # Assert
        call_kwargs = mock_create.call_args.kwargs
        body = call_kwargs.get("body")
        assert sample_error_groups[0].fingerprint in body

    @freeze_time("2024-01-15T14:00:00Z")
    @patch("pipeline.upsert_tracking")
    @patch("pipeline.triage")
    @patch("pipeline.bulk_get_tracking")
    @patch("pipeline.ensure_table_exists")
    @patch("pipeline.get_error_time_window")
    @patch("pipeline.create_issue")
    @patch("pipeline.find_existing_issue_by_fingerprint")
    @patch("pipeline.analyze_error_group")
    @patch("pipeline.group_errors")
    @patch("pipeline.parse_log_entry")
    @patch("pipeline.fetch_error_entries")
    @patch("pipeline.build_github_client")
    @patch("pipeline.build_client")
    def test_does_not_create_issue_when_existing_found(
        self,
        mock_build_gemini,
        mock_build_github,
        mock_fetch,
        mock_parse,
        mock_group,
        mock_analyze,
        mock_find,
        mock_create,
        mock_get_time_window,
        mock_ensure_table,
        mock_bulk_get,
        mock_triage,
        mock_upsert,
        mock_settings,
        sample_error_groups,
        sample_gemini_analysis_open_issue,
        sample_existing_issue,
    ):
        """Test does not create new issue when existing issue is found."""
        from pipeline import run_daily_log_analysis

        # Arrange
        mock_get_time_window.return_value = (
            datetime(2024, 1, 14, 14, 0, 0, tzinfo=timezone.utc),
            datetime(2024, 1, 15, 14, 0, 0, tzinfo=timezone.utc),
        )
        mock_fetch.return_value = []
        mock_group.return_value = sample_error_groups[:1]
        mock_bulk_get.return_value = {}
        mock_triage.return_value = TriageResult.ANALYZE_NEW
        mock_analyze.return_value = sample_gemini_analysis_open_issue
        mock_find.return_value = sample_existing_issue  # Existing issue found

        # Act
        run_daily_log_analysis(mock_settings)

        # Assert
        mock_create.assert_not_called()


# =============================================================================
# Test 6: run_daily_log_analysis appends comment when issue exists
# =============================================================================


class TestCommentAppending:
    """Test run_daily_log_analysis appends comments correctly."""

    @freeze_time("2024-01-15T14:00:00Z")
    @patch("pipeline.upsert_tracking")
    @patch("pipeline.triage")
    @patch("pipeline.bulk_get_tracking")
    @patch("pipeline.ensure_table_exists")
    @patch("pipeline.get_error_time_window")
    @patch("pipeline.append_comment_to_issue")
    @patch("pipeline.find_existing_issue_by_fingerprint")
    @patch("pipeline.analyze_error_group")
    @patch("pipeline.group_errors")
    @patch("pipeline.parse_log_entry")
    @patch("pipeline.fetch_error_entries")
    @patch("pipeline.build_github_client")
    @patch("pipeline.build_client")
    def test_appends_comment_when_should_append_and_issue_exists(
        self,
        mock_build_gemini,
        mock_build_github,
        mock_fetch,
        mock_parse,
        mock_group,
        mock_analyze,
        mock_find,
        mock_append,
        mock_get_time_window,
        mock_ensure_table,
        mock_bulk_get,
        mock_triage,
        mock_upsert,
        mock_settings,
        sample_error_groups,
        sample_gemini_analysis_append_comment,
        sample_existing_issue,
        sample_created_comment,
    ):
        """Test appends comment when should_append_comment=True and issue exists."""
        from pipeline import run_daily_log_analysis

        # Arrange
        mock_get_time_window.return_value = (
            datetime(2024, 1, 14, 14, 0, 0, tzinfo=timezone.utc),
            datetime(2024, 1, 15, 14, 0, 0, tzinfo=timezone.utc),
        )
        mock_fetch.return_value = []
        mock_group.return_value = sample_error_groups[:1]
        mock_bulk_get.return_value = {}
        mock_triage.return_value = TriageResult.ANALYZE_NEW
        mock_analyze.return_value = sample_gemini_analysis_append_comment
        mock_find.return_value = sample_existing_issue
        mock_append.return_value = sample_created_comment

        # Act
        run_daily_log_analysis(mock_settings)

        # Assert
        mock_append.assert_called_once()

    @freeze_time("2024-01-15T14:00:00Z")
    @patch("pipeline.upsert_tracking")
    @patch("pipeline.triage")
    @patch("pipeline.bulk_get_tracking")
    @patch("pipeline.ensure_table_exists")
    @patch("pipeline.get_error_time_window")
    @patch("pipeline.append_comment_to_issue")
    @patch("pipeline.find_existing_issue_by_fingerprint")
    @patch("pipeline.analyze_error_group")
    @patch("pipeline.group_errors")
    @patch("pipeline.parse_log_entry")
    @patch("pipeline.fetch_error_entries")
    @patch("pipeline.build_github_client")
    @patch("pipeline.build_client")
    def test_append_comment_uses_correct_issue_number(
        self,
        mock_build_gemini,
        mock_build_github,
        mock_fetch,
        mock_parse,
        mock_group,
        mock_analyze,
        mock_find,
        mock_append,
        mock_get_time_window,
        mock_ensure_table,
        mock_bulk_get,
        mock_triage,
        mock_upsert,
        mock_settings,
        sample_error_groups,
        sample_gemini_analysis_append_comment,
        sample_existing_issue,
        sample_created_comment,
    ):
        """Test append_comment_to_issue is called with correct issue number."""
        from pipeline import run_daily_log_analysis

        # Arrange
        mock_get_time_window.return_value = (
            datetime(2024, 1, 14, 14, 0, 0, tzinfo=timezone.utc),
            datetime(2024, 1, 15, 14, 0, 0, tzinfo=timezone.utc),
        )
        mock_fetch.return_value = []
        mock_group.return_value = sample_error_groups[:1]
        mock_bulk_get.return_value = {}
        mock_triage.return_value = TriageResult.ANALYZE_NEW
        mock_analyze.return_value = sample_gemini_analysis_append_comment
        mock_find.return_value = sample_existing_issue
        mock_append.return_value = sample_created_comment

        # Act
        run_daily_log_analysis(mock_settings)

        # Assert
        call_kwargs = mock_append.call_args.kwargs
        assert call_kwargs.get("issue_number") == sample_existing_issue["number"]

    @freeze_time("2024-01-15T14:00:00Z")
    @patch("pipeline.upsert_tracking")
    @patch("pipeline.triage")
    @patch("pipeline.bulk_get_tracking")
    @patch("pipeline.ensure_table_exists")
    @patch("pipeline.get_error_time_window")
    @patch("pipeline.append_comment_to_issue")
    @patch("pipeline.find_existing_issue_by_fingerprint")
    @patch("pipeline.analyze_error_group")
    @patch("pipeline.group_errors")
    @patch("pipeline.parse_log_entry")
    @patch("pipeline.fetch_error_entries")
    @patch("pipeline.build_github_client")
    @patch("pipeline.build_client")
    def test_does_not_append_when_no_existing_issue(
        self,
        mock_build_gemini,
        mock_build_github,
        mock_fetch,
        mock_parse,
        mock_group,
        mock_analyze,
        mock_find,
        mock_append,
        mock_get_time_window,
        mock_ensure_table,
        mock_bulk_get,
        mock_triage,
        mock_upsert,
        mock_settings,
        sample_error_groups,
        sample_gemini_analysis_append_comment,
    ):
        """Test does not append comment when no existing issue is found."""
        from pipeline import run_daily_log_analysis

        # Arrange
        mock_get_time_window.return_value = (
            datetime(2024, 1, 14, 14, 0, 0, tzinfo=timezone.utc),
            datetime(2024, 1, 15, 14, 0, 0, tzinfo=timezone.utc),
        )
        mock_fetch.return_value = []
        mock_group.return_value = sample_error_groups[:1]
        mock_bulk_get.return_value = {}
        mock_triage.return_value = TriageResult.ANALYZE_NEW
        mock_analyze.return_value = sample_gemini_analysis_append_comment
        mock_find.return_value = None  # No existing issue

        # Act
        run_daily_log_analysis(mock_settings)

        # Assert
        mock_append.assert_not_called()


# =============================================================================
# Test 7: run_daily_log_analysis skips when should_open_issue=False
# =============================================================================


class TestSkippingActions:
    """Test run_daily_log_analysis skips actions when appropriate."""

    @freeze_time("2024-01-15T14:00:00Z")
    @patch("pipeline.upsert_tracking")
    @patch("pipeline.triage")
    @patch("pipeline.bulk_get_tracking")
    @patch("pipeline.ensure_table_exists")
    @patch("pipeline.get_error_time_window")
    @patch("pipeline.create_issue")
    @patch("pipeline.append_comment_to_issue")
    @patch("pipeline.find_existing_issue_by_fingerprint")
    @patch("pipeline.analyze_error_group")
    @patch("pipeline.group_errors")
    @patch("pipeline.parse_log_entry")
    @patch("pipeline.fetch_error_entries")
    @patch("pipeline.build_github_client")
    @patch("pipeline.build_client")
    def test_skips_issue_creation_when_should_open_issue_false(
        self,
        mock_build_gemini,
        mock_build_github,
        mock_fetch,
        mock_parse,
        mock_group,
        mock_analyze,
        mock_find,
        mock_append,
        mock_create,
        mock_get_time_window,
        mock_ensure_table,
        mock_bulk_get,
        mock_triage,
        mock_upsert,
        mock_settings,
        sample_error_groups,
        sample_gemini_analysis_no_action,
    ):
        """Test skips issue creation when should_open_issue=False."""
        from pipeline import run_daily_log_analysis

        # Arrange
        mock_get_time_window.return_value = (
            datetime(2024, 1, 14, 14, 0, 0, tzinfo=timezone.utc),
            datetime(2024, 1, 15, 14, 0, 0, tzinfo=timezone.utc),
        )
        mock_fetch.return_value = []
        mock_group.return_value = sample_error_groups[:1]
        mock_bulk_get.return_value = {}
        mock_triage.return_value = TriageResult.ANALYZE_NEW
        mock_analyze.return_value = sample_gemini_analysis_no_action
        mock_find.return_value = None

        # Act
        run_daily_log_analysis(mock_settings)

        # Assert
        mock_create.assert_not_called()
        mock_append.assert_not_called()

    @freeze_time("2024-01-15T14:00:00Z")
    @patch("pipeline.upsert_tracking")
    @patch("pipeline.triage")
    @patch("pipeline.bulk_get_tracking")
    @patch("pipeline.ensure_table_exists")
    @patch("pipeline.get_error_time_window")
    @patch("pipeline.create_issue")
    @patch("pipeline.append_comment_to_issue")
    @patch("pipeline.find_existing_issue_by_fingerprint")
    @patch("pipeline.analyze_error_group")
    @patch("pipeline.group_errors")
    @patch("pipeline.parse_log_entry")
    @patch("pipeline.fetch_error_entries")
    @patch("pipeline.build_github_client")
    @patch("pipeline.build_client")
    def test_skips_github_lookup_when_no_action_needed(
        self,
        mock_build_gemini,
        mock_build_github,
        mock_fetch,
        mock_parse,
        mock_group,
        mock_analyze,
        mock_find,
        mock_append,
        mock_create,
        mock_get_time_window,
        mock_ensure_table,
        mock_bulk_get,
        mock_triage,
        mock_upsert,
        mock_settings,
        sample_error_groups,
        sample_gemini_analysis_no_action,
    ):
        """Test skips GitHub issue lookup when no action is needed."""
        from pipeline import run_daily_log_analysis

        # Arrange
        mock_get_time_window.return_value = (
            datetime(2024, 1, 14, 14, 0, 0, tzinfo=timezone.utc),
            datetime(2024, 1, 15, 14, 0, 0, tzinfo=timezone.utc),
        )
        mock_fetch.return_value = []
        mock_group.return_value = sample_error_groups[:1]
        mock_bulk_get.return_value = {}
        mock_triage.return_value = TriageResult.ANALYZE_NEW
        mock_analyze.return_value = sample_gemini_analysis_no_action

        # Act
        run_daily_log_analysis(mock_settings)

        # Assert
        mock_find.assert_not_called()


# =============================================================================
# Test 8: run_daily_log_analysis returns correct summary
# =============================================================================


class TestSummaryReturn:
    """Test run_daily_log_analysis returns correct summary dict."""

    @freeze_time("2024-01-15T14:00:00Z")
    @patch("pipeline.get_error_time_window")
    @patch("pipeline.group_errors")
    @patch("pipeline.parse_log_entry")
    @patch("pipeline.fetch_error_entries")
    @patch("pipeline.build_github_client")
    @patch("pipeline.build_client")
    def test_returns_dict_with_logs_fetched(
        self,
        mock_build_gemini,
        mock_build_github,
        mock_fetch,
        mock_parse,
        mock_group,
        mock_get_time_window,
        mock_settings,
        sample_raw_log_entries,
        sample_log_entries,
    ):
        """Test summary includes logs_fetched count."""
        from pipeline import run_daily_log_analysis

        # Arrange
        mock_get_time_window.return_value = (
            datetime(2024, 1, 14, 14, 0, 0, tzinfo=timezone.utc),
            datetime(2024, 1, 15, 14, 0, 0, tzinfo=timezone.utc),
        )
        mock_fetch.return_value = sample_raw_log_entries
        mock_parse.side_effect = sample_log_entries
        mock_group.return_value = []

        # Act
        result = run_daily_log_analysis(mock_settings)

        # Assert
        assert isinstance(result, dict)
        assert result["logs_fetched"] == len(sample_raw_log_entries)

    @freeze_time("2024-01-15T14:00:00Z")
    @patch("pipeline.upsert_tracking")
    @patch("pipeline.triage")
    @patch("pipeline.bulk_get_tracking")
    @patch("pipeline.ensure_table_exists")
    @patch("pipeline.get_error_time_window")
    @patch("pipeline.analyze_error_group")
    @patch("pipeline.group_errors")
    @patch("pipeline.parse_log_entry")
    @patch("pipeline.fetch_error_entries")
    @patch("pipeline.build_github_client")
    @patch("pipeline.build_client")
    def test_returns_dict_with_groups_found(
        self,
        mock_build_gemini,
        mock_build_github,
        mock_fetch,
        mock_parse,
        mock_group,
        mock_analyze,
        mock_get_time_window,
        mock_ensure_table,
        mock_bulk_get,
        mock_triage,
        mock_upsert,
        mock_settings,
        sample_error_groups,
        sample_gemini_analysis_no_action,
    ):
        """Test summary includes groups_found count."""
        from pipeline import run_daily_log_analysis

        # Arrange
        mock_get_time_window.return_value = (
            datetime(2024, 1, 14, 14, 0, 0, tzinfo=timezone.utc),
            datetime(2024, 1, 15, 14, 0, 0, tzinfo=timezone.utc),
        )
        mock_fetch.return_value = []
        mock_group.return_value = sample_error_groups
        mock_bulk_get.return_value = {}
        mock_triage.return_value = TriageResult.ANALYZE_NEW
        mock_analyze.return_value = sample_gemini_analysis_no_action

        # Act
        result = run_daily_log_analysis(mock_settings)

        # Assert
        assert result["groups_found"] == len(sample_error_groups)

    @freeze_time("2024-01-15T14:00:00Z")
    @patch("pipeline.upsert_tracking")
    @patch("pipeline.triage")
    @patch("pipeline.bulk_get_tracking")
    @patch("pipeline.ensure_table_exists")
    @patch("pipeline.get_error_time_window")
    @patch("pipeline.create_issue")
    @patch("pipeline.find_existing_issue_by_fingerprint")
    @patch("pipeline.analyze_error_group")
    @patch("pipeline.group_errors")
    @patch("pipeline.parse_log_entry")
    @patch("pipeline.fetch_error_entries")
    @patch("pipeline.build_github_client")
    @patch("pipeline.build_client")
    def test_returns_dict_with_issues_created(
        self,
        mock_build_gemini,
        mock_build_github,
        mock_fetch,
        mock_parse,
        mock_group,
        mock_analyze,
        mock_find,
        mock_create,
        mock_get_time_window,
        mock_ensure_table,
        mock_bulk_get,
        mock_triage,
        mock_upsert,
        mock_settings,
        sample_error_groups,
        sample_gemini_analysis_open_issue,
        sample_created_issue,
    ):
        """Test summary includes issues_created count."""
        from pipeline import run_daily_log_analysis

        # Arrange
        mock_get_time_window.return_value = (
            datetime(2024, 1, 14, 14, 0, 0, tzinfo=timezone.utc),
            datetime(2024, 1, 15, 14, 0, 0, tzinfo=timezone.utc),
        )
        mock_fetch.return_value = []
        mock_group.return_value = sample_error_groups[:1]
        mock_bulk_get.return_value = {}
        mock_triage.return_value = TriageResult.ANALYZE_NEW
        mock_analyze.return_value = sample_gemini_analysis_open_issue
        mock_find.return_value = None
        mock_create.return_value = sample_created_issue

        # Act
        result = run_daily_log_analysis(mock_settings)

        # Assert
        assert result["issues_created"] == 1

    @freeze_time("2024-01-15T14:00:00Z")
    @patch("pipeline.upsert_tracking")
    @patch("pipeline.triage")
    @patch("pipeline.bulk_get_tracking")
    @patch("pipeline.ensure_table_exists")
    @patch("pipeline.get_error_time_window")
    @patch("pipeline.append_comment_to_issue")
    @patch("pipeline.find_existing_issue_by_fingerprint")
    @patch("pipeline.analyze_error_group")
    @patch("pipeline.group_errors")
    @patch("pipeline.parse_log_entry")
    @patch("pipeline.fetch_error_entries")
    @patch("pipeline.build_github_client")
    @patch("pipeline.build_client")
    def test_returns_dict_with_issues_updated(
        self,
        mock_build_gemini,
        mock_build_github,
        mock_fetch,
        mock_parse,
        mock_group,
        mock_analyze,
        mock_find,
        mock_append,
        mock_get_time_window,
        mock_ensure_table,
        mock_bulk_get,
        mock_triage,
        mock_upsert,
        mock_settings,
        sample_error_groups,
        sample_gemini_analysis_append_comment,
        sample_existing_issue,
        sample_created_comment,
    ):
        """Test summary includes issues_updated count."""
        from pipeline import run_daily_log_analysis

        # Arrange
        mock_get_time_window.return_value = (
            datetime(2024, 1, 14, 14, 0, 0, tzinfo=timezone.utc),
            datetime(2024, 1, 15, 14, 0, 0, tzinfo=timezone.utc),
        )
        mock_fetch.return_value = []
        mock_group.return_value = sample_error_groups[:1]
        mock_bulk_get.return_value = {}
        mock_triage.return_value = TriageResult.ANALYZE_NEW
        mock_analyze.return_value = sample_gemini_analysis_append_comment
        mock_find.return_value = sample_existing_issue
        mock_append.return_value = sample_created_comment

        # Act
        result = run_daily_log_analysis(mock_settings)

        # Assert
        assert result["issues_updated"] == 1

    @freeze_time("2024-01-15T14:00:00Z")
    @patch("pipeline.upsert_tracking")
    @patch("pipeline.triage")
    @patch("pipeline.bulk_get_tracking")
    @patch("pipeline.ensure_table_exists")
    @patch("pipeline.get_error_time_window")
    @patch("pipeline.create_issue")
    @patch("pipeline.append_comment_to_issue")
    @patch("pipeline.find_existing_issue_by_fingerprint")
    @patch("pipeline.analyze_error_group")
    @patch("pipeline.group_errors")
    @patch("pipeline.parse_log_entry")
    @patch("pipeline.fetch_error_entries")
    @patch("pipeline.build_github_client")
    @patch("pipeline.build_client")
    def test_returns_correct_counts_for_multiple_groups(
        self,
        mock_build_gemini,
        mock_build_github,
        mock_fetch,
        mock_parse,
        mock_group,
        mock_analyze,
        mock_find,
        mock_append,
        mock_create,
        mock_get_time_window,
        mock_ensure_table,
        mock_bulk_get,
        mock_triage,
        mock_upsert,
        mock_settings,
        sample_error_groups,
        sample_gemini_analysis_open_issue,
        sample_gemini_analysis_append_comment,
        sample_existing_issue,
        sample_created_issue,
        sample_created_comment,
    ):
        """Test summary has correct counts when processing multiple groups."""
        from pipeline import run_daily_log_analysis

        # Arrange - 2 groups: one creates issue, one appends comment
        mock_get_time_window.return_value = (
            datetime(2024, 1, 14, 14, 0, 0, tzinfo=timezone.utc),
            datetime(2024, 1, 15, 14, 0, 0, tzinfo=timezone.utc),
        )
        mock_fetch.return_value = []
        mock_group.return_value = sample_error_groups  # 2 groups
        mock_bulk_get.return_value = {}
        mock_triage.return_value = TriageResult.ANALYZE_NEW
        mock_analyze.side_effect = [
            sample_gemini_analysis_open_issue,  # First group: create issue
            sample_gemini_analysis_append_comment,  # Second group: append comment
        ]
        mock_find.side_effect = [
            None,  # First group: no existing issue
            sample_existing_issue,  # Second group: existing issue found
        ]
        mock_create.return_value = sample_created_issue
        mock_append.return_value = sample_created_comment

        # Act
        result = run_daily_log_analysis(mock_settings)

        # Assert
        assert result["groups_found"] == 2
        assert result["issues_created"] == 1
        assert result["issues_updated"] == 1


# =============================================================================
# Test 9: run_daily_log_analysis handles empty log entries
# =============================================================================


class TestEmptyLogEntries:
    """Test run_daily_log_analysis handles empty log entries."""

    @freeze_time("2024-01-15T14:00:00Z")
    @patch("pipeline.get_error_time_window")
    @patch("pipeline.group_errors")
    @patch("pipeline.parse_log_entry")
    @patch("pipeline.fetch_error_entries")
    @patch("pipeline.build_github_client")
    @patch("pipeline.build_client")
    def test_handles_empty_log_entries_gracefully(
        self,
        mock_build_gemini,
        mock_build_github,
        mock_fetch,
        mock_parse,
        mock_group,
        mock_get_time_window,
        mock_settings,
    ):
        """Test returns valid summary when no log entries found."""
        from pipeline import run_daily_log_analysis

        # Arrange
        mock_get_time_window.return_value = (
            datetime(2024, 1, 14, 14, 0, 0, tzinfo=timezone.utc),
            datetime(2024, 1, 15, 14, 0, 0, tzinfo=timezone.utc),
        )
        mock_fetch.return_value = []

        # Act
        result = run_daily_log_analysis(mock_settings)

        # Assert
        assert isinstance(result, dict)
        assert result["logs_fetched"] == 0
        assert result["groups_found"] == 0
        assert result["issues_created"] == 0
        assert result["issues_updated"] == 0

    @freeze_time("2024-01-15T14:00:00Z")
    @patch("pipeline.get_error_time_window")
    @patch("pipeline.group_errors")
    @patch("pipeline.parse_log_entry")
    @patch("pipeline.fetch_error_entries")
    @patch("pipeline.build_github_client")
    @patch("pipeline.build_client")
    def test_does_not_call_parse_when_no_entries(
        self,
        mock_build_gemini,
        mock_build_github,
        mock_fetch,
        mock_parse,
        mock_group,
        mock_get_time_window,
        mock_settings,
    ):
        """Test parse_log_entry is not called when no entries fetched."""
        from pipeline import run_daily_log_analysis

        # Arrange
        mock_get_time_window.return_value = (
            datetime(2024, 1, 14, 14, 0, 0, tzinfo=timezone.utc),
            datetime(2024, 1, 15, 14, 0, 0, tzinfo=timezone.utc),
        )
        mock_fetch.return_value = []

        # Act
        run_daily_log_analysis(mock_settings)

        # Assert
        mock_parse.assert_not_called()

    @freeze_time("2024-01-15T14:00:00Z")
    @patch("pipeline.get_error_time_window")
    @patch("pipeline.analyze_error_group")
    @patch("pipeline.group_errors")
    @patch("pipeline.parse_log_entry")
    @patch("pipeline.fetch_error_entries")
    @patch("pipeline.build_github_client")
    @patch("pipeline.build_client")
    def test_does_not_call_gemini_when_no_groups(
        self,
        mock_build_gemini,
        mock_build_github,
        mock_fetch,
        mock_parse,
        mock_group,
        mock_analyze,
        mock_get_time_window,
        mock_settings,
    ):
        """Test analyze_error_group is not called when no groups found."""
        from pipeline import run_daily_log_analysis

        # Arrange
        mock_get_time_window.return_value = (
            datetime(2024, 1, 14, 14, 0, 0, tzinfo=timezone.utc),
            datetime(2024, 1, 15, 14, 0, 0, tzinfo=timezone.utc),
        )
        mock_fetch.return_value = []
        mock_group.return_value = []

        # Act
        run_daily_log_analysis(mock_settings)

        # Assert
        mock_analyze.assert_not_called()


# =============================================================================
# Test 10: run_daily_log_analysis handles Gemini errors gracefully
# =============================================================================


class TestGeminiErrorHandling:
    """Test run_daily_log_analysis handles Gemini errors gracefully."""

    @freeze_time("2024-01-15T14:00:00Z")
    @patch("pipeline.upsert_tracking")
    @patch("pipeline.triage")
    @patch("pipeline.bulk_get_tracking")
    @patch("pipeline.ensure_table_exists")
    @patch("pipeline.get_error_time_window")
    @patch("pipeline.create_issue")
    @patch("pipeline.find_existing_issue_by_fingerprint")
    @patch("pipeline.analyze_error_group")
    @patch("pipeline.group_errors")
    @patch("pipeline.parse_log_entry")
    @patch("pipeline.fetch_error_entries")
    @patch("pipeline.build_github_client")
    @patch("pipeline.build_client")
    def test_continues_processing_after_gemini_error(
        self,
        mock_build_gemini,
        mock_build_github,
        mock_fetch,
        mock_parse,
        mock_group,
        mock_analyze,
        mock_find,
        mock_create,
        mock_get_time_window,
        mock_ensure_table,
        mock_bulk_get,
        mock_triage,
        mock_upsert,
        mock_settings,
        sample_error_groups,
        sample_gemini_analysis_open_issue,
        sample_created_issue,
    ):
        """Test continues processing remaining groups after Gemini error."""
        from pipeline import run_daily_log_analysis

        # Arrange - first group fails, second succeeds
        mock_get_time_window.return_value = (
            datetime(2024, 1, 14, 14, 0, 0, tzinfo=timezone.utc),
            datetime(2024, 1, 15, 14, 0, 0, tzinfo=timezone.utc),
        )
        mock_fetch.return_value = []
        mock_group.return_value = sample_error_groups  # 2 groups
        mock_bulk_get.return_value = {}
        mock_triage.return_value = TriageResult.ANALYZE_NEW
        mock_analyze.side_effect = [
            Exception("Gemini API error"),  # First group: error
            sample_gemini_analysis_open_issue,  # Second group: success
        ]
        mock_find.return_value = None
        mock_create.return_value = sample_created_issue

        # Act
        result = run_daily_log_analysis(mock_settings)

        # Assert - should continue processing and create issue for second group
        assert mock_analyze.call_count == 2
        mock_create.assert_called_once()

    @freeze_time("2024-01-15T14:00:00Z")
    @patch("pipeline.upsert_tracking")
    @patch("pipeline.triage")
    @patch("pipeline.bulk_get_tracking")
    @patch("pipeline.ensure_table_exists")
    @patch("pipeline.get_error_time_window")
    @patch("pipeline.analyze_error_group")
    @patch("pipeline.group_errors")
    @patch("pipeline.parse_log_entry")
    @patch("pipeline.fetch_error_entries")
    @patch("pipeline.build_github_client")
    @patch("pipeline.build_client")
    def test_returns_partial_results_on_gemini_errors(
        self,
        mock_build_gemini,
        mock_build_github,
        mock_fetch,
        mock_parse,
        mock_group,
        mock_analyze,
        mock_get_time_window,
        mock_ensure_table,
        mock_bulk_get,
        mock_triage,
        mock_upsert,
        mock_settings,
        sample_error_groups,
    ):
        """Test returns summary even when some Gemini calls fail."""
        from pipeline import run_daily_log_analysis

        # Arrange - all Gemini calls fail
        mock_get_time_window.return_value = (
            datetime(2024, 1, 14, 14, 0, 0, tzinfo=timezone.utc),
            datetime(2024, 1, 15, 14, 0, 0, tzinfo=timezone.utc),
        )
        mock_fetch.return_value = []
        mock_group.return_value = sample_error_groups
        mock_bulk_get.return_value = {}
        mock_triage.return_value = TriageResult.ANALYZE_NEW
        mock_analyze.side_effect = Exception("Gemini API error")

        # Act
        result = run_daily_log_analysis(mock_settings)

        # Assert - should still return valid summary
        assert isinstance(result, dict)
        assert result["groups_found"] == len(sample_error_groups)
        assert result["issues_created"] == 0
        assert result["issues_updated"] == 0

    @freeze_time("2024-01-15T14:00:00Z")
    @patch("pipeline.upsert_tracking")
    @patch("pipeline.triage")
    @patch("pipeline.bulk_get_tracking")
    @patch("pipeline.ensure_table_exists")
    @patch("pipeline.get_error_time_window")
    @patch("pipeline.analyze_error_group")
    @patch("pipeline.group_errors")
    @patch("pipeline.parse_log_entry")
    @patch("pipeline.fetch_error_entries")
    @patch("pipeline.build_github_client")
    @patch("pipeline.build_client")
    def test_does_not_raise_on_gemini_timeout(
        self,
        mock_build_gemini,
        mock_build_github,
        mock_fetch,
        mock_parse,
        mock_group,
        mock_analyze,
        mock_get_time_window,
        mock_ensure_table,
        mock_bulk_get,
        mock_triage,
        mock_upsert,
        mock_settings,
        sample_error_groups,
    ):
        """Test does not raise exception on Gemini timeout."""
        from pipeline import run_daily_log_analysis

        # Arrange
        mock_get_time_window.return_value = (
            datetime(2024, 1, 14, 14, 0, 0, tzinfo=timezone.utc),
            datetime(2024, 1, 15, 14, 0, 0, tzinfo=timezone.utc),
        )
        mock_fetch.return_value = []
        mock_group.return_value = sample_error_groups[:1]
        mock_bulk_get.return_value = {}
        mock_triage.return_value = TriageResult.ANALYZE_NEW
        mock_analyze.side_effect = TimeoutError("Gemini request timed out")

        # Act & Assert - should not raise
        result = run_daily_log_analysis(mock_settings)

        assert isinstance(result, dict)

    @freeze_time("2024-01-15T14:00:00Z")
    @patch("pipeline.upsert_tracking")
    @patch("pipeline.triage")
    @patch("pipeline.bulk_get_tracking")
    @patch("pipeline.ensure_table_exists")
    @patch("pipeline.get_error_time_window")
    @patch("pipeline.create_issue")
    @patch("pipeline.find_existing_issue_by_fingerprint")
    @patch("pipeline.analyze_error_group")
    @patch("pipeline.group_errors")
    @patch("pipeline.parse_log_entry")
    @patch("pipeline.fetch_error_entries")
    @patch("pipeline.build_github_client")
    @patch("pipeline.build_client")
    def test_handles_github_api_error_gracefully(
        self,
        mock_build_gemini,
        mock_build_github,
        mock_fetch,
        mock_parse,
        mock_group,
        mock_analyze,
        mock_find,
        mock_create,
        mock_get_time_window,
        mock_ensure_table,
        mock_bulk_get,
        mock_triage,
        mock_upsert,
        mock_settings,
        sample_error_groups,
        sample_gemini_analysis_open_issue,
    ):
        """Test handles GitHub API errors gracefully."""
        from pipeline import run_daily_log_analysis

        # Arrange
        mock_get_time_window.return_value = (
            datetime(2024, 1, 14, 14, 0, 0, tzinfo=timezone.utc),
            datetime(2024, 1, 15, 14, 0, 0, tzinfo=timezone.utc),
        )
        mock_fetch.return_value = []
        mock_group.return_value = sample_error_groups[:1]
        mock_bulk_get.return_value = {}
        mock_triage.return_value = TriageResult.ANALYZE_NEW
        mock_analyze.return_value = sample_gemini_analysis_open_issue
        mock_find.return_value = None
        mock_create.side_effect = Exception("GitHub API rate limit exceeded")

        # Act & Assert - should not raise
        result = run_daily_log_analysis(mock_settings)

        assert isinstance(result, dict)
        assert result["issues_created"] == 0


# =============================================================================
# Additional Integration-style Tests
# =============================================================================


class TestPipelineIntegration:
    """Integration-style tests for the full pipeline workflow."""

    @freeze_time("2024-01-15T14:00:00Z")
    @patch("pipeline.upsert_tracking")
    @patch("pipeline.triage")
    @patch("pipeline.bulk_get_tracking")
    @patch("pipeline.ensure_table_exists")
    @patch("pipeline.get_error_time_window")
    @patch("pipeline.create_issue")
    @patch("pipeline.append_comment_to_issue")
    @patch("pipeline.find_existing_issue_by_fingerprint")
    @patch("pipeline.analyze_error_group")
    @patch("pipeline.group_errors")
    @patch("pipeline.parse_log_entry")
    @patch("pipeline.fetch_error_entries")
    @patch("pipeline.build_github_client")
    @patch("pipeline.build_client")
    def test_full_pipeline_workflow_with_new_issue(
        self,
        mock_build_gemini,
        mock_build_github,
        mock_fetch,
        mock_parse,
        mock_group,
        mock_analyze,
        mock_find,
        mock_append,
        mock_create,
        mock_get_time_window,
        mock_ensure_table,
        mock_bulk_get,
        mock_triage,
        mock_upsert,
        mock_settings,
        sample_raw_log_entries,
        sample_log_entries,
        sample_error_groups,
        sample_gemini_analysis_open_issue,
        sample_created_issue,
    ):
        """Test full pipeline workflow creating a new issue."""
        from pipeline import run_daily_log_analysis

        # Arrange
        mock_get_time_window.return_value = (
            datetime(2024, 1, 14, 14, 0, 0, tzinfo=timezone.utc),
            datetime(2024, 1, 15, 14, 0, 0, tzinfo=timezone.utc),
        )
        mock_fetch.return_value = sample_raw_log_entries
        mock_parse.side_effect = sample_log_entries
        mock_group.return_value = sample_error_groups[:1]
        mock_bulk_get.return_value = {}
        mock_triage.return_value = TriageResult.ANALYZE_NEW
        mock_analyze.return_value = sample_gemini_analysis_open_issue
        mock_find.return_value = None
        mock_create.return_value = sample_created_issue

        # Act
        result = run_daily_log_analysis(mock_settings)

        # Assert
        assert result["logs_fetched"] == 3
        assert result["groups_found"] == 1
        assert result["issues_created"] == 1
        assert result["issues_updated"] == 0

        # Verify call sequence
        mock_fetch.assert_called_once()
        assert mock_parse.call_count == 3
        mock_group.assert_called_once()
        mock_analyze.assert_called_once()
        mock_find.assert_called_once()
        mock_create.assert_called_once()
        mock_append.assert_not_called()

    @freeze_time("2024-01-15T14:00:00Z")
    @patch("pipeline.upsert_tracking")
    @patch("pipeline.triage")
    @patch("pipeline.bulk_get_tracking")
    @patch("pipeline.ensure_table_exists")
    @patch("pipeline.get_error_time_window")
    @patch("pipeline.create_issue")
    @patch("pipeline.append_comment_to_issue")
    @patch("pipeline.find_existing_issue_by_fingerprint")
    @patch("pipeline.analyze_error_group")
    @patch("pipeline.group_errors")
    @patch("pipeline.parse_log_entry")
    @patch("pipeline.fetch_error_entries")
    @patch("pipeline.build_github_client")
    @patch("pipeline.build_client")
    def test_full_pipeline_workflow_updating_existing_issue(
        self,
        mock_build_gemini,
        mock_build_github,
        mock_fetch,
        mock_parse,
        mock_group,
        mock_analyze,
        mock_find,
        mock_append,
        mock_create,
        mock_get_time_window,
        mock_ensure_table,
        mock_bulk_get,
        mock_triage,
        mock_upsert,
        mock_settings,
        sample_error_groups,
        sample_gemini_analysis_append_comment,
        sample_existing_issue,
        sample_created_comment,
    ):
        """Test full pipeline workflow updating an existing issue."""
        from pipeline import run_daily_log_analysis

        # Arrange
        mock_get_time_window.return_value = (
            datetime(2024, 1, 14, 14, 0, 0, tzinfo=timezone.utc),
            datetime(2024, 1, 15, 14, 0, 0, tzinfo=timezone.utc),
        )
        mock_fetch.return_value = []
        mock_group.return_value = sample_error_groups[:1]
        mock_bulk_get.return_value = {}
        mock_triage.return_value = TriageResult.ANALYZE_NEW
        mock_analyze.return_value = sample_gemini_analysis_append_comment
        mock_find.return_value = sample_existing_issue
        mock_append.return_value = sample_created_comment

        # Act
        result = run_daily_log_analysis(mock_settings)

        # Assert
        assert result["issues_created"] == 0
        assert result["issues_updated"] == 1

        mock_find.assert_called_once()
        mock_append.assert_called_once()
        mock_create.assert_not_called()

    @freeze_time("2024-01-15T14:00:00Z")
    @patch("pipeline.upsert_tracking")
    @patch("pipeline.triage")
    @patch("pipeline.bulk_get_tracking")
    @patch("pipeline.ensure_table_exists")
    @patch("pipeline.get_error_time_window")
    @patch("pipeline.analyze_error_group")
    @patch("pipeline.group_errors")
    @patch("pipeline.parse_log_entry")
    @patch("pipeline.fetch_error_entries")
    @patch("pipeline.build_github_client")
    @patch("pipeline.build_client")
    def test_pipeline_with_no_actionable_errors(
        self,
        mock_build_gemini,
        mock_build_github,
        mock_fetch,
        mock_parse,
        mock_group,
        mock_analyze,
        mock_get_time_window,
        mock_ensure_table,
        mock_bulk_get,
        mock_triage,
        mock_upsert,
        mock_settings,
        sample_error_groups,
        sample_gemini_analysis_no_action,
    ):
        """Test pipeline when Gemini recommends no action for any group."""
        from pipeline import run_daily_log_analysis

        # Arrange
        mock_get_time_window.return_value = (
            datetime(2024, 1, 14, 14, 0, 0, tzinfo=timezone.utc),
            datetime(2024, 1, 15, 14, 0, 0, tzinfo=timezone.utc),
        )
        mock_fetch.return_value = []
        mock_group.return_value = sample_error_groups
        mock_bulk_get.return_value = {}
        mock_triage.return_value = TriageResult.ANALYZE_NEW
        mock_analyze.return_value = sample_gemini_analysis_no_action

        # Act
        result = run_daily_log_analysis(mock_settings)

        # Assert
        assert result["groups_found"] == len(sample_error_groups)
        assert result["issues_created"] == 0
        assert result["issues_updated"] == 0
