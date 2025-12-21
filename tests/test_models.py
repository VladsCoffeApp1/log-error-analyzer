"""
Tests for Pydantic data models.

Tests the following models written TDD-style before implementation:
- LogEntry: Cloud Logging entry with computed service_name property
- ErrorGroupKey: Hashable key for grouping similar errors
- ErrorGroup: Collection of similar errors with validation constraints
- GeminiIssueAnalysis: Structured output from Gemini AI analysis

These tests verify:
1. Model creation with valid data
2. Field validation and type coercion
3. Default values and optional fields
4. Computed properties
5. Timezone-aware datetime handling
6. Collection constraints (max length, etc.)
7. Equality and hashing behavior
"""

import pytest
from datetime import datetime, timezone, timedelta
from pydantic import ValidationError
import sys
import os

# Add app directory to path for imports
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "app"))


# =============================================================================
# LogEntry Tests
# =============================================================================


class TestLogEntryCreation:
    """Test LogEntry model creation and field validation."""

    def test_logentry_creation_with_all_required_fields(self):
        """Test LogEntry can be created with all required fields."""
        from models import LogEntry

        # Arrange
        timestamp = datetime(2024, 1, 15, 10, 30, 0, tzinfo=timezone.utc)

        # Act
        entry = LogEntry(
            timestamp=timestamp,
            severity="ERROR",
            message="Function execution failed",
            resource_type="cloud_function",
            resource_name="import-delta",
            insert_id="abc123xyz",
        )

        # Assert
        assert entry.timestamp == timestamp
        assert entry.severity == "ERROR"
        assert entry.message == "Function execution failed"
        assert entry.resource_type == "cloud_function"
        assert entry.resource_name == "import-delta"
        assert entry.insert_id == "abc123xyz"

    def test_logentry_creation_with_optional_trace_id(self):
        """Test LogEntry accepts optional trace_id."""
        from models import LogEntry

        # Arrange
        timestamp = datetime(2024, 1, 15, 10, 30, 0, tzinfo=timezone.utc)

        # Act
        entry = LogEntry(
            timestamp=timestamp,
            severity="ERROR",
            message="Error with trace",
            resource_type="cloud_function",
            resource_name="import-delta",
            insert_id="abc123xyz",
            trace_id="projects/my-project/traces/abc123",
        )

        # Assert
        assert entry.trace_id == "projects/my-project/traces/abc123"

    def test_logentry_trace_id_defaults_to_none(self):
        """Test LogEntry trace_id defaults to None when not provided."""
        from models import LogEntry

        # Arrange
        timestamp = datetime(2024, 1, 15, 10, 30, 0, tzinfo=timezone.utc)

        # Act
        entry = LogEntry(
            timestamp=timestamp,
            severity="ERROR",
            message="Error without trace",
            resource_type="cloud_function",
            resource_name="import-delta",
            insert_id="abc123xyz",
        )

        # Assert
        assert entry.trace_id is None

    def test_logentry_labels_defaults_to_empty_dict(self):
        """Test LogEntry labels defaults to empty dict when not provided."""
        from models import LogEntry

        # Arrange
        timestamp = datetime(2024, 1, 15, 10, 30, 0, tzinfo=timezone.utc)

        # Act
        entry = LogEntry(
            timestamp=timestamp,
            severity="ERROR",
            message="Error message",
            resource_type="cloud_function",
            resource_name="import-delta",
            insert_id="abc123xyz",
        )

        # Assert
        assert entry.labels == {}

    def test_logentry_creation_with_labels(self):
        """Test LogEntry accepts labels dictionary."""
        from models import LogEntry

        # Arrange
        timestamp = datetime(2024, 1, 15, 10, 30, 0, tzinfo=timezone.utc)
        labels = {
            "function_name": "import-delta",
            "execution_id": "exec-123",
            "region": "us-central1",
        }

        # Act
        entry = LogEntry(
            timestamp=timestamp,
            severity="ERROR",
            message="Error with labels",
            resource_type="cloud_function",
            resource_name="import-delta",
            insert_id="abc123xyz",
            labels=labels,
        )

        # Assert
        assert entry.labels == labels
        assert entry.labels["function_name"] == "import-delta"


class TestLogEntryServiceNameProperty:
    """Test LogEntry service_name computed property."""

    def test_service_name_returns_function_name_from_labels(self):
        """Test service_name returns labels.function_name when available."""
        from models import LogEntry

        # Arrange
        timestamp = datetime(2024, 1, 15, 10, 30, 0, tzinfo=timezone.utc)
        labels = {"function_name": "my-special-function"}

        # Act
        entry = LogEntry(
            timestamp=timestamp,
            severity="ERROR",
            message="Error message",
            resource_type="cloud_function",
            resource_name="import-delta",
            insert_id="abc123xyz",
            labels=labels,
        )

        # Assert
        assert entry.service_name == "my-special-function"

    def test_service_name_returns_resource_name_when_no_function_name_label(self):
        """Test service_name falls back to resource_name when function_name not in labels."""
        from models import LogEntry

        # Arrange
        timestamp = datetime(2024, 1, 15, 10, 30, 0, tzinfo=timezone.utc)
        labels = {"region": "us-central1"}  # No function_name key

        # Act
        entry = LogEntry(
            timestamp=timestamp,
            severity="ERROR",
            message="Error message",
            resource_type="cloud_function",
            resource_name="import-delta",
            insert_id="abc123xyz",
            labels=labels,
        )

        # Assert
        assert entry.service_name == "import-delta"

    def test_service_name_returns_resource_name_when_labels_empty(self):
        """Test service_name returns resource_name when labels is empty."""
        from models import LogEntry

        # Arrange
        timestamp = datetime(2024, 1, 15, 10, 30, 0, tzinfo=timezone.utc)

        # Act
        entry = LogEntry(
            timestamp=timestamp,
            severity="ERROR",
            message="Error message",
            resource_type="cloud_function",
            resource_name="fallback-service",
            insert_id="abc123xyz",
        )

        # Assert
        assert entry.service_name == "fallback-service"


class TestLogEntryValidation:
    """Test LogEntry field validation."""

    def test_logentry_missing_timestamp_raises_validation_error(self):
        """Test ValidationError when timestamp is missing."""
        from models import LogEntry

        with pytest.raises(ValidationError) as exc_info:
            LogEntry(
                severity="ERROR",
                message="Error message",
                resource_type="cloud_function",
                resource_name="import-delta",
                insert_id="abc123xyz",
            )

        error_str = str(exc_info.value)
        assert "timestamp" in error_str.lower()

    def test_logentry_missing_severity_raises_validation_error(self):
        """Test ValidationError when severity is missing."""
        from models import LogEntry

        timestamp = datetime(2024, 1, 15, 10, 30, 0, tzinfo=timezone.utc)

        with pytest.raises(ValidationError) as exc_info:
            LogEntry(
                timestamp=timestamp,
                message="Error message",
                resource_type="cloud_function",
                resource_name="import-delta",
                insert_id="abc123xyz",
            )

        error_str = str(exc_info.value)
        assert "severity" in error_str.lower()

    def test_logentry_missing_message_raises_validation_error(self):
        """Test ValidationError when message is missing."""
        from models import LogEntry

        timestamp = datetime(2024, 1, 15, 10, 30, 0, tzinfo=timezone.utc)

        with pytest.raises(ValidationError) as exc_info:
            LogEntry(
                timestamp=timestamp,
                severity="ERROR",
                resource_type="cloud_function",
                resource_name="import-delta",
                insert_id="abc123xyz",
            )

        error_str = str(exc_info.value)
        assert "message" in error_str.lower()

    def test_logentry_missing_insert_id_raises_validation_error(self):
        """Test ValidationError when insert_id is missing."""
        from models import LogEntry

        timestamp = datetime(2024, 1, 15, 10, 30, 0, tzinfo=timezone.utc)

        with pytest.raises(ValidationError) as exc_info:
            LogEntry(
                timestamp=timestamp,
                severity="ERROR",
                message="Error message",
                resource_type="cloud_function",
                resource_name="import-delta",
            )

        error_str = str(exc_info.value)
        assert "insert_id" in error_str.lower()


class TestLogEntryDatetimeHandling:
    """Test LogEntry datetime handling ensures timezone awareness."""

    def test_logentry_accepts_timezone_aware_datetime(self):
        """Test LogEntry accepts timezone-aware datetime."""
        from models import LogEntry

        # Arrange - UTC timezone
        timestamp = datetime(2024, 1, 15, 10, 30, 0, tzinfo=timezone.utc)

        # Act
        entry = LogEntry(
            timestamp=timestamp,
            severity="ERROR",
            message="Error message",
            resource_type="cloud_function",
            resource_name="import-delta",
            insert_id="abc123xyz",
        )

        # Assert
        assert entry.timestamp.tzinfo is not None
        assert entry.timestamp == timestamp

    def test_logentry_accepts_different_timezones(self):
        """Test LogEntry accepts datetimes with various timezone offsets."""
        from models import LogEntry

        # Arrange - PST timezone (UTC-8)
        pst = timezone(timedelta(hours=-8))
        timestamp = datetime(2024, 1, 15, 2, 30, 0, tzinfo=pst)

        # Act
        entry = LogEntry(
            timestamp=timestamp,
            severity="ERROR",
            message="Error message",
            resource_type="cloud_function",
            resource_name="import-delta",
            insert_id="abc123xyz",
        )

        # Assert
        assert entry.timestamp.tzinfo is not None

    def test_logentry_parses_iso_format_string_to_datetime(self):
        """Test LogEntry can parse ISO format string to datetime."""
        from models import LogEntry

        # Arrange - ISO format string with timezone
        timestamp_str = "2024-01-15T10:30:00+00:00"

        # Act
        entry = LogEntry(
            timestamp=timestamp_str,
            severity="ERROR",
            message="Error message",
            resource_type="cloud_function",
            resource_name="import-delta",
            insert_id="abc123xyz",
        )

        # Assert
        assert isinstance(entry.timestamp, datetime)
        assert entry.timestamp.year == 2024
        assert entry.timestamp.month == 1
        assert entry.timestamp.day == 15


# =============================================================================
# ErrorGroupKey Tests
# =============================================================================


class TestErrorGroupKeyCreation:
    """Test ErrorGroupKey model creation."""

    def test_errorgroupkey_creation_with_required_fields(self):
        """Test ErrorGroupKey can be created with required fields."""
        from models import ErrorGroupKey

        # Act
        key = ErrorGroupKey(
            service_name="import-delta",
            canonical_error="RuntimeError: Connection timeout",
        )

        # Assert
        assert key.service_name == "import-delta"
        assert key.canonical_error == "RuntimeError: Connection timeout"

    def test_errorgroupkey_missing_service_name_raises_validation_error(self):
        """Test ValidationError when service_name is missing."""
        from models import ErrorGroupKey

        with pytest.raises(ValidationError) as exc_info:
            ErrorGroupKey(canonical_error="RuntimeError: Connection timeout")

        error_str = str(exc_info.value)
        assert "service_name" in error_str.lower()

    def test_errorgroupkey_missing_canonical_error_raises_validation_error(self):
        """Test ValidationError when canonical_error is missing."""
        from models import ErrorGroupKey

        with pytest.raises(ValidationError) as exc_info:
            ErrorGroupKey(service_name="import-delta")

        error_str = str(exc_info.value)
        assert "canonical_error" in error_str.lower()


class TestErrorGroupKeyEquality:
    """Test ErrorGroupKey equality and comparison."""

    def test_errorgroupkey_equality_same_values(self):
        """Test two ErrorGroupKeys with same values are equal."""
        from models import ErrorGroupKey

        # Arrange
        key1 = ErrorGroupKey(
            service_name="import-delta",
            canonical_error="RuntimeError: Connection timeout",
        )
        key2 = ErrorGroupKey(
            service_name="import-delta",
            canonical_error="RuntimeError: Connection timeout",
        )

        # Assert
        assert key1 == key2

    def test_errorgroupkey_inequality_different_service_name(self):
        """Test two ErrorGroupKeys with different service_name are not equal."""
        from models import ErrorGroupKey

        # Arrange
        key1 = ErrorGroupKey(
            service_name="import-delta",
            canonical_error="RuntimeError: Connection timeout",
        )
        key2 = ErrorGroupKey(
            service_name="import-gps",
            canonical_error="RuntimeError: Connection timeout",
        )

        # Assert
        assert key1 != key2

    def test_errorgroupkey_inequality_different_canonical_error(self):
        """Test two ErrorGroupKeys with different canonical_error are not equal."""
        from models import ErrorGroupKey

        # Arrange
        key1 = ErrorGroupKey(
            service_name="import-delta",
            canonical_error="RuntimeError: Connection timeout",
        )
        key2 = ErrorGroupKey(
            service_name="import-delta",
            canonical_error="ValueError: Invalid data format",
        )

        # Assert
        assert key1 != key2


class TestErrorGroupKeyHashing:
    """Test ErrorGroupKey hashing behavior for use in dicts/sets."""

    def test_errorgroupkey_is_hashable(self):
        """Test ErrorGroupKey can be hashed."""
        from models import ErrorGroupKey

        # Arrange
        key = ErrorGroupKey(
            service_name="import-delta",
            canonical_error="RuntimeError: Connection timeout",
        )

        # Act & Assert - should not raise
        hash_value = hash(key)
        assert isinstance(hash_value, int)

    def test_errorgroupkey_same_values_same_hash(self):
        """Test two ErrorGroupKeys with same values have same hash."""
        from models import ErrorGroupKey

        # Arrange
        key1 = ErrorGroupKey(
            service_name="import-delta",
            canonical_error="RuntimeError: Connection timeout",
        )
        key2 = ErrorGroupKey(
            service_name="import-delta",
            canonical_error="RuntimeError: Connection timeout",
        )

        # Assert
        assert hash(key1) == hash(key2)

    def test_errorgroupkey_usable_as_dict_key(self):
        """Test ErrorGroupKey can be used as dictionary key."""
        from models import ErrorGroupKey

        # Arrange
        key = ErrorGroupKey(
            service_name="import-delta",
            canonical_error="RuntimeError: Connection timeout",
        )

        # Act
        error_counts = {key: 5}

        # Assert
        assert error_counts[key] == 5

    def test_errorgroupkey_usable_in_set(self):
        """Test ErrorGroupKey can be used in a set."""
        from models import ErrorGroupKey

        # Arrange
        key1 = ErrorGroupKey(
            service_name="import-delta",
            canonical_error="RuntimeError: Connection timeout",
        )
        key2 = ErrorGroupKey(
            service_name="import-delta",
            canonical_error="RuntimeError: Connection timeout",
        )
        key3 = ErrorGroupKey(
            service_name="import-gps",
            canonical_error="ValueError: Invalid data",
        )

        # Act
        key_set = {key1, key2, key3}

        # Assert - key1 and key2 should deduplicate
        assert len(key_set) == 2


# =============================================================================
# ErrorGroup Tests
# =============================================================================


class TestErrorGroupCreation:
    """Test ErrorGroup model creation."""

    def test_errorgroup_creation_with_all_required_fields(self):
        """Test ErrorGroup can be created with all required fields."""
        from models import ErrorGroup, ErrorGroupKey

        # Arrange
        key = ErrorGroupKey(
            service_name="import-delta",
            canonical_error="RuntimeError: Connection timeout",
        )
        first_seen = datetime(2024, 1, 15, 10, 0, 0, tzinfo=timezone.utc)
        last_seen = datetime(2024, 1, 15, 12, 30, 0, tzinfo=timezone.utc)

        # Act
        group = ErrorGroup(
            key=key,
            fingerprint="abc123def456",
            count=15,
            first_seen=first_seen,
            last_seen=last_seen,
            sample_messages=["Error 1", "Error 2"],
            sample_stack_traces=["Traceback..."],
        )

        # Assert
        assert group.key == key
        assert group.fingerprint == "abc123def456"
        assert group.count == 15
        assert group.first_seen == first_seen
        assert group.last_seen == last_seen
        assert len(group.sample_messages) == 2
        assert len(group.sample_stack_traces) == 1


class TestErrorGroupFingerprint:
    """Test ErrorGroup fingerprint validation."""

    def test_errorgroup_fingerprint_12_char_hex_accepted(self):
        """Test 12 character hex fingerprint is accepted."""
        from models import ErrorGroup, ErrorGroupKey

        # Arrange
        key = ErrorGroupKey(service_name="import-delta", canonical_error="Error")
        timestamp = datetime(2024, 1, 15, 10, 0, 0, tzinfo=timezone.utc)

        # Act
        group = ErrorGroup(
            key=key,
            fingerprint="abc123def456",  # 12 hex chars
            count=1,
            first_seen=timestamp,
            last_seen=timestamp,
            sample_messages=[],
            sample_stack_traces=[],
        )

        # Assert
        assert group.fingerprint == "abc123def456"

    def test_errorgroup_fingerprint_uppercase_hex_accepted(self):
        """Test uppercase hex fingerprint is accepted."""
        from models import ErrorGroup, ErrorGroupKey

        # Arrange
        key = ErrorGroupKey(service_name="import-delta", canonical_error="Error")
        timestamp = datetime(2024, 1, 15, 10, 0, 0, tzinfo=timezone.utc)

        # Act
        group = ErrorGroup(
            key=key,
            fingerprint="ABC123DEF456",  # Uppercase hex
            count=1,
            first_seen=timestamp,
            last_seen=timestamp,
            sample_messages=[],
            sample_stack_traces=[],
        )

        # Assert
        assert len(group.fingerprint) == 12


class TestErrorGroupSampleMessagesConstraint:
    """Test ErrorGroup sample_messages max 5 constraint."""

    def test_errorgroup_sample_messages_max_5_allowed(self):
        """Test sample_messages with exactly 5 items is accepted."""
        from models import ErrorGroup, ErrorGroupKey

        # Arrange
        key = ErrorGroupKey(service_name="import-delta", canonical_error="Error")
        timestamp = datetime(2024, 1, 15, 10, 0, 0, tzinfo=timezone.utc)
        messages = ["msg1", "msg2", "msg3", "msg4", "msg5"]

        # Act
        group = ErrorGroup(
            key=key,
            fingerprint="abc123def456",
            count=5,
            first_seen=timestamp,
            last_seen=timestamp,
            sample_messages=messages,
            sample_stack_traces=[],
        )

        # Assert
        assert len(group.sample_messages) == 5

    def test_errorgroup_sample_messages_exceeds_max_raises_error(self):
        """Test sample_messages with more than 5 items raises ValidationError."""
        from models import ErrorGroup, ErrorGroupKey

        # Arrange
        key = ErrorGroupKey(service_name="import-delta", canonical_error="Error")
        timestamp = datetime(2024, 1, 15, 10, 0, 0, tzinfo=timezone.utc)
        messages = ["msg1", "msg2", "msg3", "msg4", "msg5", "msg6"]  # 6 items

        # Act & Assert
        with pytest.raises(ValidationError) as exc_info:
            ErrorGroup(
                key=key,
                fingerprint="abc123def456",
                count=6,
                first_seen=timestamp,
                last_seen=timestamp,
                sample_messages=messages,
                sample_stack_traces=[],
            )

        error_str = str(exc_info.value).lower()
        assert "sample_messages" in error_str or "5" in str(exc_info.value)

    def test_errorgroup_sample_messages_empty_list_allowed(self):
        """Test empty sample_messages list is allowed."""
        from models import ErrorGroup, ErrorGroupKey

        # Arrange
        key = ErrorGroupKey(service_name="import-delta", canonical_error="Error")
        timestamp = datetime(2024, 1, 15, 10, 0, 0, tzinfo=timezone.utc)

        # Act
        group = ErrorGroup(
            key=key,
            fingerprint="abc123def456",
            count=1,
            first_seen=timestamp,
            last_seen=timestamp,
            sample_messages=[],
            sample_stack_traces=[],
        )

        # Assert
        assert group.sample_messages == []


class TestErrorGroupSampleStackTracesConstraint:
    """Test ErrorGroup sample_stack_traces max 3 constraint."""

    def test_errorgroup_sample_stack_traces_max_3_allowed(self):
        """Test sample_stack_traces with exactly 3 items is accepted."""
        from models import ErrorGroup, ErrorGroupKey

        # Arrange
        key = ErrorGroupKey(service_name="import-delta", canonical_error="Error")
        timestamp = datetime(2024, 1, 15, 10, 0, 0, tzinfo=timezone.utc)
        traces = ["Traceback 1...", "Traceback 2...", "Traceback 3..."]

        # Act
        group = ErrorGroup(
            key=key,
            fingerprint="abc123def456",
            count=3,
            first_seen=timestamp,
            last_seen=timestamp,
            sample_messages=[],
            sample_stack_traces=traces,
        )

        # Assert
        assert len(group.sample_stack_traces) == 3

    def test_errorgroup_sample_stack_traces_exceeds_max_raises_error(self):
        """Test sample_stack_traces with more than 3 items raises ValidationError."""
        from models import ErrorGroup, ErrorGroupKey

        # Arrange
        key = ErrorGroupKey(service_name="import-delta", canonical_error="Error")
        timestamp = datetime(2024, 1, 15, 10, 0, 0, tzinfo=timezone.utc)
        traces = ["Trace 1", "Trace 2", "Trace 3", "Trace 4"]  # 4 items

        # Act & Assert
        with pytest.raises(ValidationError) as exc_info:
            ErrorGroup(
                key=key,
                fingerprint="abc123def456",
                count=4,
                first_seen=timestamp,
                last_seen=timestamp,
                sample_messages=[],
                sample_stack_traces=traces,
            )

        error_str = str(exc_info.value).lower()
        assert "sample_stack_traces" in error_str or "3" in str(exc_info.value)


class TestErrorGroupDatetimeValidation:
    """Test ErrorGroup datetime field validation."""

    def test_errorgroup_first_seen_requires_timezone_aware(self):
        """Test first_seen accepts timezone-aware datetime."""
        from models import ErrorGroup, ErrorGroupKey

        # Arrange
        key = ErrorGroupKey(service_name="import-delta", canonical_error="Error")
        first_seen = datetime(2024, 1, 15, 10, 0, 0, tzinfo=timezone.utc)
        last_seen = datetime(2024, 1, 15, 12, 0, 0, tzinfo=timezone.utc)

        # Act
        group = ErrorGroup(
            key=key,
            fingerprint="abc123def456",
            count=1,
            first_seen=first_seen,
            last_seen=last_seen,
            sample_messages=[],
            sample_stack_traces=[],
        )

        # Assert
        assert group.first_seen.tzinfo is not None
        assert group.last_seen.tzinfo is not None

    def test_errorgroup_count_must_be_positive(self):
        """Test count must be a positive integer."""
        from models import ErrorGroup, ErrorGroupKey

        # Arrange
        key = ErrorGroupKey(service_name="import-delta", canonical_error="Error")
        timestamp = datetime(2024, 1, 15, 10, 0, 0, tzinfo=timezone.utc)

        # Act & Assert
        with pytest.raises(ValidationError):
            ErrorGroup(
                key=key,
                fingerprint="abc123def456",
                count=0,  # Zero is not valid
                first_seen=timestamp,
                last_seen=timestamp,
                sample_messages=[],
                sample_stack_traces=[],
            )

    def test_errorgroup_count_negative_raises_error(self):
        """Test negative count raises ValidationError."""
        from models import ErrorGroup, ErrorGroupKey

        # Arrange
        key = ErrorGroupKey(service_name="import-delta", canonical_error="Error")
        timestamp = datetime(2024, 1, 15, 10, 0, 0, tzinfo=timezone.utc)

        # Act & Assert
        with pytest.raises(ValidationError):
            ErrorGroup(
                key=key,
                fingerprint="abc123def456",
                count=-5,
                first_seen=timestamp,
                last_seen=timestamp,
                sample_messages=[],
                sample_stack_traces=[],
            )


# =============================================================================
# GeminiIssueAnalysis Tests
# =============================================================================


class TestGeminiIssueAnalysisCreation:
    """Test GeminiIssueAnalysis model creation."""

    def test_geminiissueanalysis_creation_with_all_fields(self):
        """Test GeminiIssueAnalysis can be created with all fields."""
        from models import GeminiIssueAnalysis

        # Act
        analysis = GeminiIssueAnalysis(
            title="Connection timeout in import-delta",
            summary="The function is experiencing intermittent connection timeouts when connecting to BigQuery.",
            root_cause="Network latency spikes during peak hours causing connection pool exhaustion.",
            suggested_fix="Implement exponential backoff retry logic and increase connection pool size.",
            test_suggestions="Add integration tests that simulate network latency conditions.",
            severity="high",
            probable_cause_type="infrastructure",
            should_open_issue=True,
            should_append_comment=False,
            should_attempt_pr=False,
        )

        # Assert
        assert analysis.title == "Connection timeout in import-delta"
        assert analysis.severity == "high"
        assert analysis.should_open_issue is True
        assert analysis.should_append_comment is False
        assert analysis.should_attempt_pr is False

    def test_geminiissueanalysis_all_string_fields_required(self):
        """Test all string fields are required."""
        from models import GeminiIssueAnalysis

        # Missing title
        with pytest.raises(ValidationError) as exc_info:
            GeminiIssueAnalysis(
                summary="Summary",
                root_cause="Cause",
                suggested_fix="Fix",
                test_suggestions="Tests",
                severity="high",
                probable_cause_type="code",
                should_open_issue=True,
                should_append_comment=False,
                should_attempt_pr=False,
            )

        assert "title" in str(exc_info.value).lower()


class TestGeminiIssueAnalysisSeverity:
    """Test GeminiIssueAnalysis severity field validation."""

    @pytest.mark.parametrize("severity", ["critical", "high", "medium", "low"])
    def test_geminiissueanalysis_accepts_valid_severity_levels(self, severity):
        """Test valid severity levels are accepted."""
        from models import GeminiIssueAnalysis

        # Act
        analysis = GeminiIssueAnalysis(
            title="Test Issue",
            summary="Summary",
            root_cause="Cause",
            suggested_fix="Fix",
            test_suggestions="Tests",
            severity=severity,
            probable_cause_type="code",
            should_open_issue=True,
            should_append_comment=False,
            should_attempt_pr=False,
        )

        # Assert
        assert analysis.severity == severity

    def test_geminiissueanalysis_invalid_severity_raises_error(self):
        """Test invalid severity value raises ValidationError."""
        from models import GeminiIssueAnalysis

        # Act & Assert
        with pytest.raises(ValidationError) as exc_info:
            GeminiIssueAnalysis(
                title="Test Issue",
                summary="Summary",
                root_cause="Cause",
                suggested_fix="Fix",
                test_suggestions="Tests",
                severity="invalid_severity",  # Invalid
                probable_cause_type="code",
                should_open_issue=True,
                should_append_comment=False,
                should_attempt_pr=False,
            )

        error_str = str(exc_info.value).lower()
        assert "severity" in error_str


class TestGeminiIssueAnalysisBooleanFields:
    """Test GeminiIssueAnalysis boolean field validation."""

    def test_geminiissueanalysis_should_open_issue_accepts_boolean(self):
        """Test should_open_issue field accepts boolean values."""
        from models import GeminiIssueAnalysis

        # Test True
        analysis_true = GeminiIssueAnalysis(
            title="Test",
            summary="Summary",
            root_cause="Cause",
            suggested_fix="Fix",
            test_suggestions="Tests",
            severity="high",
            probable_cause_type="code",
            should_open_issue=True,
            should_append_comment=False,
            should_attempt_pr=False,
        )
        assert analysis_true.should_open_issue is True

        # Test False
        analysis_false = GeminiIssueAnalysis(
            title="Test",
            summary="Summary",
            root_cause="Cause",
            suggested_fix="Fix",
            test_suggestions="Tests",
            severity="low",
            probable_cause_type="code",
            should_open_issue=False,
            should_append_comment=False,
            should_attempt_pr=False,
        )
        assert analysis_false.should_open_issue is False

    def test_geminiissueanalysis_should_attempt_pr_always_false_v1(self):
        """Test should_attempt_pr is False for v1 (can be set to False)."""
        from models import GeminiIssueAnalysis

        # Act
        analysis = GeminiIssueAnalysis(
            title="Test",
            summary="Summary",
            root_cause="Cause",
            suggested_fix="Fix",
            test_suggestions="Tests",
            severity="high",
            probable_cause_type="code",
            should_open_issue=True,
            should_append_comment=True,
            should_attempt_pr=False,  # Always False for v1
        )

        # Assert
        assert analysis.should_attempt_pr is False

    def test_geminiissueanalysis_missing_boolean_raises_error(self):
        """Test missing boolean field raises ValidationError."""
        from models import GeminiIssueAnalysis

        with pytest.raises(ValidationError) as exc_info:
            GeminiIssueAnalysis(
                title="Test",
                summary="Summary",
                root_cause="Cause",
                suggested_fix="Fix",
                test_suggestions="Tests",
                severity="high",
                probable_cause_type="code",
                # Missing: should_open_issue, should_append_comment, should_attempt_pr
            )

        error_str = str(exc_info.value).lower()
        assert "should_open_issue" in error_str or "should_append_comment" in error_str or "should_attempt_pr" in error_str


class TestGeminiIssueAnalysisProbableCauseType:
    """Test GeminiIssueAnalysis probable_cause_type field."""

    def test_geminiissueanalysis_probable_cause_type_required(self):
        """Test probable_cause_type is a required field."""
        from models import GeminiIssueAnalysis

        with pytest.raises(ValidationError) as exc_info:
            GeminiIssueAnalysis(
                title="Test",
                summary="Summary",
                root_cause="Cause",
                suggested_fix="Fix",
                test_suggestions="Tests",
                severity="high",
                # Missing: probable_cause_type
                should_open_issue=True,
                should_append_comment=False,
                should_attempt_pr=False,
            )

        error_str = str(exc_info.value).lower()
        assert "probable_cause_type" in error_str

    def test_geminiissueanalysis_probable_cause_type_accepts_string(self):
        """Test probable_cause_type accepts various string values."""
        from models import GeminiIssueAnalysis

        cause_types = ["code", "infrastructure", "configuration", "dependency", "data", "unknown"]

        for cause_type in cause_types:
            analysis = GeminiIssueAnalysis(
                title="Test",
                summary="Summary",
                root_cause="Cause",
                suggested_fix="Fix",
                test_suggestions="Tests",
                severity="high",
                probable_cause_type=cause_type,
                should_open_issue=True,
                should_append_comment=False,
                should_attempt_pr=False,
            )
            assert analysis.probable_cause_type == cause_type


class TestGeminiIssueAnalysisFieldLengths:
    """Test GeminiIssueAnalysis handles various field lengths."""

    def test_geminiissueanalysis_accepts_long_summary(self):
        """Test summary can contain long text."""
        from models import GeminiIssueAnalysis

        # Arrange
        long_summary = "A" * 5000  # 5000 characters

        # Act
        analysis = GeminiIssueAnalysis(
            title="Test",
            summary=long_summary,
            root_cause="Cause",
            suggested_fix="Fix",
            test_suggestions="Tests",
            severity="high",
            probable_cause_type="code",
            should_open_issue=True,
            should_append_comment=False,
            should_attempt_pr=False,
        )

        # Assert
        assert len(analysis.summary) == 5000

    def test_geminiissueanalysis_accepts_multiline_fields(self):
        """Test fields can contain multiline text."""
        from models import GeminiIssueAnalysis

        # Arrange
        multiline_fix = """
1. First, update the connection pool settings
2. Then, add retry logic with exponential backoff
3. Finally, add monitoring for connection metrics

Example code:
```python
def connect_with_retry():
    for attempt in range(3):
        try:
            return create_connection()
        except ConnectionError:
            time.sleep(2 ** attempt)
```
"""

        # Act
        analysis = GeminiIssueAnalysis(
            title="Test",
            summary="Summary",
            root_cause="Cause",
            suggested_fix=multiline_fix,
            test_suggestions="Tests",
            severity="high",
            probable_cause_type="code",
            should_open_issue=True,
            should_append_comment=False,
            should_attempt_pr=False,
        )

        # Assert
        assert "\n" in analysis.suggested_fix
        assert "```python" in analysis.suggested_fix


# =============================================================================
# Cross-Model Integration Tests
# =============================================================================


class TestModelIntegration:
    """Test models work together correctly."""

    def test_errorgroup_with_logentry_derived_key(self):
        """Test ErrorGroup key can be derived from LogEntry data."""
        from models import LogEntry, ErrorGroupKey, ErrorGroup

        # Arrange - Create a LogEntry
        timestamp = datetime(2024, 1, 15, 10, 30, 0, tzinfo=timezone.utc)
        entry = LogEntry(
            timestamp=timestamp,
            severity="ERROR",
            message="RuntimeError: Connection timeout to BigQuery",
            resource_type="cloud_function",
            resource_name="import-delta",
            insert_id="abc123xyz",
            labels={"function_name": "import-delta"},
        )

        # Create ErrorGroupKey from LogEntry data
        key = ErrorGroupKey(
            service_name=entry.service_name,
            canonical_error="RuntimeError: Connection timeout",
        )

        # Create ErrorGroup with that key
        group = ErrorGroup(
            key=key,
            fingerprint="abc123def456",
            count=1,
            first_seen=entry.timestamp,
            last_seen=entry.timestamp,
            sample_messages=[entry.message],
            sample_stack_traces=[],
        )

        # Assert
        assert group.key.service_name == "import-delta"
        assert entry.message in group.sample_messages

    def test_multiple_logentries_grouped_by_errorgroupkey(self):
        """Test multiple LogEntries can be grouped by ErrorGroupKey."""
        from models import LogEntry, ErrorGroupKey

        # Arrange - Create multiple similar LogEntries
        base_time = datetime(2024, 1, 15, 10, 0, 0, tzinfo=timezone.utc)
        entries = []
        for i in range(5):
            entry = LogEntry(
                timestamp=base_time + timedelta(minutes=i * 10),
                severity="ERROR",
                message=f"RuntimeError: Connection timeout (attempt {i + 1})",
                resource_type="cloud_function",
                resource_name="import-delta",
                insert_id=f"id{i}",
                labels={"function_name": "import-delta"},
            )
            entries.append(entry)

        # Group by key
        key = ErrorGroupKey(
            service_name="import-delta",
            canonical_error="RuntimeError: Connection timeout",
        )

        groups = {}
        for entry in entries:
            entry_key = ErrorGroupKey(
                service_name=entry.service_name,
                canonical_error="RuntimeError: Connection timeout",
            )
            if entry_key not in groups:
                groups[entry_key] = []
            groups[entry_key].append(entry)

        # Assert - all entries grouped under same key
        assert len(groups) == 1
        assert key in groups
        assert len(groups[key]) == 5
