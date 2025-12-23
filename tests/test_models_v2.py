"""
TDD Tests for v2 models and enums in log-error-analyzer.

These tests are written BEFORE implementation (TDD approach).
They will FAIL initially until the models are implemented.

Tests cover:
1. Disposition enum - actionable, accepted, temporary, resolved
2. TriageResult enum - SKIP, ANALYZE_NEW, ANALYZE_REGRESSION, UPDATE_ISSUE
3. ErrorTracking model - Full error tracking with disposition and GitHub integration
4. Enhanced GeminiIssueAnalysis - New fields for v2 analysis

Beads Issue: FIRMS-3zr
"""

import pytest
from datetime import datetime, timezone, timedelta
from pydantic import ValidationError
import sys
import os

# Add app directory to path for imports
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "app"))


# =============================================================================
# Fixtures
# =============================================================================


@pytest.fixture
def sample_datetime():
    """Sample datetime for testing."""
    return datetime(2024, 1, 15, 10, 30, 0, tzinfo=timezone.utc)


@pytest.fixture
def minimal_error_tracking_data(sample_datetime):
    """Minimal required data for creating an ErrorTracking model."""
    return {
        "fingerprint": "abc123def456",
        "service_name": "import-delta",
        "canonical_message": "RuntimeError: Connection timeout",
        "first_seen": sample_datetime,
        "last_seen": sample_datetime,
        "total_count": 1,
        "disposition": "actionable",
    }


# =============================================================================
# Test 1-4: Disposition Enum Values (TDD - will FAIL initially)
# =============================================================================


def test_disposition_enum_has_actionable_value():
    """Test Disposition enum has 'actionable' value."""
    from models import Disposition

    assert hasattr(Disposition, "actionable") or "actionable" in [d.value for d in Disposition]
    assert Disposition.actionable.value == "actionable"


def test_disposition_enum_has_accepted_value():
    """Test Disposition enum has 'accepted' value."""
    from models import Disposition

    assert hasattr(Disposition, "accepted") or "accepted" in [d.value for d in Disposition]
    assert Disposition.accepted.value == "accepted"


def test_disposition_enum_has_temporary_value():
    """Test Disposition enum has 'temporary' value."""
    from models import Disposition

    assert hasattr(Disposition, "temporary") or "temporary" in [d.value for d in Disposition]
    assert Disposition.temporary.value == "temporary"


def test_disposition_enum_has_resolved_value():
    """Test Disposition enum has 'resolved' value."""
    from models import Disposition

    assert hasattr(Disposition, "resolved") or "resolved" in [d.value for d in Disposition]
    assert Disposition.resolved.value == "resolved"


# =============================================================================
# Test 5-8: TriageResult Enum Values (TDD - will FAIL initially)
# =============================================================================


def test_triage_result_enum_has_skip_value():
    """Test TriageResult enum has 'SKIP' value."""
    from models import TriageResult

    assert hasattr(TriageResult, "SKIP")
    assert TriageResult.SKIP.value == "SKIP"


def test_triage_result_enum_has_analyze_new_value():
    """Test TriageResult enum has 'ANALYZE_NEW' value."""
    from models import TriageResult

    assert hasattr(TriageResult, "ANALYZE_NEW")
    assert TriageResult.ANALYZE_NEW.value == "ANALYZE_NEW"


def test_triage_result_enum_has_analyze_regression_value():
    """Test TriageResult enum has 'ANALYZE_REGRESSION' value."""
    from models import TriageResult

    assert hasattr(TriageResult, "ANALYZE_REGRESSION")
    assert TriageResult.ANALYZE_REGRESSION.value == "ANALYZE_REGRESSION"


def test_triage_result_enum_has_update_issue_value():
    """Test TriageResult enum has 'UPDATE_ISSUE' value."""
    from models import TriageResult

    assert hasattr(TriageResult, "UPDATE_ISSUE")
    assert TriageResult.UPDATE_ISSUE.value == "UPDATE_ISSUE"


# =============================================================================
# Test 9-12: ErrorTracking Model (TDD - will FAIL initially)
# =============================================================================


def test_error_tracking_model_requires_fingerprint(minimal_error_tracking_data):
    """Test ErrorTracking raises ValidationError when fingerprint is missing."""
    from models import ErrorTracking

    del minimal_error_tracking_data["fingerprint"]

    with pytest.raises(ValidationError) as exc_info:
        ErrorTracking(**minimal_error_tracking_data)

    error_str = str(exc_info.value).lower()
    assert "fingerprint" in error_str


def test_error_tracking_model_requires_service_name(minimal_error_tracking_data):
    """Test ErrorTracking raises ValidationError when service_name is missing."""
    from models import ErrorTracking

    del minimal_error_tracking_data["service_name"]

    with pytest.raises(ValidationError) as exc_info:
        ErrorTracking(**minimal_error_tracking_data)

    error_str = str(exc_info.value).lower()
    assert "service_name" in error_str


def test_error_tracking_model_has_disposition_field(minimal_error_tracking_data):
    """Test ErrorTracking model has disposition field that accepts Disposition enum."""
    from models import ErrorTracking, Disposition

    # Arrange - use Disposition enum value
    minimal_error_tracking_data["disposition"] = Disposition.actionable

    # Act
    tracking = ErrorTracking(**minimal_error_tracking_data)

    # Assert
    assert hasattr(tracking, "disposition")
    assert tracking.disposition == Disposition.actionable


def test_error_tracking_model_has_github_issue_number_field(minimal_error_tracking_data):
    """Test ErrorTracking model has github_issue_number field."""
    from models import ErrorTracking

    # Arrange - add github_issue_number
    minimal_error_tracking_data["github_issue_number"] = 42

    # Act
    tracking = ErrorTracking(**minimal_error_tracking_data)

    # Assert
    assert hasattr(tracking, "github_issue_number")
    assert tracking.github_issue_number == 42


# =============================================================================
# Test 13-15: Enhanced GeminiIssueAnalysis (TDD - will FAIL initially)
# =============================================================================


@pytest.fixture
def valid_v1_gemini_analysis_data():
    """Valid v1 fields for GeminiIssueAnalysis."""
    return {
        "title": "BigQuery Connection Timeout in import-delta",
        "summary": "Connection timeouts occurring when querying BigQuery.",
        "root_cause": "Network latency or connection pool exhaustion.",
        "suggested_fix": "Implement retry logic with exponential backoff.",
        "test_suggestions": "Add integration tests with mock timeouts.",
        "severity": "high",
        "probable_cause_type": "infrastructure",
        "should_open_issue": True,
        "should_append_comment": False,
        "should_attempt_pr": False,
    }


def test_gemini_issue_analysis_has_disposition_field(valid_v1_gemini_analysis_data):
    """Test GeminiIssueAnalysis has disposition field (v2 enhancement)."""
    from models import GeminiIssueAnalysis

    # Arrange - add v2 fields
    valid_v1_gemini_analysis_data["disposition"] = "actionable"
    valid_v1_gemini_analysis_data["disposition_reason"] = "New error pattern"
    valid_v1_gemini_analysis_data["likely_already_fixed"] = False
    valid_v1_gemini_analysis_data["related_files"] = []

    # Act
    analysis = GeminiIssueAnalysis(**valid_v1_gemini_analysis_data)

    # Assert
    assert hasattr(analysis, "disposition")
    assert analysis.disposition == "actionable"


def test_gemini_issue_analysis_has_likely_already_fixed_field(valid_v1_gemini_analysis_data):
    """Test GeminiIssueAnalysis has likely_already_fixed field (v2 enhancement)."""
    from models import GeminiIssueAnalysis

    # Arrange - add v2 fields
    valid_v1_gemini_analysis_data["disposition"] = "actionable"
    valid_v1_gemini_analysis_data["disposition_reason"] = "New error pattern"
    valid_v1_gemini_analysis_data["likely_already_fixed"] = True
    valid_v1_gemini_analysis_data["related_files"] = []

    # Act
    analysis = GeminiIssueAnalysis(**valid_v1_gemini_analysis_data)

    # Assert
    assert hasattr(analysis, "likely_already_fixed")
    assert analysis.likely_already_fixed is True


def test_gemini_issue_analysis_has_related_files_field(valid_v1_gemini_analysis_data):
    """Test GeminiIssueAnalysis has related_files field (v2 enhancement)."""
    from models import GeminiIssueAnalysis

    # Arrange - add v2 fields
    valid_v1_gemini_analysis_data["disposition"] = "actionable"
    valid_v1_gemini_analysis_data["disposition_reason"] = "New error pattern"
    valid_v1_gemini_analysis_data["likely_already_fixed"] = False
    valid_v1_gemini_analysis_data["related_files"] = ["app/bigquery_client.py", "app/retry_utils.py"]

    # Act
    analysis = GeminiIssueAnalysis(**valid_v1_gemini_analysis_data)

    # Assert
    assert hasattr(analysis, "related_files")
    assert analysis.related_files == ["app/bigquery_client.py", "app/retry_utils.py"]
