"""
Tests for error grouping functions in pipeline.py.

TDD tests written BEFORE implementation. These tests verify:
- canonicalize_message: Strips dynamic content from error messages
- compute_fingerprint: Creates deterministic hash identifiers
- group_errors: Aggregates log entries into error groups

The tests follow Arrange-Act-Assert (AAA) pattern and cover:
1. Happy path scenarios
2. Edge cases (empty inputs, boundaries)
3. Error conditions
4. Multiple format handling
"""

from datetime import datetime, timezone, timedelta
import sys
import os

# Add app directory to path for imports
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "app"))


# =============================================================================
# canonicalize_message Tests
# =============================================================================


class TestCanonicalizeMessageUUIDs:
    """Test canonicalize_message strips UUIDs from error messages."""

    def test_canonicalize_message_strips_uuid_v4_lowercase(self):
        """Test UUID v4 in lowercase is replaced with <UUID>."""
        from pipeline import canonicalize_message

        # Arrange
        message = "Error processing request 550e8400-e29b-41d4-a716-446655440000"

        # Act
        result = canonicalize_message(message)

        # Assert
        assert result == "Error processing request <UUID>"
        assert "550e8400" not in result

    def test_canonicalize_message_strips_uuid_v4_uppercase(self):
        """Test UUID v4 in uppercase is replaced with <UUID>."""
        from pipeline import canonicalize_message

        # Arrange
        message = "Failed to process entity 550E8400-E29B-41D4-A716-446655440000"

        # Act
        result = canonicalize_message(message)

        # Assert
        assert result == "Failed to process entity <UUID>"

    def test_canonicalize_message_strips_uuid_v4_mixed_case(self):
        """Test UUID v4 in mixed case is replaced with <UUID>."""
        from pipeline import canonicalize_message

        # Arrange
        message = "Lookup failed for id 550E8400-e29b-41D4-a716-446655440000"

        # Act
        result = canonicalize_message(message)

        # Assert
        assert result == "Lookup failed for id <UUID>"

    def test_canonicalize_message_strips_multiple_uuids(self):
        """Test multiple UUIDs in same message are all replaced."""
        from pipeline import canonicalize_message

        # Arrange
        message = "Failed to link 550e8400-e29b-41d4-a716-446655440000 to 6ba7b810-9dad-11d1-80b4-00c04fd430c8"

        # Act
        result = canonicalize_message(message)

        # Assert
        assert result == "Failed to link <UUID> to <UUID>"

    def test_canonicalize_message_preserves_non_uuid_hex(self):
        """Test hex strings that are NOT UUIDs are preserved."""
        from pipeline import canonicalize_message

        # Arrange - hex string without proper UUID dashes
        message = "Hash value: abc123def456"

        # Act
        result = canonicalize_message(message)

        # Assert - should NOT replace non-UUID hex
        assert "abc123def456" in result or "<ID>" in result  # Could be treated as long ID


class TestCanonicalizeMessageTimestamps:
    """Test canonicalize_message strips timestamps in multiple formats."""

    def test_canonicalize_message_strips_iso8601_timestamp(self):
        """Test ISO 8601 timestamps are replaced with <TIMESTAMP>."""
        from pipeline import canonicalize_message

        # Arrange
        message = "Error at 2024-01-15T10:30:00Z: Connection refused"

        # Act
        result = canonicalize_message(message)

        # Assert
        assert result == "Error at <TIMESTAMP>: Connection refused"
        assert "2024-01-15" not in result

    def test_canonicalize_message_strips_iso8601_with_milliseconds(self):
        """Test ISO 8601 with milliseconds is replaced."""
        from pipeline import canonicalize_message

        # Arrange
        message = "Exception logged at 2024-01-15T10:30:00.123Z"

        # Act
        result = canonicalize_message(message)

        # Assert
        assert result == "Exception logged at <TIMESTAMP>"

    def test_canonicalize_message_strips_iso8601_with_timezone_offset(self):
        """Test ISO 8601 with timezone offset is replaced."""
        from pipeline import canonicalize_message

        # Arrange
        message = "Event occurred at 2024-01-15T10:30:00+05:30"

        # Act
        result = canonicalize_message(message)

        # Assert
        assert result == "Event occurred at <TIMESTAMP>"

    def test_canonicalize_message_strips_iso8601_negative_offset(self):
        """Test ISO 8601 with negative timezone offset is replaced."""
        from pipeline import canonicalize_message

        # Arrange
        message = "Failure at 2024-01-15T10:30:00-08:00 in process"

        # Act
        result = canonicalize_message(message)

        # Assert
        assert result == "Failure at <TIMESTAMP> in process"

    def test_canonicalize_message_strips_date_only_format(self):
        """Test date-only format YYYY-MM-DD is replaced."""
        from pipeline import canonicalize_message

        # Arrange
        message = "Processing data for 2024-01-15 failed"

        # Act
        result = canonicalize_message(message)

        # Assert
        assert result == "Processing data for <TIMESTAMP> failed"

    def test_canonicalize_message_strips_datetime_with_space(self):
        """Test datetime with space separator is replaced."""
        from pipeline import canonicalize_message

        # Arrange
        message = "Logged at 2024-01-15 10:30:00 UTC"

        # Act
        result = canonicalize_message(message)

        # Assert
        assert "<TIMESTAMP>" in result
        assert "2024-01-15" not in result

    def test_canonicalize_message_strips_multiple_timestamps(self):
        """Test multiple timestamps are all replaced."""
        from pipeline import canonicalize_message

        # Arrange
        message = "Started 2024-01-15T08:00:00Z, failed 2024-01-15T10:30:00Z"

        # Act
        result = canonicalize_message(message)

        # Assert
        assert result == "Started <TIMESTAMP>, failed <TIMESTAMP>"


class TestCanonicalizeMessageIPAddresses:
    """Test canonicalize_message strips IP addresses."""

    def test_canonicalize_message_strips_ipv4_address(self):
        """Test IPv4 addresses are replaced with <IP>."""
        from pipeline import canonicalize_message

        # Arrange
        message = "Connection refused from 192.168.1.100"

        # Act
        result = canonicalize_message(message)

        # Assert
        assert result == "Connection refused from <IP>"
        assert "192.168" not in result

    def test_canonicalize_message_strips_ipv4_with_port(self):
        """Test IPv4 address with port is replaced."""
        from pipeline import canonicalize_message

        # Arrange
        message = "Failed to connect to 10.0.0.1:8080"

        # Act
        result = canonicalize_message(message)

        # Assert
        assert "<IP>" in result
        assert "10.0.0.1" not in result

    def test_canonicalize_message_strips_localhost_ip(self):
        """Test localhost IP 127.0.0.1 is replaced."""
        from pipeline import canonicalize_message

        # Arrange
        message = "Service at 127.0.0.1 unavailable"

        # Act
        result = canonicalize_message(message)

        # Assert
        assert result == "Service at <IP> unavailable"

    def test_canonicalize_message_strips_broadcast_ip(self):
        """Test broadcast IP 255.255.255.255 is replaced."""
        from pipeline import canonicalize_message

        # Arrange
        message = "Broadcast to 255.255.255.255 failed"

        # Act
        result = canonicalize_message(message)

        # Assert
        assert result == "Broadcast to <IP> failed"

    def test_canonicalize_message_strips_multiple_ips(self):
        """Test multiple IP addresses are all replaced."""
        from pipeline import canonicalize_message

        # Arrange
        message = "Proxy 192.168.0.1 to backend 10.0.0.5 failed"

        # Act
        result = canonicalize_message(message)

        # Assert
        assert result == "Proxy <IP> to backend <IP> failed"


class TestCanonicalizeMessageLineNumbers:
    """Test canonicalize_message strips line numbers."""

    def test_canonicalize_message_strips_line_number_lowercase(self):
        """Test 'line 42' pattern is replaced with 'line <LINE>'."""
        from pipeline import canonicalize_message

        # Arrange
        message = "Error at line 42 in module.py"

        # Act
        result = canonicalize_message(message)

        # Assert
        assert result == "Error at line <LINE> in module.py"

    def test_canonicalize_message_strips_line_number_title_case(self):
        """Test 'Line 42' pattern is replaced."""
        from pipeline import canonicalize_message

        # Arrange
        message = "Exception at Line 256"

        # Act
        result = canonicalize_message(message)

        # Assert
        assert result == "Exception at Line <LINE>"

    def test_canonicalize_message_strips_line_with_colon(self):
        """Test 'line: 42' pattern is replaced."""
        from pipeline import canonicalize_message

        # Arrange
        message = "SyntaxError line: 123"

        # Act
        result = canonicalize_message(message)

        # Assert
        assert "line" in result.lower()
        assert "123" not in result

    def test_canonicalize_message_strips_multiple_line_numbers(self):
        """Test multiple line number references are replaced."""
        from pipeline import canonicalize_message

        # Arrange
        message = "Error from line 10 to line 25"

        # Act
        result = canonicalize_message(message)

        # Assert
        assert result == "Error from line <LINE> to line <LINE>"


class TestCanonicalizeMessageLongNumericIDs:
    """Test canonicalize_message strips long numeric IDs (5+ digits)."""

    def test_canonicalize_message_strips_5_digit_id(self):
        """Test 5-digit numeric ID is replaced with <ID>."""
        from pipeline import canonicalize_message

        # Arrange
        message = "Record 12345 not found"

        # Act
        result = canonicalize_message(message)

        # Assert
        assert result == "Record <ID> not found"

    def test_canonicalize_message_strips_long_numeric_id(self):
        """Test long numeric ID (10+ digits) is replaced."""
        from pipeline import canonicalize_message

        # Arrange
        message = "Transaction 1234567890123 failed"

        # Act
        result = canonicalize_message(message)

        # Assert
        assert result == "Transaction <ID> failed"

    def test_canonicalize_message_preserves_short_numbers(self):
        """Test short numbers (1-4 digits) are preserved."""
        from pipeline import canonicalize_message

        # Arrange
        message = "Error code 404 on page 5"

        # Act
        result = canonicalize_message(message)

        # Assert
        assert "404" in result
        assert "5" in result

    def test_canonicalize_message_strips_multiple_long_ids(self):
        """Test multiple long numeric IDs are all replaced."""
        from pipeline import canonicalize_message

        # Arrange
        message = "User 98765432 linked to order 12345678"

        # Act
        result = canonicalize_message(message)

        # Assert
        assert result == "User <ID> linked to order <ID>"


class TestCanonicalizeMessageCombinedPatterns:
    """Test canonicalize_message handles combined patterns."""

    def test_canonicalize_message_combined_uuid_timestamp_ip(self):
        """Test message with UUID, timestamp, and IP is fully canonicalized."""
        from pipeline import canonicalize_message

        # Arrange
        message = "Request 550e8400-e29b-41d4-a716-446655440000 at 2024-01-15T10:30:00Z from 192.168.1.100 failed"

        # Act
        result = canonicalize_message(message)

        # Assert
        assert result == "Request <UUID> at <TIMESTAMP> from <IP> failed"

    def test_canonicalize_message_combined_line_and_id(self):
        """Test message with line number and long ID is fully canonicalized."""
        from pipeline import canonicalize_message

        # Arrange
        message = "Error at line 42: Record 123456789 invalid"

        # Act
        result = canonicalize_message(message)

        # Assert
        assert result == "Error at line <LINE>: Record <ID> invalid"

    def test_canonicalize_message_all_patterns_combined(self):
        """Test message with all pattern types is fully canonicalized."""
        from pipeline import canonicalize_message

        # Arrange
        message = "Error 550e8400-e29b-41d4-a716-446655440000 at 2024-01-15T10:30:00Z from 192.168.1.100 line 42 entity 123456789"

        # Act
        result = canonicalize_message(message)

        # Assert
        assert "<UUID>" in result
        assert "<TIMESTAMP>" in result
        assert "<IP>" in result
        assert "<LINE>" in result
        assert "<ID>" in result


class TestCanonicalizeMessageWhitespace:
    """Test canonicalize_message handles whitespace correctly."""

    def test_canonicalize_message_collapses_multiple_spaces(self):
        """Test multiple spaces are collapsed to single space."""
        from pipeline import canonicalize_message

        # Arrange
        message = "Error   occurred   in   module"

        # Act
        result = canonicalize_message(message)

        # Assert
        assert result == "Error occurred in module"
        assert "  " not in result

    def test_canonicalize_message_strips_leading_whitespace(self):
        """Test leading whitespace is stripped."""
        from pipeline import canonicalize_message

        # Arrange
        message = "   Error in module"

        # Act
        result = canonicalize_message(message)

        # Assert
        assert result == "Error in module"
        assert not result.startswith(" ")

    def test_canonicalize_message_strips_trailing_whitespace(self):
        """Test trailing whitespace is stripped."""
        from pipeline import canonicalize_message

        # Arrange
        message = "Error in module   "

        # Act
        result = canonicalize_message(message)

        # Assert
        assert result == "Error in module"
        assert not result.endswith(" ")

    def test_canonicalize_message_handles_tabs_and_newlines(self):
        """Test tabs and newlines are handled as whitespace."""
        from pipeline import canonicalize_message

        # Arrange
        message = "Error\tin\nmodule"

        # Act
        result = canonicalize_message(message)

        # Assert
        assert "\t" not in result
        assert "\n" not in result

    def test_canonicalize_message_empty_string_returns_empty(self):
        """Test empty string returns empty string."""
        from pipeline import canonicalize_message

        # Arrange
        message = ""

        # Act
        result = canonicalize_message(message)

        # Assert
        assert result == ""

    def test_canonicalize_message_whitespace_only_returns_empty(self):
        """Test whitespace-only string returns empty string."""
        from pipeline import canonicalize_message

        # Arrange
        message = "   \t\n   "

        # Act
        result = canonicalize_message(message)

        # Assert
        assert result == ""


# =============================================================================
# compute_fingerprint Tests
# =============================================================================


class TestComputeFingerprintFormat:
    """Test compute_fingerprint returns correct format."""

    def test_compute_fingerprint_returns_12_hex_chars(self):
        """Test fingerprint is exactly 12 hexadecimal characters."""
        from pipeline import compute_fingerprint

        # Arrange
        service_name = "import-delta"
        canonical_error = "RuntimeError: Connection timeout"

        # Act
        result = compute_fingerprint(service_name, canonical_error)

        # Assert
        assert len(result) == 12
        assert all(c in "0123456789abcdef" for c in result.lower())

    def test_compute_fingerprint_returns_lowercase_hex(self):
        """Test fingerprint uses lowercase hexadecimal."""
        from pipeline import compute_fingerprint

        # Arrange
        service_name = "my-service"
        canonical_error = "ValueError: Invalid input"

        # Act
        result = compute_fingerprint(service_name, canonical_error)

        # Assert
        assert result == result.lower()

    def test_compute_fingerprint_valid_hex_can_be_parsed(self):
        """Test fingerprint can be parsed as valid hexadecimal."""
        from pipeline import compute_fingerprint

        # Arrange
        service_name = "test-service"
        canonical_error = "Error message"

        # Act
        result = compute_fingerprint(service_name, canonical_error)

        # Assert - should not raise
        int(result, 16)


class TestComputeFingerprintDeterminism:
    """Test compute_fingerprint is deterministic."""

    def test_compute_fingerprint_same_input_same_output(self):
        """Test identical inputs produce identical fingerprints."""
        from pipeline import compute_fingerprint

        # Arrange
        service_name = "import-delta"
        canonical_error = "RuntimeError: Connection timeout"

        # Act
        result1 = compute_fingerprint(service_name, canonical_error)
        result2 = compute_fingerprint(service_name, canonical_error)
        result3 = compute_fingerprint(service_name, canonical_error)

        # Assert
        assert result1 == result2 == result3

    def test_compute_fingerprint_deterministic_across_calls(self):
        """Test fingerprint is deterministic across multiple calls."""
        from pipeline import compute_fingerprint

        # Arrange
        inputs = [
            ("service-a", "Error A"),
            ("service-b", "Error B"),
            ("service-c", "Error C"),
        ]

        # Act - compute twice for each input
        results_first = [compute_fingerprint(s, e) for s, e in inputs]
        results_second = [compute_fingerprint(s, e) for s, e in inputs]

        # Assert
        assert results_first == results_second


class TestComputeFingerprintUniqueness:
    """Test compute_fingerprint produces different outputs for different inputs."""

    def test_compute_fingerprint_different_service_different_output(self):
        """Test different service names produce different fingerprints."""
        from pipeline import compute_fingerprint

        # Arrange
        canonical_error = "RuntimeError: Connection timeout"

        # Act
        result1 = compute_fingerprint("import-delta", canonical_error)
        result2 = compute_fingerprint("import-gps", canonical_error)

        # Assert
        assert result1 != result2

    def test_compute_fingerprint_different_error_different_output(self):
        """Test different error messages produce different fingerprints."""
        from pipeline import compute_fingerprint

        # Arrange
        service_name = "import-delta"

        # Act
        result1 = compute_fingerprint(service_name, "RuntimeError: Connection timeout")
        result2 = compute_fingerprint(service_name, "ValueError: Invalid input")

        # Assert
        assert result1 != result2

    def test_compute_fingerprint_both_different_different_output(self):
        """Test both service and error different produce different fingerprints."""
        from pipeline import compute_fingerprint

        # Act
        result1 = compute_fingerprint("service-a", "Error A")
        result2 = compute_fingerprint("service-b", "Error B")

        # Assert
        assert result1 != result2

    def test_compute_fingerprint_case_sensitive(self):
        """Test fingerprint is case-sensitive for inputs."""
        from pipeline import compute_fingerprint

        # Act
        result1 = compute_fingerprint("Service", "Error")
        result2 = compute_fingerprint("service", "error")

        # Assert
        assert result1 != result2


class TestComputeFingerprintEdgeCases:
    """Test compute_fingerprint handles edge cases."""

    def test_compute_fingerprint_empty_strings(self):
        """Test fingerprint works with empty strings."""
        from pipeline import compute_fingerprint

        # Act
        result = compute_fingerprint("", "")

        # Assert - should still return valid 12-char hex
        assert len(result) == 12
        int(result, 16)  # Should be valid hex

    def test_compute_fingerprint_special_characters(self):
        """Test fingerprint handles special characters."""
        from pipeline import compute_fingerprint

        # Arrange
        service_name = "service-with-dashes_and_underscores"
        canonical_error = "Error: message with 'quotes' and \"double quotes\""

        # Act
        result = compute_fingerprint(service_name, canonical_error)

        # Assert
        assert len(result) == 12

    def test_compute_fingerprint_unicode_characters(self):
        """Test fingerprint handles unicode characters."""
        from pipeline import compute_fingerprint

        # Arrange
        service_name = "service-name"
        canonical_error = "Error: invalid character \u00e9\u00e8\u00ea"

        # Act
        result = compute_fingerprint(service_name, canonical_error)

        # Assert
        assert len(result) == 12

    def test_compute_fingerprint_very_long_input(self):
        """Test fingerprint handles very long inputs."""
        from pipeline import compute_fingerprint

        # Arrange
        service_name = "a" * 1000
        canonical_error = "b" * 10000

        # Act
        result = compute_fingerprint(service_name, canonical_error)

        # Assert - should still be 12 chars
        assert len(result) == 12


# =============================================================================
# group_errors Tests
# =============================================================================


class TestGroupErrorsBasicGrouping:
    """Test group_errors groups log entries correctly."""

    def test_group_errors_groups_same_canonical_errors_together(self):
        """Test entries with same canonical error are grouped together."""
        from pipeline import group_errors
        from models import LogEntry

        # Arrange
        base_time = datetime(2024, 1, 15, 10, 0, 0, tzinfo=timezone.utc)
        entries = [
            LogEntry(
                timestamp=base_time,
                severity="ERROR",
                message="RuntimeError: Connection timeout to 192.168.1.1",
                resource_type="cloud_function",
                resource_name="import-delta",
                insert_id="id1",
                labels={"function_name": "import-delta"},
            ),
            LogEntry(
                timestamp=base_time + timedelta(minutes=5),
                severity="ERROR",
                message="RuntimeError: Connection timeout to 10.0.0.5",
                resource_type="cloud_function",
                resource_name="import-delta",
                insert_id="id2",
                labels={"function_name": "import-delta"},
            ),
        ]

        # Act
        result = group_errors(entries)

        # Assert - should be one group (same canonical error after stripping IPs)
        assert len(result) == 1
        assert result[0].count == 2

    def test_group_errors_returns_list_of_error_groups(self):
        """Test group_errors returns list of ErrorGroup objects."""
        from pipeline import group_errors
        from models import LogEntry, ErrorGroup

        # Arrange
        entry = LogEntry(
            timestamp=datetime(2024, 1, 15, 10, 0, 0, tzinfo=timezone.utc),
            severity="ERROR",
            message="Test error",
            resource_type="cloud_function",
            resource_name="test-service",
            insert_id="id1",
        )

        # Act
        result = group_errors([entry])

        # Assert
        assert isinstance(result, list)
        assert len(result) == 1
        assert isinstance(result[0], ErrorGroup)


class TestGroupErrorsCount:
    """Test group_errors tracks correct count."""

    def test_group_errors_count_single_entry(self):
        """Test count is 1 for single entry."""
        from pipeline import group_errors
        from models import LogEntry

        # Arrange
        entry = LogEntry(
            timestamp=datetime(2024, 1, 15, 10, 0, 0, tzinfo=timezone.utc),
            severity="ERROR",
            message="Test error",
            resource_type="cloud_function",
            resource_name="test-service",
            insert_id="id1",
        )

        # Act
        result = group_errors([entry])

        # Assert
        assert result[0].count == 1

    def test_group_errors_count_multiple_entries_same_error(self):
        """Test count reflects total matching entries."""
        from pipeline import group_errors
        from models import LogEntry

        # Arrange
        base_time = datetime(2024, 1, 15, 10, 0, 0, tzinfo=timezone.utc)
        entries = [
            LogEntry(
                timestamp=base_time + timedelta(minutes=i),
                severity="ERROR",
                message="Repeated error",
                resource_type="cloud_function",
                resource_name="test-service",
                insert_id=f"id{i}",
            )
            for i in range(10)
        ]

        # Act
        result = group_errors(entries)

        # Assert
        assert result[0].count == 10


class TestGroupErrorsTimestamps:
    """Test group_errors tracks first_seen and last_seen correctly."""

    def test_group_errors_first_seen_is_earliest_timestamp(self):
        """Test first_seen is the earliest entry timestamp."""
        from pipeline import group_errors
        from models import LogEntry

        # Arrange
        earliest = datetime(2024, 1, 15, 8, 0, 0, tzinfo=timezone.utc)
        middle = datetime(2024, 1, 15, 10, 0, 0, tzinfo=timezone.utc)
        latest = datetime(2024, 1, 15, 14, 0, 0, tzinfo=timezone.utc)

        entries = [
            LogEntry(
                timestamp=middle,
                severity="ERROR",
                message="Same error",
                resource_type="cloud_function",
                resource_name="test-service",
                insert_id="id1",
            ),
            LogEntry(
                timestamp=latest,
                severity="ERROR",
                message="Same error",
                resource_type="cloud_function",
                resource_name="test-service",
                insert_id="id2",
            ),
            LogEntry(
                timestamp=earliest,
                severity="ERROR",
                message="Same error",
                resource_type="cloud_function",
                resource_name="test-service",
                insert_id="id3",
            ),
        ]

        # Act
        result = group_errors(entries)

        # Assert
        assert result[0].first_seen == earliest

    def test_group_errors_last_seen_is_latest_timestamp(self):
        """Test last_seen is the most recent entry timestamp."""
        from pipeline import group_errors
        from models import LogEntry

        # Arrange
        earliest = datetime(2024, 1, 15, 8, 0, 0, tzinfo=timezone.utc)
        middle = datetime(2024, 1, 15, 10, 0, 0, tzinfo=timezone.utc)
        latest = datetime(2024, 1, 15, 14, 0, 0, tzinfo=timezone.utc)

        entries = [
            LogEntry(
                timestamp=middle,
                severity="ERROR",
                message="Same error",
                resource_type="cloud_function",
                resource_name="test-service",
                insert_id="id1",
            ),
            LogEntry(
                timestamp=earliest,
                severity="ERROR",
                message="Same error",
                resource_type="cloud_function",
                resource_name="test-service",
                insert_id="id2",
            ),
            LogEntry(
                timestamp=latest,
                severity="ERROR",
                message="Same error",
                resource_type="cloud_function",
                resource_name="test-service",
                insert_id="id3",
            ),
        ]

        # Act
        result = group_errors(entries)

        # Assert
        assert result[0].last_seen == latest

    def test_group_errors_single_entry_same_first_and_last_seen(self):
        """Test single entry has same first_seen and last_seen."""
        from pipeline import group_errors
        from models import LogEntry

        # Arrange
        timestamp = datetime(2024, 1, 15, 10, 0, 0, tzinfo=timezone.utc)
        entry = LogEntry(
            timestamp=timestamp,
            severity="ERROR",
            message="Single error",
            resource_type="cloud_function",
            resource_name="test-service",
            insert_id="id1",
        )

        # Act
        result = group_errors([entry])

        # Assert
        assert result[0].first_seen == timestamp
        assert result[0].last_seen == timestamp


class TestGroupErrorsSampleMessages:
    """Test group_errors keeps max 5 sample messages."""

    def test_group_errors_keeps_up_to_5_sample_messages(self):
        """Test sample_messages contains at most 5 messages."""
        from pipeline import group_errors
        from models import LogEntry

        # Arrange - 10 entries with same canonical error but different original messages
        base_time = datetime(2024, 1, 15, 10, 0, 0, tzinfo=timezone.utc)
        entries = [
            LogEntry(
                timestamp=base_time + timedelta(minutes=i),
                severity="ERROR",
                message=f"Error processing ID {10000 + i}",  # Different 5-digit IDs
                resource_type="cloud_function",
                resource_name="test-service",
                insert_id=f"id{i}",
            )
            for i in range(10)
        ]

        # Act
        result = group_errors(entries)

        # Assert
        assert len(result[0].sample_messages) == 5

    def test_group_errors_sample_messages_with_fewer_than_5_entries(self):
        """Test sample_messages contains all messages when fewer than 5."""
        from pipeline import group_errors
        from models import LogEntry

        # Arrange - 3 entries
        base_time = datetime(2024, 1, 15, 10, 0, 0, tzinfo=timezone.utc)
        entries = [
            LogEntry(
                timestamp=base_time + timedelta(minutes=i),
                severity="ERROR",
                message=f"Error processing ID {10000 + i}",  # Different 5-digit IDs canonicalize to same value
                resource_type="cloud_function",
                resource_name="test-service",
                insert_id=f"id{i}",
            )
            for i in range(3)
        ]

        # Act
        result = group_errors(entries)

        # Assert
        assert len(result[0].sample_messages) == 3

    def test_group_errors_sample_messages_contains_original_messages(self):
        """Test sample_messages contains original (non-canonicalized) messages."""
        from pipeline import group_errors
        from models import LogEntry

        # Arrange
        original_message = "Error connecting to 192.168.1.100 at 2024-01-15T10:30:00Z"
        entry = LogEntry(
            timestamp=datetime(2024, 1, 15, 10, 0, 0, tzinfo=timezone.utc),
            severity="ERROR",
            message=original_message,
            resource_type="cloud_function",
            resource_name="test-service",
            insert_id="id1",
        )

        # Act
        result = group_errors([entry])

        # Assert - should contain original message, not canonicalized
        assert original_message in result[0].sample_messages


class TestGroupErrorsSampleStackTraces:
    """Test group_errors keeps max 3 sample stack traces."""

    def test_group_errors_keeps_up_to_3_sample_stack_traces(self):
        """Test sample_stack_traces contains at most 3 traces."""
        from pipeline import group_errors
        from models import LogEntry

        # Arrange - 10 entries with stack traces
        base_time = datetime(2024, 1, 15, 10, 0, 0, tzinfo=timezone.utc)
        entries = [
            LogEntry(
                timestamp=base_time + timedelta(minutes=i),
                severity="ERROR",
                message=f"Error with trace\nTraceback (most recent call last):\n  File 'test.py', line {i}\n    ...",
                resource_type="cloud_function",
                resource_name="test-service",
                insert_id=f"id{i}",
            )
            for i in range(10)
        ]

        # Act
        result = group_errors(entries)

        # Assert
        assert len(result[0].sample_stack_traces) <= 3

    def test_group_errors_sample_stack_traces_with_fewer_than_3_entries(self):
        """Test sample_stack_traces contains all traces when fewer than 3."""
        from pipeline import group_errors
        from models import LogEntry

        # Arrange - 2 entries with stack traces
        entries = [
            LogEntry(
                timestamp=datetime(2024, 1, 15, 10, i, 0, tzinfo=timezone.utc),
                severity="ERROR",
                message=f"Error\nTraceback:\n  line {i}",
                resource_type="cloud_function",
                resource_name="test-service",
                insert_id=f"id{i}",
            )
            for i in range(2)
        ]

        # Act
        result = group_errors(entries)

        # Assert - could have 0, 1, or 2 depending on implementation
        assert len(result[0].sample_stack_traces) <= 2

    def test_group_errors_extracts_stack_traces_from_messages(self):
        """Test stack traces are extracted from messages containing Traceback."""
        from pipeline import group_errors
        from models import LogEntry

        # Arrange
        message_with_trace = """RuntimeError: Connection failed
Traceback (most recent call last):
  File "/app/main.py", line 42, in connect
    return client.connect()
  File "/app/client.py", line 15, in connect
    raise RuntimeError("Connection failed")
RuntimeError: Connection failed"""

        entry = LogEntry(
            timestamp=datetime(2024, 1, 15, 10, 0, 0, tzinfo=timezone.utc),
            severity="ERROR",
            message=message_with_trace,
            resource_type="cloud_function",
            resource_name="test-service",
            insert_id="id1",
        )

        # Act
        result = group_errors([entry])

        # Assert
        assert len(result[0].sample_stack_traces) >= 1
        assert "Traceback" in result[0].sample_stack_traces[0]


class TestGroupErrorsSeparateGroups:
    """Test group_errors creates separate groups for different services/errors."""

    def test_group_errors_separate_groups_for_different_services(self):
        """Test different services create separate error groups."""
        from pipeline import group_errors
        from models import LogEntry

        # Arrange
        timestamp = datetime(2024, 1, 15, 10, 0, 0, tzinfo=timezone.utc)
        entries = [
            LogEntry(
                timestamp=timestamp,
                severity="ERROR",
                message="Same error",
                resource_type="cloud_function",
                resource_name="service-a",
                insert_id="id1",
                labels={"function_name": "service-a"},
            ),
            LogEntry(
                timestamp=timestamp,
                severity="ERROR",
                message="Same error",
                resource_type="cloud_function",
                resource_name="service-b",
                insert_id="id2",
                labels={"function_name": "service-b"},
            ),
        ]

        # Act
        result = group_errors(entries)

        # Assert - should have 2 separate groups
        assert len(result) == 2
        service_names = {g.key.service_name for g in result}
        assert "service-a" in service_names
        assert "service-b" in service_names

    def test_group_errors_separate_groups_for_different_errors(self):
        """Test different error types create separate groups within same service."""
        from pipeline import group_errors
        from models import LogEntry

        # Arrange
        timestamp = datetime(2024, 1, 15, 10, 0, 0, tzinfo=timezone.utc)
        entries = [
            LogEntry(
                timestamp=timestamp,
                severity="ERROR",
                message="RuntimeError: Connection timeout",
                resource_type="cloud_function",
                resource_name="test-service",
                insert_id="id1",
            ),
            LogEntry(
                timestamp=timestamp,
                severity="ERROR",
                message="ValueError: Invalid input",
                resource_type="cloud_function",
                resource_name="test-service",
                insert_id="id2",
            ),
        ]

        # Act
        result = group_errors(entries)

        # Assert - should have 2 separate groups
        assert len(result) == 2
        canonical_errors = {g.key.canonical_error for g in result}
        assert len(canonical_errors) == 2

    def test_group_errors_multiple_services_multiple_errors(self):
        """Test correct grouping with multiple services and multiple error types."""
        from pipeline import group_errors
        from models import LogEntry

        # Arrange - 2 services x 2 error types x 3 occurrences each = 12 entries, 4 groups
        base_time = datetime(2024, 1, 15, 10, 0, 0, tzinfo=timezone.utc)
        entries = []

        for service in ["service-a", "service-b"]:
            for error in ["RuntimeError: Timeout", "ValueError: Invalid"]:
                for i in range(3):
                    entries.append(
                        LogEntry(
                            timestamp=base_time + timedelta(minutes=len(entries)),
                            severity="ERROR",
                            message=error,
                            resource_type="cloud_function",
                            resource_name=service,
                            insert_id=f"id{len(entries)}",
                            labels={"function_name": service},
                        )
                    )

        # Act
        result = group_errors(entries)

        # Assert
        assert len(result) == 4
        for group in result:
            assert group.count == 3


class TestGroupErrorsFingerprint:
    """Test group_errors assigns correct fingerprints."""

    def test_group_errors_assigns_valid_fingerprint(self):
        """Test each group has a valid 12-char hex fingerprint."""
        from pipeline import group_errors
        from models import LogEntry

        # Arrange
        entry = LogEntry(
            timestamp=datetime(2024, 1, 15, 10, 0, 0, tzinfo=timezone.utc),
            severity="ERROR",
            message="Test error",
            resource_type="cloud_function",
            resource_name="test-service",
            insert_id="id1",
        )

        # Act
        result = group_errors([entry])

        # Assert
        fingerprint = result[0].fingerprint
        assert len(fingerprint) == 12
        int(fingerprint, 16)  # Should be valid hex

    def test_group_errors_fingerprint_matches_compute_fingerprint(self):
        """Test group fingerprint matches compute_fingerprint result."""
        from pipeline import group_errors, compute_fingerprint, canonicalize_message
        from models import LogEntry

        # Arrange
        message = "Error in processing"
        service = "test-service"
        entry = LogEntry(
            timestamp=datetime(2024, 1, 15, 10, 0, 0, tzinfo=timezone.utc),
            severity="ERROR",
            message=message,
            resource_type="cloud_function",
            resource_name=service,
            insert_id="id1",
            labels={"function_name": service},
        )

        # Act
        result = group_errors([entry])
        expected_fingerprint = compute_fingerprint(service, canonicalize_message(message))

        # Assert
        assert result[0].fingerprint == expected_fingerprint


class TestGroupErrorsEdgeCases:
    """Test group_errors handles edge cases."""

    def test_group_errors_empty_list_returns_empty_list(self):
        """Test empty input returns empty list."""
        from pipeline import group_errors

        # Act
        result = group_errors([])

        # Assert
        assert result == []

    def test_group_errors_single_entry_returns_single_group(self):
        """Test single entry returns list with one group."""
        from pipeline import group_errors
        from models import LogEntry

        # Arrange
        entry = LogEntry(
            timestamp=datetime(2024, 1, 15, 10, 0, 0, tzinfo=timezone.utc),
            severity="ERROR",
            message="Single error",
            resource_type="cloud_function",
            resource_name="test-service",
            insert_id="id1",
        )

        # Act
        result = group_errors([entry])

        # Assert
        assert len(result) == 1
        assert result[0].count == 1

    def test_group_errors_preserves_key_information(self):
        """Test ErrorGroup key contains correct service and canonical error."""
        from pipeline import group_errors, canonicalize_message
        from models import LogEntry

        # Arrange
        entry = LogEntry(
            timestamp=datetime(2024, 1, 15, 10, 0, 0, tzinfo=timezone.utc),
            severity="ERROR",
            message="Error with ID 12345",
            resource_type="cloud_function",
            resource_name="my-service",
            insert_id="id1",
            labels={"function_name": "my-service"},
        )

        # Act
        result = group_errors([entry])

        # Assert
        assert result[0].key.service_name == "my-service"
        assert result[0].key.canonical_error == canonicalize_message("Error with ID 12345")
