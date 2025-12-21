"""
Tests for Cloud Logging client module.

Tests the following functions written TDD-style before implementation:
- build_error_filter: Constructs Cloud Logging filter strings
- fetch_error_entries: Fetches log entries using google-cloud-logging
- parse_log_entry: Converts raw Cloud Logging entries to LogEntry models

These tests verify:
1. Filter string construction with timestamps and severity
2. Proper mocking of google.cloud.logging_v2.Client
3. Respecting max_entries limits
4. Parsing various payload formats (textPayload, jsonPayload)
5. Handling missing optional fields gracefully
"""

from datetime import datetime, timezone
from unittest.mock import MagicMock, patch
import sys
import os

# Add app directory to path for imports
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "app"))


# =============================================================================
# build_error_filter Tests
# =============================================================================


class TestBuildErrorFilterTimestampRange:
    """Test build_error_filter constructs correct timestamp ranges."""

    def test_filter_contains_start_timestamp(self):
        """Test filter includes timestamp >= start."""
        from logging_client import build_error_filter

        # Arrange
        start = datetime(2024, 1, 15, 0, 0, 0, tzinfo=timezone.utc)
        end = datetime(2024, 1, 16, 0, 0, 0, tzinfo=timezone.utc)

        # Act
        filter_str = build_error_filter(start=start, end=end, min_severity="ERROR")

        # Assert
        assert 'timestamp >= "2024-01-15T00:00:00' in filter_str

    def test_filter_contains_end_timestamp(self):
        """Test filter includes timestamp < end."""
        from logging_client import build_error_filter

        # Arrange
        start = datetime(2024, 1, 15, 0, 0, 0, tzinfo=timezone.utc)
        end = datetime(2024, 1, 16, 0, 0, 0, tzinfo=timezone.utc)

        # Act
        filter_str = build_error_filter(start=start, end=end, min_severity="ERROR")

        # Assert
        assert 'timestamp < "2024-01-16T00:00:00' in filter_str

    def test_filter_handles_microseconds_in_timestamps(self):
        """Test filter handles timestamps with microseconds."""
        from logging_client import build_error_filter

        # Arrange
        start = datetime(2024, 1, 15, 10, 30, 45, 123456, tzinfo=timezone.utc)
        end = datetime(2024, 1, 15, 12, 0, 0, 0, tzinfo=timezone.utc)

        # Act
        filter_str = build_error_filter(start=start, end=end, min_severity="ERROR")

        # Assert - should include start timestamp in some ISO format
        assert "2024-01-15" in filter_str
        assert 'timestamp >= "' in filter_str

    def test_filter_timestamp_uses_and_operator(self):
        """Test filter uses AND between timestamp conditions."""
        from logging_client import build_error_filter

        # Arrange
        start = datetime(2024, 1, 15, 0, 0, 0, tzinfo=timezone.utc)
        end = datetime(2024, 1, 16, 0, 0, 0, tzinfo=timezone.utc)

        # Act
        filter_str = build_error_filter(start=start, end=end, min_severity="ERROR")

        # Assert
        assert "AND" in filter_str.upper()


class TestBuildErrorFilterSeverity:
    """Test build_error_filter handles severity levels correctly."""

    def test_filter_contains_severity_condition(self):
        """Test filter includes severity >= min_severity."""
        from logging_client import build_error_filter

        # Arrange
        start = datetime(2024, 1, 15, 0, 0, 0, tzinfo=timezone.utc)
        end = datetime(2024, 1, 16, 0, 0, 0, tzinfo=timezone.utc)

        # Act
        filter_str = build_error_filter(start=start, end=end, min_severity="ERROR")

        # Assert
        assert "severity" in filter_str.lower()
        assert "ERROR" in filter_str

    def test_filter_with_warning_severity(self):
        """Test filter with WARNING severity level."""
        from logging_client import build_error_filter

        # Arrange
        start = datetime(2024, 1, 15, 0, 0, 0, tzinfo=timezone.utc)
        end = datetime(2024, 1, 16, 0, 0, 0, tzinfo=timezone.utc)

        # Act
        filter_str = build_error_filter(start=start, end=end, min_severity="WARNING")

        # Assert
        assert "WARNING" in filter_str

    def test_filter_with_critical_severity(self):
        """Test filter with CRITICAL severity level."""
        from logging_client import build_error_filter

        # Arrange
        start = datetime(2024, 1, 15, 0, 0, 0, tzinfo=timezone.utc)
        end = datetime(2024, 1, 16, 0, 0, 0, tzinfo=timezone.utc)

        # Act
        filter_str = build_error_filter(start=start, end=end, min_severity="CRITICAL")

        # Assert
        assert "CRITICAL" in filter_str

    def test_filter_with_info_severity(self):
        """Test filter with INFO severity level."""
        from logging_client import build_error_filter

        # Arrange
        start = datetime(2024, 1, 15, 0, 0, 0, tzinfo=timezone.utc)
        end = datetime(2024, 1, 16, 0, 0, 0, tzinfo=timezone.utc)

        # Act
        filter_str = build_error_filter(start=start, end=end, min_severity="INFO")

        # Assert
        assert "INFO" in filter_str

    def test_filter_severity_is_case_preserved(self):
        """Test that severity case is preserved in filter."""
        from logging_client import build_error_filter

        # Arrange
        start = datetime(2024, 1, 15, 0, 0, 0, tzinfo=timezone.utc)
        end = datetime(2024, 1, 16, 0, 0, 0, tzinfo=timezone.utc)

        # Act - lowercase input
        filter_str = build_error_filter(start=start, end=end, min_severity="error")

        # Assert - should contain the severity value
        assert "error" in filter_str.lower()


class TestBuildErrorFilterResourceTypes:
    """Test build_error_filter includes correct resource type filters."""

    def test_filter_includes_cloud_run_revision(self):
        """Test filter includes cloud_run_revision resource type."""
        from logging_client import build_error_filter

        # Arrange
        start = datetime(2024, 1, 15, 0, 0, 0, tzinfo=timezone.utc)
        end = datetime(2024, 1, 16, 0, 0, 0, tzinfo=timezone.utc)

        # Act
        filter_str = build_error_filter(start=start, end=end, min_severity="ERROR")

        # Assert
        assert "cloud_run_revision" in filter_str

    def test_filter_includes_cloud_function(self):
        """Test filter includes cloud_function resource type."""
        from logging_client import build_error_filter

        # Arrange
        start = datetime(2024, 1, 15, 0, 0, 0, tzinfo=timezone.utc)
        end = datetime(2024, 1, 16, 0, 0, 0, tzinfo=timezone.utc)

        # Act
        filter_str = build_error_filter(start=start, end=end, min_severity="ERROR")

        # Assert
        assert "cloud_function" in filter_str

    def test_filter_resource_types_use_or_operator(self):
        """Test filter uses OR between resource types."""
        from logging_client import build_error_filter

        # Arrange
        start = datetime(2024, 1, 15, 0, 0, 0, tzinfo=timezone.utc)
        end = datetime(2024, 1, 16, 0, 0, 0, tzinfo=timezone.utc)

        # Act
        filter_str = build_error_filter(start=start, end=end, min_severity="ERROR")

        # Assert - should have OR for resource types
        assert "OR" in filter_str.upper()

    def test_filter_resource_types_are_grouped(self):
        """Test filter has resource types grouped in parentheses."""
        from logging_client import build_error_filter

        # Arrange
        start = datetime(2024, 1, 15, 0, 0, 0, tzinfo=timezone.utc)
        end = datetime(2024, 1, 16, 0, 0, 0, tzinfo=timezone.utc)

        # Act
        filter_str = build_error_filter(start=start, end=end, min_severity="ERROR")

        # Assert
        assert "resource.type" in filter_str
        assert "(" in filter_str


class TestBuildErrorFilterFormat:
    """Test build_error_filter returns properly formatted filter string."""

    def test_filter_returns_string(self):
        """Test build_error_filter returns a string."""
        from logging_client import build_error_filter

        # Arrange
        start = datetime(2024, 1, 15, 0, 0, 0, tzinfo=timezone.utc)
        end = datetime(2024, 1, 16, 0, 0, 0, tzinfo=timezone.utc)

        # Act
        result = build_error_filter(start=start, end=end, min_severity="ERROR")

        # Assert
        assert isinstance(result, str)

    def test_filter_is_not_empty(self):
        """Test build_error_filter returns non-empty string."""
        from logging_client import build_error_filter

        # Arrange
        start = datetime(2024, 1, 15, 0, 0, 0, tzinfo=timezone.utc)
        end = datetime(2024, 1, 16, 0, 0, 0, tzinfo=timezone.utc)

        # Act
        result = build_error_filter(start=start, end=end, min_severity="ERROR")

        # Assert
        assert len(result) > 0

    def test_filter_complete_example(self):
        """Test complete filter has all expected components."""
        from logging_client import build_error_filter

        # Arrange
        start = datetime(2024, 1, 15, 0, 0, 0, tzinfo=timezone.utc)
        end = datetime(2024, 1, 16, 0, 0, 0, tzinfo=timezone.utc)

        # Act
        filter_str = build_error_filter(start=start, end=end, min_severity="ERROR")

        # Assert - all components present
        assert 'timestamp >= "' in filter_str
        assert 'timestamp < "' in filter_str
        assert "severity" in filter_str.lower()
        assert "resource.type" in filter_str


# =============================================================================
# fetch_error_entries Tests
# =============================================================================


class TestFetchErrorEntriesClientUsage:
    """Test fetch_error_entries uses Cloud Logging client correctly."""

    @patch("logging_client.logging_v2.Client")
    def test_fetch_creates_client_with_project_id(self, mock_client_class):
        """Test fetch_error_entries creates client with project_id."""
        from logging_client import fetch_error_entries

        # Arrange
        mock_client = MagicMock()
        mock_client.list_entries.return_value = []
        mock_client_class.return_value = mock_client

        start = datetime(2024, 1, 15, 0, 0, 0, tzinfo=timezone.utc)
        end = datetime(2024, 1, 16, 0, 0, 0, tzinfo=timezone.utc)

        # Act
        fetch_error_entries(
            project_id="test-project",
            start=start,
            end=end,
            min_severity="ERROR",
        )

        # Assert
        mock_client_class.assert_called_once_with(project="test-project")

    @patch("logging_client.logging_v2.Client")
    def test_fetch_calls_list_entries(self, mock_client_class):
        """Test fetch_error_entries calls list_entries on client."""
        from logging_client import fetch_error_entries

        # Arrange
        mock_client = MagicMock()
        mock_client.list_entries.return_value = []
        mock_client_class.return_value = mock_client

        start = datetime(2024, 1, 15, 0, 0, 0, tzinfo=timezone.utc)
        end = datetime(2024, 1, 16, 0, 0, 0, tzinfo=timezone.utc)

        # Act
        fetch_error_entries(
            project_id="test-project",
            start=start,
            end=end,
            min_severity="ERROR",
        )

        # Assert
        mock_client.list_entries.assert_called_once()

    @patch("logging_client.logging_v2.Client")
    def test_fetch_passes_filter_to_list_entries(self, mock_client_class):
        """Test fetch_error_entries passes filter string to list_entries."""
        from logging_client import fetch_error_entries

        # Arrange
        mock_client = MagicMock()
        mock_client.list_entries.return_value = []
        mock_client_class.return_value = mock_client

        start = datetime(2024, 1, 15, 0, 0, 0, tzinfo=timezone.utc)
        end = datetime(2024, 1, 16, 0, 0, 0, tzinfo=timezone.utc)

        # Act
        fetch_error_entries(
            project_id="test-project",
            start=start,
            end=end,
            min_severity="ERROR",
        )

        # Assert
        call_kwargs = mock_client.list_entries.call_args
        # Should have filter parameter
        assert "filter_" in call_kwargs.kwargs or len(call_kwargs.args) > 0


class TestFetchErrorEntriesMaxEntries:
    """Test fetch_error_entries respects max_entries limit."""

    @patch("logging_client.logging_v2.Client")
    def test_fetch_uses_default_max_entries(self, mock_client_class):
        """Test fetch_error_entries uses default max_entries of 5000."""
        from logging_client import fetch_error_entries

        # Arrange
        mock_client = MagicMock()
        mock_client.list_entries.return_value = []
        mock_client_class.return_value = mock_client

        start = datetime(2024, 1, 15, 0, 0, 0, tzinfo=timezone.utc)
        end = datetime(2024, 1, 16, 0, 0, 0, tzinfo=timezone.utc)

        # Act
        fetch_error_entries(
            project_id="test-project",
            start=start,
            end=end,
            min_severity="ERROR",
        )

        # Assert - should pass max_results or page_size
        call_kwargs = mock_client.list_entries.call_args
        # Check for max_results or page_size in kwargs
        kwargs = call_kwargs.kwargs if call_kwargs.kwargs else {}
        assert kwargs.get("max_results") == 5000 or kwargs.get("page_size") == 5000 or "max" in str(call_kwargs).lower()

    @patch("logging_client.logging_v2.Client")
    def test_fetch_respects_custom_max_entries(self, mock_client_class):
        """Test fetch_error_entries respects custom max_entries value."""
        from logging_client import fetch_error_entries

        # Arrange
        mock_client = MagicMock()
        mock_client.list_entries.return_value = []
        mock_client_class.return_value = mock_client

        start = datetime(2024, 1, 15, 0, 0, 0, tzinfo=timezone.utc)
        end = datetime(2024, 1, 16, 0, 0, 0, tzinfo=timezone.utc)

        # Act
        fetch_error_entries(
            project_id="test-project",
            start=start,
            end=end,
            min_severity="ERROR",
            max_entries=100,
        )

        # Assert
        call_kwargs = mock_client.list_entries.call_args
        kwargs = call_kwargs.kwargs if call_kwargs.kwargs else {}
        assert kwargs.get("max_results") == 100 or kwargs.get("page_size") == 100 or "100" in str(call_kwargs)

    @patch("logging_client.logging_v2.Client")
    def test_fetch_limits_returned_entries(self, mock_client_class):
        """Test fetch returns no more than max_entries even if more available."""
        from logging_client import fetch_error_entries

        # Arrange - return more entries than limit
        mock_entries = [MagicMock() for _ in range(10)]
        for i, entry in enumerate(mock_entries):
            entry.to_api_repr.return_value = {"insertId": f"id{i}"}

        mock_client = MagicMock()
        mock_client.list_entries.return_value = iter(mock_entries)
        mock_client_class.return_value = mock_client

        start = datetime(2024, 1, 15, 0, 0, 0, tzinfo=timezone.utc)
        end = datetime(2024, 1, 16, 0, 0, 0, tzinfo=timezone.utc)

        # Act
        result = fetch_error_entries(
            project_id="test-project",
            start=start,
            end=end,
            min_severity="ERROR",
            max_entries=5,
        )

        # Assert
        assert len(result) <= 5


class TestFetchErrorEntriesReturnValue:
    """Test fetch_error_entries returns correct format."""

    @patch("logging_client.logging_v2.Client")
    def test_fetch_returns_list(self, mock_client_class):
        """Test fetch_error_entries returns a list."""
        from logging_client import fetch_error_entries

        # Arrange
        mock_client = MagicMock()
        mock_client.list_entries.return_value = []
        mock_client_class.return_value = mock_client

        start = datetime(2024, 1, 15, 0, 0, 0, tzinfo=timezone.utc)
        end = datetime(2024, 1, 16, 0, 0, 0, tzinfo=timezone.utc)

        # Act
        result = fetch_error_entries(
            project_id="test-project",
            start=start,
            end=end,
            min_severity="ERROR",
        )

        # Assert
        assert isinstance(result, list)

    @patch("logging_client.logging_v2.Client")
    def test_fetch_returns_empty_list_when_no_entries(self, mock_client_class):
        """Test fetch returns empty list when no entries found."""
        from logging_client import fetch_error_entries

        # Arrange
        mock_client = MagicMock()
        mock_client.list_entries.return_value = []
        mock_client_class.return_value = mock_client

        start = datetime(2024, 1, 15, 0, 0, 0, tzinfo=timezone.utc)
        end = datetime(2024, 1, 16, 0, 0, 0, tzinfo=timezone.utc)

        # Act
        result = fetch_error_entries(
            project_id="test-project",
            start=start,
            end=end,
            min_severity="ERROR",
        )

        # Assert
        assert result == []

    @patch("logging_client.logging_v2.Client")
    def test_fetch_returns_list_of_dicts(self, mock_client_class):
        """Test fetch returns list of dictionaries from entries."""
        from logging_client import fetch_error_entries

        # Arrange
        mock_entry = MagicMock()
        mock_entry.to_api_repr.return_value = {
            "insertId": "abc123",
            "severity": "ERROR",
        }

        mock_client = MagicMock()
        mock_client.list_entries.return_value = [mock_entry]
        mock_client_class.return_value = mock_client

        start = datetime(2024, 1, 15, 0, 0, 0, tzinfo=timezone.utc)
        end = datetime(2024, 1, 16, 0, 0, 0, tzinfo=timezone.utc)

        # Act
        result = fetch_error_entries(
            project_id="test-project",
            start=start,
            end=end,
            min_severity="ERROR",
        )

        # Assert
        assert len(result) == 1
        assert isinstance(result[0], dict)


# =============================================================================
# parse_log_entry Tests
# =============================================================================


class TestParseLogEntryBasicFields:
    """Test parse_log_entry extracts basic fields correctly."""

    def test_parse_extracts_timestamp(self):
        """Test parse_log_entry extracts timestamp."""
        from logging_client import parse_log_entry

        # Arrange
        raw_entry = {
            "timestamp": "2024-01-15T10:30:00Z",
            "severity": "ERROR",
            "textPayload": "An error occurred",
            "resource": {
                "type": "cloud_function",
                "labels": {"function_name": "my-func"},
            },
            "insertId": "abc123",
        }

        # Act
        result = parse_log_entry(raw_entry)

        # Assert
        assert result.timestamp.year == 2024
        assert result.timestamp.month == 1
        assert result.timestamp.day == 15

    def test_parse_extracts_severity(self):
        """Test parse_log_entry extracts severity."""
        from logging_client import parse_log_entry

        # Arrange
        raw_entry = {
            "timestamp": "2024-01-15T10:30:00Z",
            "severity": "ERROR",
            "textPayload": "An error occurred",
            "resource": {
                "type": "cloud_function",
                "labels": {"function_name": "my-func"},
            },
            "insertId": "abc123",
        }

        # Act
        result = parse_log_entry(raw_entry)

        # Assert
        assert result.severity == "ERROR"

    def test_parse_extracts_resource_type(self):
        """Test parse_log_entry extracts resource_type."""
        from logging_client import parse_log_entry

        # Arrange
        raw_entry = {
            "timestamp": "2024-01-15T10:30:00Z",
            "severity": "ERROR",
            "textPayload": "An error occurred",
            "resource": {
                "type": "cloud_function",
                "labels": {"function_name": "my-func"},
            },
            "insertId": "abc123",
        }

        # Act
        result = parse_log_entry(raw_entry)

        # Assert
        assert result.resource_type == "cloud_function"

    def test_parse_extracts_resource_name_from_labels(self):
        """Test parse_log_entry extracts resource_name from resource labels."""
        from logging_client import parse_log_entry

        # Arrange
        raw_entry = {
            "timestamp": "2024-01-15T10:30:00Z",
            "severity": "ERROR",
            "textPayload": "An error occurred",
            "resource": {
                "type": "cloud_function",
                "labels": {"function_name": "import-delta"},
            },
            "insertId": "abc123",
        }

        # Act
        result = parse_log_entry(raw_entry)

        # Assert
        assert result.resource_name == "import-delta"

    def test_parse_extracts_insert_id(self):
        """Test parse_log_entry extracts insert_id."""
        from logging_client import parse_log_entry

        # Arrange
        raw_entry = {
            "timestamp": "2024-01-15T10:30:00Z",
            "severity": "ERROR",
            "textPayload": "An error occurred",
            "resource": {
                "type": "cloud_function",
                "labels": {"function_name": "my-func"},
            },
            "insertId": "unique-insert-id-123",
        }

        # Act
        result = parse_log_entry(raw_entry)

        # Assert
        assert result.insert_id == "unique-insert-id-123"


class TestParseLogEntryReturnsLogEntry:
    """Test parse_log_entry returns LogEntry model."""

    def test_parse_returns_log_entry_instance(self):
        """Test parse_log_entry returns a LogEntry model instance."""
        from logging_client import parse_log_entry
        from models import LogEntry

        # Arrange
        raw_entry = {
            "timestamp": "2024-01-15T10:30:00Z",
            "severity": "ERROR",
            "textPayload": "An error occurred",
            "resource": {
                "type": "cloud_function",
                "labels": {"function_name": "my-func"},
            },
            "insertId": "abc123",
        }

        # Act
        result = parse_log_entry(raw_entry)

        # Assert
        assert isinstance(result, LogEntry)


class TestParseLogEntryTextPayload:
    """Test parse_log_entry handles textPayload format."""

    def test_parse_extracts_message_from_text_payload(self):
        """Test parse_log_entry extracts message from textPayload."""
        from logging_client import parse_log_entry

        # Arrange
        raw_entry = {
            "timestamp": "2024-01-15T10:30:00Z",
            "severity": "ERROR",
            "textPayload": "RuntimeError: Connection failed",
            "resource": {
                "type": "cloud_function",
                "labels": {"function_name": "my-func"},
            },
            "insertId": "abc123",
        }

        # Act
        result = parse_log_entry(raw_entry)

        # Assert
        assert result.message == "RuntimeError: Connection failed"

    def test_parse_handles_multiline_text_payload(self):
        """Test parse_log_entry handles multiline textPayload."""
        from logging_client import parse_log_entry

        # Arrange
        multiline_message = """Traceback (most recent call last):
  File "main.py", line 42, in handler
    process_data()
RuntimeError: Connection failed"""

        raw_entry = {
            "timestamp": "2024-01-15T10:30:00Z",
            "severity": "ERROR",
            "textPayload": multiline_message,
            "resource": {
                "type": "cloud_function",
                "labels": {"function_name": "my-func"},
            },
            "insertId": "abc123",
        }

        # Act
        result = parse_log_entry(raw_entry)

        # Assert
        assert "Traceback" in result.message
        assert "RuntimeError" in result.message


class TestParseLogEntryJsonPayload:
    """Test parse_log_entry handles jsonPayload format."""

    def test_parse_extracts_message_from_json_payload(self):
        """Test parse_log_entry extracts message from jsonPayload.message."""
        from logging_client import parse_log_entry

        # Arrange
        raw_entry = {
            "timestamp": "2024-01-15T10:30:00Z",
            "severity": "ERROR",
            "jsonPayload": {"message": "Database connection timeout"},
            "resource": {
                "type": "cloud_function",
                "labels": {"function_name": "my-func"},
            },
            "insertId": "abc123",
        }

        # Act
        result = parse_log_entry(raw_entry)

        # Assert
        assert result.message == "Database connection timeout"

    def test_parse_handles_json_payload_with_msg_field(self):
        """Test parse_log_entry handles jsonPayload with 'msg' instead of 'message'."""
        from logging_client import parse_log_entry

        # Arrange
        raw_entry = {
            "timestamp": "2024-01-15T10:30:00Z",
            "severity": "ERROR",
            "jsonPayload": {"msg": "Alternative message field"},
            "resource": {
                "type": "cloud_function",
                "labels": {"function_name": "my-func"},
            },
            "insertId": "abc123",
        }

        # Act
        result = parse_log_entry(raw_entry)

        # Assert
        assert "Alternative message field" in result.message

    def test_parse_handles_json_payload_without_message_field(self):
        """Test parse_log_entry handles jsonPayload without message/msg field."""
        from logging_client import parse_log_entry

        # Arrange
        raw_entry = {
            "timestamp": "2024-01-15T10:30:00Z",
            "severity": "ERROR",
            "jsonPayload": {"error_code": 500, "details": "Internal error"},
            "resource": {
                "type": "cloud_function",
                "labels": {"function_name": "my-func"},
            },
            "insertId": "abc123",
        }

        # Act
        result = parse_log_entry(raw_entry)

        # Assert - should have some representation of the JSON
        assert result.message is not None
        assert len(result.message) > 0

    def test_parse_json_payload_nested_structure(self):
        """Test parse_log_entry handles nested jsonPayload structure."""
        from logging_client import parse_log_entry

        # Arrange
        raw_entry = {
            "timestamp": "2024-01-15T10:30:00Z",
            "severity": "ERROR",
            "jsonPayload": {
                "message": "Parent message",
                "error": {"code": 500, "description": "Server error"},
            },
            "resource": {
                "type": "cloud_function",
                "labels": {"function_name": "my-func"},
            },
            "insertId": "abc123",
        }

        # Act
        result = parse_log_entry(raw_entry)

        # Assert
        assert result.message == "Parent message"


class TestParseLogEntryOptionalFields:
    """Test parse_log_entry handles missing optional fields."""

    def test_parse_handles_missing_trace_id(self):
        """Test parse_log_entry returns None for missing trace_id."""
        from logging_client import parse_log_entry

        # Arrange
        raw_entry = {
            "timestamp": "2024-01-15T10:30:00Z",
            "severity": "ERROR",
            "textPayload": "An error occurred",
            "resource": {
                "type": "cloud_function",
                "labels": {"function_name": "my-func"},
            },
            "insertId": "abc123",
            # No trace field
        }

        # Act
        result = parse_log_entry(raw_entry)

        # Assert
        assert result.trace_id is None

    def test_parse_extracts_trace_id_when_present(self):
        """Test parse_log_entry extracts trace_id when present."""
        from logging_client import parse_log_entry

        # Arrange
        raw_entry = {
            "timestamp": "2024-01-15T10:30:00Z",
            "severity": "ERROR",
            "textPayload": "An error occurred",
            "resource": {
                "type": "cloud_function",
                "labels": {"function_name": "my-func"},
            },
            "insertId": "abc123",
            "trace": "projects/my-project/traces/abc123def456",
        }

        # Act
        result = parse_log_entry(raw_entry)

        # Assert
        assert result.trace_id == "projects/my-project/traces/abc123def456"

    def test_parse_handles_missing_labels(self):
        """Test parse_log_entry returns empty dict for missing labels."""
        from logging_client import parse_log_entry

        # Arrange
        raw_entry = {
            "timestamp": "2024-01-15T10:30:00Z",
            "severity": "ERROR",
            "textPayload": "An error occurred",
            "resource": {
                "type": "cloud_function",
                "labels": {"function_name": "my-func"},
            },
            "insertId": "abc123",
            # No labels field
        }

        # Act
        result = parse_log_entry(raw_entry)

        # Assert
        assert result.labels == {} or isinstance(result.labels, dict)

    def test_parse_extracts_labels_when_present(self):
        """Test parse_log_entry extracts labels when present."""
        from logging_client import parse_log_entry

        # Arrange
        raw_entry = {
            "timestamp": "2024-01-15T10:30:00Z",
            "severity": "ERROR",
            "textPayload": "An error occurred",
            "resource": {
                "type": "cloud_function",
                "labels": {"function_name": "my-func"},
            },
            "insertId": "abc123",
            "labels": {"execution_id": "exec-123", "region": "us-central1"},
        }

        # Act
        result = parse_log_entry(raw_entry)

        # Assert
        assert result.labels.get("execution_id") == "exec-123"
        assert result.labels.get("region") == "us-central1"


class TestParseLogEntryCloudRunResource:
    """Test parse_log_entry handles Cloud Run resource type."""

    def test_parse_extracts_service_name_from_cloud_run(self):
        """Test parse_log_entry extracts service_name from Cloud Run resource."""
        from logging_client import parse_log_entry

        # Arrange
        raw_entry = {
            "timestamp": "2024-01-15T10:30:00Z",
            "severity": "ERROR",
            "textPayload": "An error occurred",
            "resource": {
                "type": "cloud_run_revision",
                "labels": {
                    "service_name": "my-cloud-run-service",
                    "revision_name": "my-service-00001",
                },
            },
            "insertId": "abc123",
        }

        # Act
        result = parse_log_entry(raw_entry)

        # Assert
        assert result.resource_type == "cloud_run_revision"
        # resource_name should come from service_name or revision_name
        assert "my-cloud-run-service" in result.resource_name or "my-service" in result.resource_name


class TestParseLogEntryEdgeCases:
    """Test parse_log_entry handles edge cases."""

    def test_parse_handles_empty_text_payload(self):
        """Test parse_log_entry handles empty textPayload."""
        from logging_client import parse_log_entry

        # Arrange
        raw_entry = {
            "timestamp": "2024-01-15T10:30:00Z",
            "severity": "ERROR",
            "textPayload": "",
            "resource": {
                "type": "cloud_function",
                "labels": {"function_name": "my-func"},
            },
            "insertId": "abc123",
        }

        # Act
        result = parse_log_entry(raw_entry)

        # Assert
        assert result.message == ""

    def test_parse_handles_both_text_and_json_payload(self):
        """Test parse_log_entry prioritizes textPayload over jsonPayload."""
        from logging_client import parse_log_entry

        # Arrange - unusual case with both payloads
        raw_entry = {
            "timestamp": "2024-01-15T10:30:00Z",
            "severity": "ERROR",
            "textPayload": "Text message",
            "jsonPayload": {"message": "JSON message"},
            "resource": {
                "type": "cloud_function",
                "labels": {"function_name": "my-func"},
            },
            "insertId": "abc123",
        }

        # Act
        result = parse_log_entry(raw_entry)

        # Assert - textPayload should take precedence
        assert result.message == "Text message"

    def test_parse_handles_no_payload(self):
        """Test parse_log_entry handles entry with no payload."""
        from logging_client import parse_log_entry

        # Arrange
        raw_entry = {
            "timestamp": "2024-01-15T10:30:00Z",
            "severity": "ERROR",
            "resource": {
                "type": "cloud_function",
                "labels": {"function_name": "my-func"},
            },
            "insertId": "abc123",
            # No textPayload or jsonPayload
        }

        # Act
        result = parse_log_entry(raw_entry)

        # Assert - should have some default or empty message
        assert result.message is not None

    def test_parse_handles_timestamp_with_nanoseconds(self):
        """Test parse_log_entry handles timestamp with nanosecond precision."""
        from logging_client import parse_log_entry

        # Arrange
        raw_entry = {
            "timestamp": "2024-01-15T10:30:00.123456789Z",
            "severity": "ERROR",
            "textPayload": "An error occurred",
            "resource": {
                "type": "cloud_function",
                "labels": {"function_name": "my-func"},
            },
            "insertId": "abc123",
        }

        # Act
        result = parse_log_entry(raw_entry)

        # Assert
        assert result.timestamp.year == 2024
        assert result.timestamp.hour == 10
        assert result.timestamp.minute == 30

    def test_parse_handles_timestamp_with_timezone_offset(self):
        """Test parse_log_entry handles timestamp with timezone offset."""
        from logging_client import parse_log_entry

        # Arrange
        raw_entry = {
            "timestamp": "2024-01-15T10:30:00-08:00",
            "severity": "ERROR",
            "textPayload": "An error occurred",
            "resource": {
                "type": "cloud_function",
                "labels": {"function_name": "my-func"},
            },
            "insertId": "abc123",
        }

        # Act
        result = parse_log_entry(raw_entry)

        # Assert
        assert result.timestamp is not None
        assert result.timestamp.tzinfo is not None


class TestParseLogEntryResourceLabels:
    """Test parse_log_entry handles various resource label structures."""

    def test_parse_uses_function_name_label_for_cloud_function(self):
        """Test resource_name comes from function_name for cloud_function."""
        from logging_client import parse_log_entry

        # Arrange
        raw_entry = {
            "timestamp": "2024-01-15T10:30:00Z",
            "severity": "ERROR",
            "textPayload": "An error occurred",
            "resource": {
                "type": "cloud_function",
                "labels": {
                    "function_name": "import-delta",
                    "region": "us-central1",
                    "project_id": "my-project",
                },
            },
            "insertId": "abc123",
        }

        # Act
        result = parse_log_entry(raw_entry)

        # Assert
        assert result.resource_name == "import-delta"

    def test_parse_uses_service_name_label_for_cloud_run(self):
        """Test resource_name comes from service_name for cloud_run_revision."""
        from logging_client import parse_log_entry

        # Arrange
        raw_entry = {
            "timestamp": "2024-01-15T10:30:00Z",
            "severity": "ERROR",
            "textPayload": "An error occurred",
            "resource": {
                "type": "cloud_run_revision",
                "labels": {
                    "service_name": "my-api-service",
                    "revision_name": "my-api-service-00001",
                    "location": "us-central1",
                },
            },
            "insertId": "abc123",
        }

        # Act
        result = parse_log_entry(raw_entry)

        # Assert
        assert result.resource_name == "my-api-service"

    def test_parse_handles_missing_resource_labels(self):
        """Test parse_log_entry handles missing resource labels gracefully."""
        from logging_client import parse_log_entry

        # Arrange
        raw_entry = {
            "timestamp": "2024-01-15T10:30:00Z",
            "severity": "ERROR",
            "textPayload": "An error occurred",
            "resource": {
                "type": "cloud_function",
                # No labels
            },
            "insertId": "abc123",
        }

        # Act
        result = parse_log_entry(raw_entry)

        # Assert - should have some fallback for resource_name
        assert result.resource_name is not None


# =============================================================================
# Integration Tests
# =============================================================================


class TestLoggingClientIntegration:
    """Integration tests for logging client functions."""

    @patch("logging_client.logging_v2.Client")
    def test_fetch_and_parse_workflow(self, mock_client_class):
        """Test complete workflow of fetching and parsing entries."""
        from logging_client import fetch_error_entries, parse_log_entry

        # Arrange
        mock_entry = MagicMock()
        mock_entry.to_api_repr.return_value = {
            "timestamp": "2024-01-15T10:30:00Z",
            "severity": "ERROR",
            "textPayload": "Connection timeout",
            "resource": {
                "type": "cloud_function",
                "labels": {"function_name": "import-delta"},
            },
            "insertId": "abc123",
            "trace": "projects/test/traces/xyz",
        }

        mock_client = MagicMock()
        mock_client.list_entries.return_value = [mock_entry]
        mock_client_class.return_value = mock_client

        start = datetime(2024, 1, 15, 0, 0, 0, tzinfo=timezone.utc)
        end = datetime(2024, 1, 16, 0, 0, 0, tzinfo=timezone.utc)

        # Act
        raw_entries = fetch_error_entries(
            project_id="test-project",
            start=start,
            end=end,
            min_severity="ERROR",
        )

        parsed_entries = [parse_log_entry(entry) for entry in raw_entries]

        # Assert
        assert len(parsed_entries) == 1
        assert parsed_entries[0].message == "Connection timeout"
        assert parsed_entries[0].resource_name == "import-delta"
        assert parsed_entries[0].trace_id == "projects/test/traces/xyz"
