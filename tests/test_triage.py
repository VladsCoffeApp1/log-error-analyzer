"""
TDD Tests for triage logic in log-error-analyzer v2.

These tests are written BEFORE implementation (TDD approach).
They will FAIL initially until the triage module is implemented.

The triage function determines what action to take for an error group:
- New errors -> ANALYZE_NEW
- Accepted errors -> SKIP
- Temporary errors below threshold -> SKIP
- Temporary errors above threshold -> ANALYZE_NEW
- Resolved errors that recur -> ANALYZE_REGRESSION
- Actionable errors -> UPDATE_ISSUE

Beads Issue: FIRMS-1c4
"""

import pytest
from datetime import datetime, timezone, timedelta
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
def sample_error_group_key():
    """Sample ErrorGroupKey for testing."""
    from models import ErrorGroupKey

    return ErrorGroupKey(
        service_name="import-delta",
        canonical_error="RuntimeError: Connection timeout",
    )


@pytest.fixture
def sample_error_group(sample_error_group_key, sample_datetime):
    """Sample ErrorGroup with default count of 5."""
    from models import ErrorGroup

    return ErrorGroup(
        key=sample_error_group_key,
        fingerprint="abc123def456",
        count=5,
        first_seen=sample_datetime - timedelta(hours=2),
        last_seen=sample_datetime,
        sample_messages=["RuntimeError: Connection timeout"],
        sample_stack_traces=["Traceback (most recent call last):\n  File ..."],
    )


@pytest.fixture
def high_count_error_group(sample_error_group_key, sample_datetime):
    """ErrorGroup with count above the temporary threshold (default 10)."""
    from models import ErrorGroup

    return ErrorGroup(
        key=sample_error_group_key,
        fingerprint="abc123def456",
        count=15,  # Above default threshold of 10
        first_seen=sample_datetime - timedelta(hours=12),
        last_seen=sample_datetime,
        sample_messages=["RuntimeError: Connection timeout"],
        sample_stack_traces=["Traceback (most recent call last):\n  File ..."],
    )


@pytest.fixture
def sample_tracking_accepted(sample_datetime):
    """ErrorTracking with disposition=accepted."""
    from models import ErrorTracking, Disposition

    return ErrorTracking(
        fingerprint="abc123def456",
        service_name="import-delta",
        canonical_message="RuntimeError: Connection timeout",
        first_seen=sample_datetime - timedelta(days=7),
        last_seen=sample_datetime,
        total_count=100,
        disposition=Disposition.accepted,
        disposition_reason="Known limitation - external API rate limit",
        disposition_set_by="human",
        disposition_set_at=sample_datetime - timedelta(days=1),
    )


@pytest.fixture
def sample_tracking_temporary(sample_datetime):
    """ErrorTracking with disposition=temporary."""
    from models import ErrorTracking, Disposition

    return ErrorTracking(
        fingerprint="abc123def456",
        service_name="import-delta",
        canonical_message="RuntimeError: Connection timeout",
        first_seen=sample_datetime - timedelta(hours=6),
        last_seen=sample_datetime,
        total_count=25,
        disposition=Disposition.temporary,
        disposition_reason="Transient network issue",
        disposition_set_by="gemini",
        disposition_set_at=sample_datetime - timedelta(hours=4),
    )


@pytest.fixture
def sample_tracking_resolved(sample_datetime):
    """ErrorTracking with disposition=resolved."""
    from models import ErrorTracking, Disposition

    return ErrorTracking(
        fingerprint="abc123def456",
        service_name="import-delta",
        canonical_message="RuntimeError: Connection timeout",
        first_seen=sample_datetime - timedelta(days=14),
        last_seen=sample_datetime - timedelta(days=7),
        total_count=50,
        disposition=Disposition.resolved,
        disposition_reason="Fixed in PR #123",
        disposition_set_by="human",
        disposition_set_at=sample_datetime - timedelta(days=7),
        github_issue_number=42,
        github_issue_state="closed",
    )


@pytest.fixture
def sample_tracking_actionable(sample_datetime):
    """ErrorTracking with disposition=actionable."""
    from models import ErrorTracking, Disposition

    return ErrorTracking(
        fingerprint="abc123def456",
        service_name="import-delta",
        canonical_message="RuntimeError: Connection timeout",
        first_seen=sample_datetime - timedelta(days=3),
        last_seen=sample_datetime,
        total_count=75,
        disposition=Disposition.actionable,
        disposition_reason="Bug requires investigation",
        disposition_set_by="gemini",
        disposition_set_at=sample_datetime - timedelta(days=2),
        github_issue_number=42,
        github_issue_state="open",
    )


# =============================================================================
# Test 1: New errors (tracking is None) -> ANALYZE_NEW
# =============================================================================


def test_triage_new_error_returns_analyze_new(sample_error_group):
    """
    Test that new errors (no existing tracking record) return ANALYZE_NEW.

    When an error has never been seen before, we need to analyze it as a new
    error pattern to determine its disposition and potential root cause.
    """
    from models import TriageResult
    from triage import triage

    # Arrange
    group = sample_error_group
    tracking = None  # No existing tracking record

    # Act
    result = triage(group, tracking)

    # Assert
    assert result == TriageResult.ANALYZE_NEW


# =============================================================================
# Test 2: Accepted errors -> SKIP
# =============================================================================


def test_triage_accepted_error_returns_skip(sample_error_group, sample_tracking_accepted):
    """
    Test that accepted errors return SKIP.

    Accepted errors are known limitations or expected behaviors that do not
    require further analysis or action. They should be silently skipped.
    """
    from models import TriageResult
    from triage import triage

    # Arrange
    group = sample_error_group
    tracking = sample_tracking_accepted  # disposition=accepted

    # Act
    result = triage(group, tracking)

    # Assert
    assert result == TriageResult.SKIP


# =============================================================================
# Test 3: Temporary errors below threshold -> SKIP
# =============================================================================


def test_triage_temporary_error_below_threshold_returns_skip(sample_error_group, sample_tracking_temporary):
    """
    Test that temporary errors below the threshold return SKIP.

    Temporary errors (like transient network issues) should only be escalated
    if they exceed a configurable threshold (default: 10 occurrences in 24h).
    Errors below this threshold are likely noise and should be skipped.
    """
    from models import TriageResult
    from triage import triage, TEMPORARY_THRESHOLD

    # Arrange
    group = sample_error_group  # count=5, below default threshold of 10
    tracking = sample_tracking_temporary  # disposition=temporary

    # Precondition: verify we're below the threshold
    assert group.count < TEMPORARY_THRESHOLD

    # Act
    result = triage(group, tracking)

    # Assert
    assert result == TriageResult.SKIP


# =============================================================================
# Test 4: Temporary errors above threshold -> ANALYZE_NEW
# =============================================================================


def test_triage_temporary_error_above_threshold_returns_analyze_new(high_count_error_group, sample_tracking_temporary):
    """
    Test that temporary errors above the threshold return ANALYZE_NEW.

    When a temporary error exceeds the occurrence threshold, it suggests the
    issue is more persistent than initially thought and needs re-analysis
    to determine if the disposition should be changed to actionable.
    """
    from models import TriageResult
    from triage import triage, TEMPORARY_THRESHOLD

    # Arrange
    group = high_count_error_group  # count=15, above default threshold of 10
    tracking = sample_tracking_temporary  # disposition=temporary

    # Precondition: verify we're above the threshold
    assert group.count >= TEMPORARY_THRESHOLD

    # Act
    result = triage(group, tracking)

    # Assert
    assert result == TriageResult.ANALYZE_NEW


# =============================================================================
# Test 5: Resolved errors that recur -> ANALYZE_REGRESSION
# =============================================================================


def test_triage_resolved_error_returns_analyze_regression(sample_error_group, sample_tracking_resolved):
    """
    Test that resolved errors that recur return ANALYZE_REGRESSION.

    If an error was previously marked as resolved (fixed) but is now occurring
    again, it indicates a regression. The error needs to be re-analyzed to
    understand if the fix was incomplete or if a new issue emerged.
    """
    from models import TriageResult
    from triage import triage

    # Arrange
    group = sample_error_group
    tracking = sample_tracking_resolved  # disposition=resolved

    # Act
    result = triage(group, tracking)

    # Assert
    assert result == TriageResult.ANALYZE_REGRESSION


# =============================================================================
# Test 6: Actionable errors -> UPDATE_ISSUE
# =============================================================================


def test_triage_actionable_error_returns_update_issue(sample_error_group, sample_tracking_actionable):
    """
    Test that actionable errors return UPDATE_ISSUE.

    Actionable errors already have a linked GitHub issue. When new occurrences
    are detected, we should update the existing issue with fresh data rather
    than creating a duplicate or re-analyzing.
    """
    from models import TriageResult
    from triage import triage

    # Arrange
    group = sample_error_group
    tracking = sample_tracking_actionable  # disposition=actionable

    # Act
    result = triage(group, tracking)

    # Assert
    assert result == TriageResult.UPDATE_ISSUE


# =============================================================================
# Test 7: TEMPORARY_THRESHOLD constant exists and has expected default
# =============================================================================


def test_temporary_threshold_constant_exists():
    """
    Test that TEMPORARY_THRESHOLD constant exists in the triage module.

    The threshold is configurable and should have a sensible default value.
    According to the design doc, the default is 10 occurrences in 24h.
    """
    from triage import TEMPORARY_THRESHOLD

    # Assert - threshold should be a positive integer
    assert isinstance(TEMPORARY_THRESHOLD, int)
    assert TEMPORARY_THRESHOLD > 0

    # Assert - default should be 10 as per design doc
    assert TEMPORARY_THRESHOLD == 10


# =============================================================================
# Test 8: Edge case - temporary error at exact threshold boundary
# =============================================================================


def test_triage_temporary_error_at_exact_threshold_returns_analyze_new(sample_error_group_key, sample_datetime, sample_tracking_temporary):
    """
    Test that temporary errors at exactly the threshold return ANALYZE_NEW.

    When count equals the threshold (boundary condition), the error should
    be escalated for analysis. The threshold is inclusive (>=).
    """
    from models import ErrorGroup, TriageResult
    from triage import triage, TEMPORARY_THRESHOLD

    # Arrange - create group with count exactly at threshold
    group = ErrorGroup(
        key=sample_error_group_key,
        fingerprint="abc123def456",
        count=TEMPORARY_THRESHOLD,  # Exactly at threshold
        first_seen=sample_datetime - timedelta(hours=12),
        last_seen=sample_datetime,
        sample_messages=["RuntimeError: Connection timeout"],
        sample_stack_traces=["Traceback (most recent call last):\n  File ..."],
    )
    tracking = sample_tracking_temporary

    # Precondition: verify we're at exactly the threshold
    assert group.count == TEMPORARY_THRESHOLD

    # Act
    result = triage(group, tracking)

    # Assert
    assert result == TriageResult.ANALYZE_NEW


# =============================================================================
# Test 9: Verify triage function signature
# =============================================================================


def test_triage_function_signature():
    """
    Test that triage function has the expected signature.

    The function should accept:
    - group: ErrorGroup
    - tracking: ErrorTracking | None

    And return: TriageResult
    """
    import inspect
    from triage import triage

    # Get function signature
    sig = inspect.signature(triage)
    params = list(sig.parameters.keys())

    # Assert - function has expected parameters
    assert "group" in params
    assert "tracking" in params
    assert len(params) == 2


# =============================================================================
# Test 10: Verify function returns TriageResult enum values
# =============================================================================


def test_triage_always_returns_triage_result_enum(
    sample_error_group, sample_tracking_accepted, sample_tracking_actionable, sample_tracking_resolved, sample_tracking_temporary
):
    """
    Test that triage function always returns a TriageResult enum value.

    This ensures type safety and prevents returning arbitrary strings.
    """
    from models import TriageResult
    from triage import triage

    # Test with various inputs
    test_cases = [
        (sample_error_group, None),
        (sample_error_group, sample_tracking_accepted),
        (sample_error_group, sample_tracking_actionable),
        (sample_error_group, sample_tracking_resolved),
        (sample_error_group, sample_tracking_temporary),
    ]

    for group, tracking in test_cases:
        result = triage(group, tracking)
        assert isinstance(result, TriageResult), f"Expected TriageResult, got {type(result)}"
