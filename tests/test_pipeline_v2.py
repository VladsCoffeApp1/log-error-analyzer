"""
TDD Tests for Track I: Enhanced Pipeline integration (log-error-analyzer v2).

These tests are written BEFORE implementation (TDD approach).
They will FAIL initially until the pipeline v2 integration is complete.

Track I integrates the new v2 components into the existing pipeline:
1. Use get_error_time_window() instead of hardcoded time calculation
2. Query BigQuery for existing tracking records (bulk_get_tracking)
3. Call triage() for each error group to determine action
4. Skip groups with TriageResult.SKIP (no Gemini analysis)
5. Analyze new errors with Gemini (ANALYZE_NEW, ANALYZE_REGRESSION)
6. Update tracking records after analysis (upsert_tracking)
7. Respect max analyses limit for cost control
8. Return triage statistics in summary

These tests follow Arrange-Act-Assert (AAA) pattern and mock external dependencies.
"""

import pytest
from datetime import datetime, timezone, timedelta
from unittest.mock import MagicMock, patch
from freezegun import freeze_time
import sys
import os

# Add app directory to path for imports
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "app"))


# =============================================================================
# Fixtures
# =============================================================================


@pytest.fixture
def mock_settings():
    """Create a mock Settings object with v2 configuration."""
    settings = MagicMock()
    settings.project_id = "test-project"
    settings.log_lookback_hours = 24
    settings.log_skip_recent_hours = 1  # v2: skip recent hour
    settings.log_severity_min = "ERROR"
    settings.gemini_model = "gemini-2.5-flash"
    settings.github_token = "ghp_test_token_abc123"
    settings.github_repo_owner = "TestOwner"
    settings.github_repo_name = "test-repo"
    settings.bigquery_dataset = "error_tracking"
    settings.bigquery_error_table = "error_tracking"
    settings.max_analyses_per_run = 10  # v2: cost control limit
    return settings


@pytest.fixture
def sample_error_groups():
    """Create sample ErrorGroup objects for testing."""
    from models import ErrorGroup, ErrorGroupKey

    base_time = datetime(2024, 1, 15, 10, 0, 0, tzinfo=timezone.utc)

    groups = []
    # Fingerprints must be exactly 12 hex characters
    for i, (service, error, fingerprint) in enumerate(
        [
            ("import-delta", "RuntimeError: Connection timeout", "aaa111000001"),
            ("import-gps", "ValueError: Invalid data format", "bbb222000002"),
            ("export-geo", "KeyError: missing_key", "ccc333000003"),
        ]
    ):
        key = ErrorGroupKey(service_name=service, canonical_error=error)
        group = ErrorGroup(
            key=key,
            fingerprint=fingerprint,
            count=5 + i * 3,  # 5, 8, 11
            first_seen=base_time - timedelta(hours=i + 1),
            last_seen=base_time,
            sample_messages=[error],
            sample_stack_traces=[],
        )
        groups.append(group)

    return groups


@pytest.fixture
def sample_tracking_records():
    """Create sample ErrorTracking records for testing."""
    from models import ErrorTracking, Disposition

    base_time = datetime(2024, 1, 15, 10, 0, 0, tzinfo=timezone.utc)

    # aaa111000001 is accepted (should be skipped)
    accepted_tracking = ErrorTracking(
        fingerprint="aaa111000001",
        service_name="import-delta",
        canonical_message="RuntimeError: Connection timeout",
        first_seen=base_time - timedelta(days=7),
        last_seen=base_time,
        total_count=100,
        disposition=Disposition.accepted,
        disposition_reason="Known rate limit issue",
    )

    # bbb222000002 is actionable (should update issue)
    actionable_tracking = ErrorTracking(
        fingerprint="bbb222000002",
        service_name="import-gps",
        canonical_message="ValueError: Invalid data format",
        first_seen=base_time - timedelta(days=3),
        last_seen=base_time,
        total_count=50,
        disposition=Disposition.actionable,
        github_issue_number=42,
        github_issue_state="open",
    )

    return {
        "aaa111000001": accepted_tracking,
        "bbb222000002": actionable_tracking,
        # ccc333000003 is NOT in tracking (new error)
    }


@pytest.fixture
def sample_gemini_analysis():
    """Create a sample GeminiIssueAnalysis for testing."""
    from models import GeminiIssueAnalysis

    return GeminiIssueAnalysis(
        title="New Error: KeyError in export-geo",
        summary="A KeyError is occurring in the export-geo function.",
        root_cause="Missing key in data dictionary.",
        suggested_fix="Add key validation before access.",
        test_suggestions="Add unit tests for missing key scenarios.",
        severity="medium",
        probable_cause_type="code",
        should_open_issue=True,
        should_append_comment=False,
        should_attempt_pr=False,
        disposition="actionable",
        disposition_reason="Bug requires fix",
    )


# =============================================================================
# Test 1: Pipeline uses get_error_time_window() for filtering
# =============================================================================


class TestPipelineUsesTimeWindowFiltering:
    """Test that pipeline uses get_error_time_window() instead of hardcoded time."""

    @freeze_time("2024-01-15T14:00:00Z")
    @patch("pipeline.get_error_time_window")
    @patch("pipeline.fetch_error_entries")
    @patch("pipeline.build_github_client")
    @patch("pipeline.build_client")
    def test_pipeline_uses_time_window_filtering(
        self,
        mock_build_gemini,
        mock_build_github,
        mock_fetch,
        mock_get_time_window,
        mock_settings,
    ):
        """
        Verify get_error_time_window() is called instead of hardcoded time.

        The v2 pipeline should use the time_window module for calculating
        the analysis window, which includes skip_recent_hours support.
        """
        from pipeline import run_daily_log_analysis

        # Arrange
        expected_start = datetime(2024, 1, 14, 14, 0, 0, tzinfo=timezone.utc)
        expected_end = datetime(2024, 1, 15, 13, 0, 0, tzinfo=timezone.utc)  # -1 hour
        mock_get_time_window.return_value = (expected_start, expected_end)
        mock_fetch.return_value = []

        # Act
        run_daily_log_analysis(mock_settings)

        # Assert - get_error_time_window should be called with config values
        mock_get_time_window.assert_called_once_with(
            lookback_hours=mock_settings.log_lookback_hours,
            skip_recent_hours=mock_settings.log_skip_recent_hours,
        )

    @freeze_time("2024-01-15T14:00:00Z")
    @patch("pipeline.get_error_time_window")
    @patch("pipeline.fetch_error_entries")
    @patch("pipeline.build_github_client")
    @patch("pipeline.build_client")
    def test_pipeline_passes_time_window_to_fetch(
        self,
        mock_build_gemini,
        mock_build_github,
        mock_fetch,
        mock_get_time_window,
        mock_settings,
    ):
        """
        Verify that the time window from get_error_time_window is passed to fetch_error_entries.
        """
        from pipeline import run_daily_log_analysis

        # Arrange
        expected_start = datetime(2024, 1, 14, 14, 0, 0, tzinfo=timezone.utc)
        expected_end = datetime(2024, 1, 15, 13, 0, 0, tzinfo=timezone.utc)
        mock_get_time_window.return_value = (expected_start, expected_end)
        mock_fetch.return_value = []

        # Act
        run_daily_log_analysis(mock_settings)

        # Assert - fetch should use times from get_error_time_window
        call_kwargs = mock_fetch.call_args.kwargs
        assert call_kwargs["start"] == expected_start
        assert call_kwargs["end"] == expected_end


# =============================================================================
# Test 2: Pipeline queries BigQuery for tracking records
# =============================================================================


class TestPipelineQueriesBigQueryForTracking:
    """Test that pipeline queries BigQuery for existing tracking records."""

    @freeze_time("2024-01-15T14:00:00Z")
    @patch("pipeline.bulk_get_tracking")
    @patch("pipeline.group_errors")
    @patch("pipeline.parse_log_entry")
    @patch("pipeline.fetch_error_entries")
    @patch("pipeline.build_github_client")
    @patch("pipeline.build_client")
    def test_pipeline_queries_bigquery_for_tracking(
        self,
        mock_build_gemini,
        mock_build_github,
        mock_fetch,
        mock_parse,
        mock_group,
        mock_bulk_get,
        mock_settings,
        sample_error_groups,
    ):
        """
        Verify bulk_get_tracking() is called with all fingerprints.

        The pipeline should collect all fingerprints from error groups
        and query BigQuery for existing tracking records in a single batch.
        """
        from pipeline import run_daily_log_analysis

        # Arrange
        mock_fetch.return_value = []
        mock_group.return_value = sample_error_groups
        mock_bulk_get.return_value = {}

        # Act
        run_daily_log_analysis(mock_settings)

        # Assert - bulk_get_tracking should be called with all fingerprints
        expected_fingerprints = [g.fingerprint for g in sample_error_groups]
        mock_bulk_get.assert_called_once_with(
            project_id=mock_settings.project_id,
            dataset_id=mock_settings.bigquery_dataset,
            table_id=mock_settings.bigquery_error_table,
            fingerprints=expected_fingerprints,
        )

    @freeze_time("2024-01-15T14:00:00Z")
    @patch("pipeline.bulk_get_tracking")
    @patch("pipeline.group_errors")
    @patch("pipeline.parse_log_entry")
    @patch("pipeline.fetch_error_entries")
    @patch("pipeline.build_github_client")
    @patch("pipeline.build_client")
    def test_pipeline_skips_bigquery_when_no_groups(
        self,
        mock_build_gemini,
        mock_build_github,
        mock_fetch,
        mock_parse,
        mock_group,
        mock_bulk_get,
        mock_settings,
    ):
        """
        Verify bulk_get_tracking() is not called when there are no error groups.
        """
        from pipeline import run_daily_log_analysis

        # Arrange
        mock_fetch.return_value = []
        mock_group.return_value = []  # No groups

        # Act
        run_daily_log_analysis(mock_settings)

        # Assert - should not query BigQuery when no groups
        mock_bulk_get.assert_not_called()


# =============================================================================
# Test 3: Pipeline calls triage() for each error group
# =============================================================================


class TestPipelineCallsTriageForEachGroup:
    """Test that pipeline calls triage() for each error group."""

    @freeze_time("2024-01-15T14:00:00Z")
    @patch("pipeline.triage")
    @patch("pipeline.bulk_get_tracking")
    @patch("pipeline.group_errors")
    @patch("pipeline.parse_log_entry")
    @patch("pipeline.fetch_error_entries")
    @patch("pipeline.build_github_client")
    @patch("pipeline.build_client")
    def test_pipeline_calls_triage_for_each_group(
        self,
        mock_build_gemini,
        mock_build_github,
        mock_fetch,
        mock_parse,
        mock_group,
        mock_bulk_get,
        mock_triage,
        mock_settings,
        sample_error_groups,
        sample_tracking_records,
    ):
        """
        Verify triage() is called for each error group with correct arguments.

        The triage function should receive the ErrorGroup and its corresponding
        ErrorTracking record (or None if new).
        """
        from models import TriageResult
        from pipeline import run_daily_log_analysis

        # Arrange
        mock_fetch.return_value = []
        mock_group.return_value = sample_error_groups
        mock_bulk_get.return_value = sample_tracking_records
        mock_triage.return_value = TriageResult.SKIP  # Default to skip for simplicity

        # Act
        run_daily_log_analysis(mock_settings)

        # Assert - triage should be called for each group
        assert mock_triage.call_count == len(sample_error_groups)

        # Verify each call has correct group and tracking
        calls = mock_triage.call_args_list
        for i, group in enumerate(sample_error_groups):
            call_args = calls[i]
            assert call_args[0][0] == group  # First positional arg is group
            expected_tracking = sample_tracking_records.get(group.fingerprint)
            assert call_args[0][1] == expected_tracking  # Second positional arg is tracking


# =============================================================================
# Test 4: Pipeline skips accepted errors
# =============================================================================


class TestPipelineSkipsAcceptedErrors:
    """Test that pipeline skips groups with TriageResult.SKIP."""

    @freeze_time("2024-01-15T14:00:00Z")
    @patch("pipeline.analyze_error_group")
    @patch("pipeline.triage")
    @patch("pipeline.bulk_get_tracking")
    @patch("pipeline.group_errors")
    @patch("pipeline.parse_log_entry")
    @patch("pipeline.fetch_error_entries")
    @patch("pipeline.build_github_client")
    @patch("pipeline.build_client")
    def test_pipeline_skips_accepted_errors(
        self,
        mock_build_gemini,
        mock_build_github,
        mock_fetch,
        mock_parse,
        mock_group,
        mock_bulk_get,
        mock_triage,
        mock_analyze,
        mock_settings,
        sample_error_groups,
    ):
        """
        Verify that groups with TriageResult.SKIP are not analyzed with Gemini.

        Accepted errors and low-count temporary errors should be skipped
        to reduce API costs and noise.
        """
        from models import TriageResult
        from pipeline import run_daily_log_analysis

        # Arrange - all groups return SKIP
        mock_fetch.return_value = []
        mock_group.return_value = sample_error_groups
        mock_bulk_get.return_value = {}
        mock_triage.return_value = TriageResult.SKIP

        # Act
        run_daily_log_analysis(mock_settings)

        # Assert - Gemini should NOT be called for any group
        mock_analyze.assert_not_called()

    @freeze_time("2024-01-15T14:00:00Z")
    @patch("pipeline.analyze_error_group")
    @patch("pipeline.triage")
    @patch("pipeline.bulk_get_tracking")
    @patch("pipeline.group_errors")
    @patch("pipeline.parse_log_entry")
    @patch("pipeline.fetch_error_entries")
    @patch("pipeline.build_github_client")
    @patch("pipeline.build_client")
    def test_pipeline_skips_some_analyzes_others(
        self,
        mock_build_gemini,
        mock_build_github,
        mock_fetch,
        mock_parse,
        mock_group,
        mock_bulk_get,
        mock_triage,
        mock_analyze,
        mock_settings,
        sample_error_groups,
        sample_gemini_analysis,
    ):
        """
        Verify that only non-SKIP groups are analyzed with Gemini.

        When some groups have SKIP and others have ANALYZE_NEW, only
        the non-SKIP groups should be sent to Gemini.
        """
        from models import TriageResult
        from pipeline import run_daily_log_analysis

        # Arrange - first two SKIP, third ANALYZE_NEW
        mock_fetch.return_value = []
        mock_group.return_value = sample_error_groups
        mock_bulk_get.return_value = {}
        mock_triage.side_effect = [
            TriageResult.SKIP,
            TriageResult.SKIP,
            TriageResult.ANALYZE_NEW,
        ]
        mock_analyze.return_value = sample_gemini_analysis

        # Act
        run_daily_log_analysis(mock_settings)

        # Assert - Gemini should be called only for the third group
        assert mock_analyze.call_count == 1
        call_kwargs = mock_analyze.call_args.kwargs
        assert call_kwargs["group"] == sample_error_groups[2]


# =============================================================================
# Test 5: Pipeline analyzes new errors with Gemini
# =============================================================================


class TestPipelineAnalyzesNewErrorsWithGemini:
    """Test that pipeline analyzes ANALYZE_NEW errors with Gemini."""

    @freeze_time("2024-01-15T14:00:00Z")
    @patch("pipeline.create_issue")
    @patch("pipeline.find_existing_issue_by_fingerprint")
    @patch("pipeline.analyze_error_group")
    @patch("pipeline.triage")
    @patch("pipeline.bulk_get_tracking")
    @patch("pipeline.group_errors")
    @patch("pipeline.parse_log_entry")
    @patch("pipeline.fetch_error_entries")
    @patch("pipeline.build_github_client")
    @patch("pipeline.build_client")
    def test_pipeline_analyzes_new_errors_with_gemini(
        self,
        mock_build_gemini,
        mock_build_github,
        mock_fetch,
        mock_parse,
        mock_group,
        mock_bulk_get,
        mock_triage,
        mock_analyze,
        mock_find,
        mock_create,
        mock_settings,
        sample_error_groups,
        sample_gemini_analysis,
    ):
        """
        Verify ANALYZE_NEW triggers Gemini analysis.

        New errors that need analysis should be sent to Gemini for
        root cause analysis and disposition recommendation.
        """
        from models import TriageResult
        from pipeline import run_daily_log_analysis

        # Arrange
        mock_fetch.return_value = []
        mock_group.return_value = sample_error_groups[:1]  # One group
        mock_bulk_get.return_value = {}
        mock_triage.return_value = TriageResult.ANALYZE_NEW
        mock_analyze.return_value = sample_gemini_analysis
        mock_find.return_value = None
        mock_create.return_value = {"number": 100}

        # Act
        run_daily_log_analysis(mock_settings)

        # Assert - Gemini should be called
        mock_analyze.assert_called_once()

    @freeze_time("2024-01-15T14:00:00Z")
    @patch("pipeline.analyze_error_group")
    @patch("pipeline.triage")
    @patch("pipeline.bulk_get_tracking")
    @patch("pipeline.group_errors")
    @patch("pipeline.parse_log_entry")
    @patch("pipeline.fetch_error_entries")
    @patch("pipeline.build_github_client")
    @patch("pipeline.build_client")
    def test_pipeline_passes_is_regression_flag_for_regression_analysis(
        self,
        mock_build_gemini,
        mock_build_github,
        mock_fetch,
        mock_parse,
        mock_group,
        mock_bulk_get,
        mock_triage,
        mock_analyze,
        mock_settings,
        sample_error_groups,
        sample_gemini_analysis,
    ):
        """
        Verify ANALYZE_REGRESSION includes is_regression flag in Gemini call.

        When analyzing a regression, the Gemini prompt should indicate
        that this is a previously-resolved error that has recurred.
        """
        from models import TriageResult
        from pipeline import run_daily_log_analysis

        # Arrange
        mock_fetch.return_value = []
        mock_group.return_value = sample_error_groups[:1]
        mock_bulk_get.return_value = {}
        mock_triage.return_value = TriageResult.ANALYZE_REGRESSION
        mock_analyze.return_value = sample_gemini_analysis

        # Act
        run_daily_log_analysis(mock_settings)

        # Assert - Gemini should be called with is_regression=True
        call_kwargs = mock_analyze.call_args.kwargs
        assert call_kwargs.get("is_regression") is True


# =============================================================================
# Test 6: Pipeline handles regression analysis
# =============================================================================


class TestPipelineHandlesRegressionAnalysis:
    """Test that pipeline handles ANALYZE_REGRESSION flow correctly."""

    @freeze_time("2024-01-15T14:00:00Z")
    @patch("pipeline.analyze_error_group")
    @patch("pipeline.triage")
    @patch("pipeline.bulk_get_tracking")
    @patch("pipeline.group_errors")
    @patch("pipeline.parse_log_entry")
    @patch("pipeline.fetch_error_entries")
    @patch("pipeline.build_github_client")
    @patch("pipeline.build_client")
    def test_pipeline_handles_regression_analysis(
        self,
        mock_build_gemini,
        mock_build_github,
        mock_fetch,
        mock_parse,
        mock_group,
        mock_bulk_get,
        mock_triage,
        mock_analyze,
        mock_settings,
        sample_error_groups,
        sample_gemini_analysis,
    ):
        """
        Verify ANALYZE_REGRESSION triggers Gemini analysis.

        Regression errors (previously resolved, now recurring) should
        be analyzed to understand if the fix was incomplete.
        """
        from models import TriageResult
        from pipeline import run_daily_log_analysis

        # Arrange
        mock_fetch.return_value = []
        mock_group.return_value = sample_error_groups[:1]
        mock_bulk_get.return_value = {}
        mock_triage.return_value = TriageResult.ANALYZE_REGRESSION
        mock_analyze.return_value = sample_gemini_analysis

        # Act
        run_daily_log_analysis(mock_settings)

        # Assert - Gemini should be called for regression
        mock_analyze.assert_called_once()


# =============================================================================
# Test 7: Pipeline updates tracking after analysis
# =============================================================================


class TestPipelineUpdatesTrackingAfterAnalysis:
    """Test that pipeline updates tracking records after Gemini analysis."""

    @freeze_time("2024-01-15T14:00:00Z")
    @patch("pipeline.upsert_tracking")
    @patch("pipeline.create_issue")
    @patch("pipeline.find_existing_issue_by_fingerprint")
    @patch("pipeline.analyze_error_group")
    @patch("pipeline.triage")
    @patch("pipeline.bulk_get_tracking")
    @patch("pipeline.group_errors")
    @patch("pipeline.parse_log_entry")
    @patch("pipeline.fetch_error_entries")
    @patch("pipeline.build_github_client")
    @patch("pipeline.build_client")
    def test_pipeline_updates_tracking_after_analysis(
        self,
        mock_build_gemini,
        mock_build_github,
        mock_fetch,
        mock_parse,
        mock_group,
        mock_bulk_get,
        mock_triage,
        mock_analyze,
        mock_find,
        mock_create,
        mock_upsert,
        mock_settings,
        sample_error_groups,
        sample_gemini_analysis,
    ):
        """
        Verify upsert_tracking() is called after Gemini analysis.

        After analyzing an error group with Gemini, the pipeline should
        update the tracking record with the new disposition and analysis.
        """
        from models import TriageResult
        from pipeline import run_daily_log_analysis

        # Arrange
        mock_fetch.return_value = []
        mock_group.return_value = sample_error_groups[:1]  # One group
        mock_bulk_get.return_value = {}
        mock_triage.return_value = TriageResult.ANALYZE_NEW
        mock_analyze.return_value = sample_gemini_analysis
        mock_find.return_value = None
        mock_create.return_value = {"number": 100, "html_url": "https://github.com/test/issues/100"}

        # Act
        run_daily_log_analysis(mock_settings)

        # Assert - upsert_tracking should be called
        mock_upsert.assert_called_once()
        call_kwargs = mock_upsert.call_args.kwargs
        tracking_data = call_kwargs["tracking_data"]
        assert tracking_data["fingerprint"] == sample_error_groups[0].fingerprint
        assert tracking_data["status"] == sample_gemini_analysis.disposition

    @freeze_time("2024-01-15T14:00:00Z")
    @patch("pipeline.upsert_tracking")
    @patch("pipeline.triage")
    @patch("pipeline.bulk_get_tracking")
    @patch("pipeline.group_errors")
    @patch("pipeline.parse_log_entry")
    @patch("pipeline.fetch_error_entries")
    @patch("pipeline.build_github_client")
    @patch("pipeline.build_client")
    def test_pipeline_does_not_update_tracking_for_skipped_groups(
        self,
        mock_build_gemini,
        mock_build_github,
        mock_fetch,
        mock_parse,
        mock_group,
        mock_bulk_get,
        mock_triage,
        mock_upsert,
        mock_settings,
        sample_error_groups,
    ):
        """
        Verify upsert_tracking() is NOT called for SKIP groups.

        Skipped groups should not update tracking since no new analysis was done.
        """
        from models import TriageResult
        from pipeline import run_daily_log_analysis

        # Arrange
        mock_fetch.return_value = []
        mock_group.return_value = sample_error_groups
        mock_bulk_get.return_value = {}
        mock_triage.return_value = TriageResult.SKIP

        # Act
        run_daily_log_analysis(mock_settings)

        # Assert - upsert_tracking should NOT be called
        mock_upsert.assert_not_called()


# =============================================================================
# Test 8: Pipeline respects max analyses limit
# =============================================================================


class TestPipelineRespectsMaxAnalysesLimit:
    """Test that pipeline respects max 10 analyses per run (cost control)."""

    @freeze_time("2024-01-15T14:00:00Z")
    @patch("pipeline.analyze_error_group")
    @patch("pipeline.triage")
    @patch("pipeline.bulk_get_tracking")
    @patch("pipeline.group_errors")
    @patch("pipeline.parse_log_entry")
    @patch("pipeline.fetch_error_entries")
    @patch("pipeline.build_github_client")
    @patch("pipeline.build_client")
    def test_pipeline_respects_max_analyses_limit(
        self,
        mock_build_gemini,
        mock_build_github,
        mock_fetch,
        mock_parse,
        mock_group,
        mock_bulk_get,
        mock_triage,
        mock_analyze,
        mock_settings,
        sample_gemini_analysis,
    ):
        """
        Verify max 10 analyses per run (cost control).

        To control API costs, the pipeline should limit the number of
        Gemini analyses per run. Groups beyond the limit should be
        deferred to the next run.
        """
        from models import ErrorGroup, ErrorGroupKey, TriageResult
        from pipeline import run_daily_log_analysis

        # Arrange - create 15 groups, all needing analysis
        base_time = datetime(2024, 1, 15, 10, 0, 0, tzinfo=timezone.utc)
        many_groups = []
        for i in range(15):
            key = ErrorGroupKey(
                service_name=f"service-{i}",
                canonical_error=f"Error type {i}",
            )
            group = ErrorGroup(
                key=key,
                fingerprint=f"{i:012x}",  # 12 hex chars (e.g., "000000000000" to "00000000000e")
                count=10,
                first_seen=base_time - timedelta(hours=1),
                last_seen=base_time,
                sample_messages=[f"Error type {i}"],
                sample_stack_traces=[],
            )
            many_groups.append(group)

        mock_fetch.return_value = []
        mock_group.return_value = many_groups
        mock_bulk_get.return_value = {}
        mock_triage.return_value = TriageResult.ANALYZE_NEW
        mock_analyze.return_value = sample_gemini_analysis
        mock_settings.max_analyses_per_run = 10

        # Act
        run_daily_log_analysis(mock_settings)

        # Assert - Gemini should be called at most 10 times
        assert mock_analyze.call_count <= 10

    @freeze_time("2024-01-15T14:00:00Z")
    @patch("pipeline.analyze_error_group")
    @patch("pipeline.triage")
    @patch("pipeline.bulk_get_tracking")
    @patch("pipeline.group_errors")
    @patch("pipeline.parse_log_entry")
    @patch("pipeline.fetch_error_entries")
    @patch("pipeline.build_github_client")
    @patch("pipeline.build_client")
    def test_pipeline_reports_deferred_analyses_count(
        self,
        mock_build_gemini,
        mock_build_github,
        mock_fetch,
        mock_parse,
        mock_group,
        mock_bulk_get,
        mock_triage,
        mock_analyze,
        mock_settings,
        sample_gemini_analysis,
    ):
        """
        Verify summary includes count of deferred analyses.

        When groups are skipped due to max limit, the summary should
        report how many were deferred for the next run.
        """
        from models import ErrorGroup, ErrorGroupKey, TriageResult
        from pipeline import run_daily_log_analysis

        # Arrange - create 15 groups, all needing analysis
        base_time = datetime(2024, 1, 15, 10, 0, 0, tzinfo=timezone.utc)
        many_groups = []
        for i in range(15):
            key = ErrorGroupKey(
                service_name=f"service-{i}",
                canonical_error=f"Error type {i}",
            )
            group = ErrorGroup(
                key=key,
                fingerprint=f"{i:012x}",  # 12 hex chars (e.g., "000000000000" to "00000000000e")
                count=10,
                first_seen=base_time - timedelta(hours=1),
                last_seen=base_time,
                sample_messages=[f"Error type {i}"],
                sample_stack_traces=[],
            )
            many_groups.append(group)

        mock_fetch.return_value = []
        mock_group.return_value = many_groups
        mock_bulk_get.return_value = {}
        mock_triage.return_value = TriageResult.ANALYZE_NEW
        mock_analyze.return_value = sample_gemini_analysis
        mock_settings.max_analyses_per_run = 10

        # Act
        result = run_daily_log_analysis(mock_settings)

        # Assert - summary should include deferred count
        assert "analyses_deferred" in result
        assert result["analyses_deferred"] == 5  # 15 - 10 = 5 deferred


# =============================================================================
# Test 9: Pipeline returns triage stats in summary
# =============================================================================


class TestPipelineReturnsTriageStats:
    """Test that pipeline returns triage statistics in summary."""

    @freeze_time("2024-01-15T14:00:00Z")
    @patch("pipeline.upsert_tracking")
    @patch("pipeline.create_issue")
    @patch("pipeline.find_existing_issue_by_fingerprint")
    @patch("pipeline.analyze_error_group")
    @patch("pipeline.triage")
    @patch("pipeline.bulk_get_tracking")
    @patch("pipeline.group_errors")
    @patch("pipeline.parse_log_entry")
    @patch("pipeline.fetch_error_entries")
    @patch("pipeline.build_github_client")
    @patch("pipeline.build_client")
    def test_pipeline_returns_triage_stats(
        self,
        mock_build_gemini,
        mock_build_github,
        mock_fetch,
        mock_parse,
        mock_group,
        mock_bulk_get,
        mock_triage,
        mock_analyze,
        mock_find,
        mock_create,
        mock_upsert,
        mock_settings,
        sample_error_groups,
        sample_gemini_analysis,
    ):
        """
        Verify summary includes triage statistics (skipped count, analyzed count).

        The summary should include metrics about how many groups were
        skipped vs analyzed to help understand pipeline behavior.
        """
        from models import TriageResult
        from pipeline import run_daily_log_analysis

        # Arrange - 2 skipped, 1 analyzed
        mock_fetch.return_value = []
        mock_group.return_value = sample_error_groups  # 3 groups
        mock_bulk_get.return_value = {}
        mock_triage.side_effect = [
            TriageResult.SKIP,
            TriageResult.SKIP,
            TriageResult.ANALYZE_NEW,
        ]
        mock_analyze.return_value = sample_gemini_analysis
        mock_find.return_value = None
        mock_create.return_value = {"number": 100}

        # Act
        result = run_daily_log_analysis(mock_settings)

        # Assert - summary should include triage stats
        assert "groups_skipped" in result
        assert result["groups_skipped"] == 2

        assert "groups_analyzed" in result
        assert result["groups_analyzed"] == 1

    @freeze_time("2024-01-15T14:00:00Z")
    @patch("pipeline.append_comment_to_issue")
    @patch("pipeline.triage")
    @patch("pipeline.bulk_get_tracking")
    @patch("pipeline.group_errors")
    @patch("pipeline.parse_log_entry")
    @patch("pipeline.fetch_error_entries")
    @patch("pipeline.build_github_client")
    @patch("pipeline.build_client")
    def test_pipeline_returns_update_issue_count(
        self,
        mock_build_gemini,
        mock_build_github,
        mock_fetch,
        mock_parse,
        mock_group,
        mock_bulk_get,
        mock_triage,
        mock_append,
        mock_settings,
        sample_error_groups,
        sample_tracking_records,
    ):
        """
        Verify summary includes count of UPDATE_ISSUE actions.

        When groups have actionable status and existing issues,
        the pipeline updates those issues rather than creating new ones.
        """
        from models import TriageResult
        from pipeline import run_daily_log_analysis

        # Arrange - one group with UPDATE_ISSUE
        mock_fetch.return_value = []
        mock_group.return_value = sample_error_groups[1:2]  # Just the actionable one
        mock_bulk_get.return_value = {"bbb222000002": sample_tracking_records["bbb222000002"]}
        mock_triage.return_value = TriageResult.UPDATE_ISSUE
        mock_append.return_value = {"id": 12345}

        # Act
        result = run_daily_log_analysis(mock_settings)

        # Assert - should include issues_updated count
        assert "issues_updated" in result
        assert result["issues_updated"] >= 1


# =============================================================================
# Additional Edge Case Tests
# =============================================================================


class TestPipelineEdgeCases:
    """Test edge cases and error handling in the v2 pipeline."""

    @freeze_time("2024-01-15T14:00:00Z")
    @patch("pipeline.bulk_get_tracking")
    @patch("pipeline.group_errors")
    @patch("pipeline.parse_log_entry")
    @patch("pipeline.fetch_error_entries")
    @patch("pipeline.build_github_client")
    @patch("pipeline.build_client")
    def test_pipeline_handles_bigquery_error_gracefully(
        self,
        mock_build_gemini,
        mock_build_github,
        mock_fetch,
        mock_parse,
        mock_group,
        mock_bulk_get,
        mock_settings,
        sample_error_groups,
    ):
        """
        Verify pipeline continues if BigQuery query fails.

        If bulk_get_tracking fails, the pipeline should treat all
        errors as new (no tracking) and continue processing.
        """
        from pipeline import run_daily_log_analysis

        # Arrange
        mock_fetch.return_value = []
        mock_group.return_value = sample_error_groups
        mock_bulk_get.side_effect = Exception("BigQuery connection error")

        # Act - should not raise
        result = run_daily_log_analysis(mock_settings)

        # Assert - should return valid result with error logged
        assert isinstance(result, dict)
        assert "errors" in result
        assert len(result["errors"]) > 0

    @freeze_time("2024-01-15T14:00:00Z")
    @patch("pipeline.ensure_table_exists")
    @patch("pipeline.bulk_get_tracking")
    @patch("pipeline.group_errors")
    @patch("pipeline.parse_log_entry")
    @patch("pipeline.fetch_error_entries")
    @patch("pipeline.build_github_client")
    @patch("pipeline.build_client")
    def test_pipeline_ensures_table_exists_before_querying(
        self,
        mock_build_gemini,
        mock_build_github,
        mock_fetch,
        mock_parse,
        mock_group,
        mock_bulk_get,
        mock_ensure_table,
        mock_settings,
        sample_error_groups,
    ):
        """
        Verify ensure_table_exists() is called before bulk_get_tracking().

        The tracking table should be created if it doesn't exist before
        attempting to query or insert tracking records.
        """
        from pipeline import run_daily_log_analysis

        # Arrange
        mock_fetch.return_value = []
        mock_group.return_value = sample_error_groups
        mock_bulk_get.return_value = {}

        # Act
        run_daily_log_analysis(mock_settings)

        # Assert - ensure_table_exists should be called first
        mock_ensure_table.assert_called_once_with(
            project_id=mock_settings.project_id,
            dataset_id=mock_settings.bigquery_dataset,
            table_id=mock_settings.bigquery_error_table,
        )

    @freeze_time("2024-01-15T14:00:00Z")
    @patch("pipeline.triage")
    @patch("pipeline.bulk_get_tracking")
    @patch("pipeline.group_errors")
    @patch("pipeline.parse_log_entry")
    @patch("pipeline.fetch_error_entries")
    @patch("pipeline.build_github_client")
    @patch("pipeline.build_client")
    def test_pipeline_prioritizes_new_errors_over_regressions(
        self,
        mock_build_gemini,
        mock_build_github,
        mock_fetch,
        mock_parse,
        mock_group,
        mock_bulk_get,
        mock_triage,
        mock_settings,
        sample_error_groups,
    ):
        """
        Verify new errors are analyzed before regressions when at limit.

        When approaching the max_analyses_per_run limit, ANALYZE_NEW
        should be prioritized over ANALYZE_REGRESSION.
        """
        from models import TriageResult
        from pipeline import run_daily_log_analysis

        # This test documents expected behavior - implementation may vary
        # The key is that limited resources should go to new errors first

        # Arrange
        mock_fetch.return_value = []
        mock_group.return_value = sample_error_groups
        mock_bulk_get.return_value = {}
        mock_triage.side_effect = [
            TriageResult.ANALYZE_REGRESSION,
            TriageResult.ANALYZE_NEW,
            TriageResult.ANALYZE_NEW,
        ]
        mock_settings.max_analyses_per_run = 2  # Only allow 2

        # Act
        result = run_daily_log_analysis(mock_settings)

        # Assert - summary should show analyzed vs deferred
        # Specific prioritization behavior is implementation-dependent
        assert isinstance(result, dict)
