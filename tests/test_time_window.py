"""
TDD tests for time window filtering functionality.

These tests are written BEFORE the implementation (TDD approach).
The module `time_window.py` does not exist yet - tests should FAIL initially.

Time Window Requirements:
- Skip the last hour of errors to avoid in-progress/testing noise
- Default lookback: 24 hours
- Default skip recent: 1 hour
- Returns (start_time, end_time) tuple
"""

from datetime import datetime, timedelta, timezone

import pytest
from freezegun import freeze_time


class TestGetErrorTimeWindowReturnsCorrectType:
    """Tests verifying the function returns the correct type."""

    @freeze_time("2024-01-15 10:30:00", tz_offset=0)
    def test_get_error_time_window_returns_tuple(self):
        """Verify that get_error_time_window returns a tuple."""
        # Arrange
        from time_window import get_error_time_window

        # Act
        result = get_error_time_window()

        # Assert
        assert isinstance(result, tuple)
        assert len(result) == 2

    @freeze_time("2024-01-15 10:30:00", tz_offset=0)
    def test_get_error_time_window_returns_datetime_objects(self):
        """Verify that both elements in the tuple are datetime objects."""
        # Arrange
        from time_window import get_error_time_window

        # Act
        start, end = get_error_time_window()

        # Assert
        assert isinstance(start, datetime)
        assert isinstance(end, datetime)


class TestGetErrorTimeWindowEndTime:
    """Tests verifying the end_time is correctly calculated."""

    @freeze_time("2024-01-15 10:30:00", tz_offset=0)
    def test_get_error_time_window_end_time_is_in_past(self):
        """Verify that end_time is in the past (not current time)."""
        # Arrange
        from time_window import get_error_time_window

        now = datetime(2024, 1, 15, 10, 30, 0, tzinfo=timezone.utc)

        # Act
        start, end = get_error_time_window()

        # Assert
        assert end < now

    @freeze_time("2024-01-15 10:30:00", tz_offset=0)
    def test_get_error_time_window_skips_recent_hour(self):
        """
        Verify that end_time skips the most recent hour by default.

        At 10:30, with skip_recent_hours=1 (default), end_time should be 9:30.
        """
        # Arrange
        from time_window import get_error_time_window

        expected_end = datetime(2024, 1, 15, 9, 30, 0, tzinfo=timezone.utc)

        # Act
        start, end = get_error_time_window()

        # Assert
        assert end == expected_end

    @freeze_time("2024-01-15 10:30:00", tz_offset=0)
    def test_get_error_time_window_custom_skip_hours(self):
        """
        Verify that skip_recent_hours parameter works correctly.

        At 10:30, with skip_recent_hours=2, end_time should be 8:30.
        """
        # Arrange
        from time_window import get_error_time_window

        expected_end = datetime(2024, 1, 15, 8, 30, 0, tzinfo=timezone.utc)

        # Act
        start, end = get_error_time_window(skip_recent_hours=2)

        # Assert
        assert end == expected_end


class TestGetErrorTimeWindowLookback:
    """Tests verifying the lookback period is correctly calculated."""

    @freeze_time("2024-01-15 10:30:00", tz_offset=0)
    def test_get_error_time_window_24h_lookback_default(self):
        """
        Verify 24-hour lookback is applied by default.

        At 10:30, with default lookback_hours=24 and skip_recent_hours=1:
        - end_time = 9:30 (1 hour ago)
        - start_time = 9:30 yesterday (23 hours before end_time, since 24h - 1h = 23h effective)

        Actually: start = now - lookback_hours, end = now - skip_recent_hours
        So: start = 10:30 - 24h = 10:30 yesterday, end = 10:30 - 1h = 9:30
        """
        # Arrange
        from time_window import get_error_time_window

        expected_start = datetime(2024, 1, 14, 10, 30, 0, tzinfo=timezone.utc)
        expected_end = datetime(2024, 1, 15, 9, 30, 0, tzinfo=timezone.utc)

        # Act
        start, end = get_error_time_window()

        # Assert
        assert start == expected_start
        assert end == expected_end

    @freeze_time("2024-01-15 10:30:00", tz_offset=0)
    def test_get_error_time_window_custom_lookback(self):
        """
        Verify custom lookback_hours parameter works correctly.

        At 10:30, with lookback_hours=12 and skip_recent_hours=1 (default):
        - end_time = 9:30 (1 hour ago)
        - start_time = 10:30 - 12h = 22:30 yesterday
        """
        # Arrange
        from time_window import get_error_time_window

        expected_start = datetime(2024, 1, 14, 22, 30, 0, tzinfo=timezone.utc)
        expected_end = datetime(2024, 1, 15, 9, 30, 0, tzinfo=timezone.utc)

        # Act
        start, end = get_error_time_window(lookback_hours=12)

        # Assert
        assert start == expected_start
        assert end == expected_end

    @freeze_time("2024-01-15 10:30:00", tz_offset=0)
    def test_get_error_time_window_custom_both_parameters(self):
        """
        Verify both parameters can be customized together.

        At 10:30, with lookback_hours=48 and skip_recent_hours=3:
        - end_time = 7:30 (3 hours ago)
        - start_time = 10:30 - 48h = 10:30 two days ago
        """
        # Arrange
        from time_window import get_error_time_window

        expected_start = datetime(2024, 1, 13, 10, 30, 0, tzinfo=timezone.utc)
        expected_end = datetime(2024, 1, 15, 7, 30, 0, tzinfo=timezone.utc)

        # Act
        start, end = get_error_time_window(lookback_hours=48, skip_recent_hours=3)

        # Assert
        assert start == expected_start
        assert end == expected_end


class TestGetErrorTimeWindowEdgeCases:
    """Tests for edge cases and invariants."""

    @freeze_time("2024-01-15 10:30:00", tz_offset=0)
    def test_get_error_time_window_start_before_end(self):
        """
        Verify that start_time is always before end_time.

        This is a critical invariant for the time window.
        """
        # Arrange
        from time_window import get_error_time_window

        # Act
        start, end = get_error_time_window()

        # Assert
        assert start < end

    @freeze_time("2024-01-15 10:30:00", tz_offset=0)
    def test_get_error_time_window_duration_equals_lookback_minus_skip(self):
        """
        Verify the duration between start and end equals lookback_hours - skip_recent_hours.

        With default values (24h lookback, 1h skip):
        Duration = 24 - 1 = 23 hours
        """
        # Arrange
        from time_window import get_error_time_window

        expected_duration_hours = 23  # 24 - 1

        # Act
        start, end = get_error_time_window()

        # Assert
        actual_duration = end - start
        expected_duration = timedelta(hours=expected_duration_hours)
        assert actual_duration == expected_duration

    @freeze_time("2024-01-15 10:30:00", tz_offset=0)
    def test_get_error_time_window_duration_custom_values(self):
        """
        Verify duration calculation with custom parameters.

        With lookback_hours=48 and skip_recent_hours=6:
        Duration = 48 - 6 = 42 hours
        """
        # Arrange
        from time_window import get_error_time_window

        lookback = 48
        skip = 6
        expected_duration_hours = lookback - skip  # 42

        # Act
        start, end = get_error_time_window(lookback_hours=lookback, skip_recent_hours=skip)

        # Assert
        actual_duration = end - start
        expected_duration = timedelta(hours=expected_duration_hours)
        assert actual_duration == expected_duration

    @freeze_time("2024-01-15 10:30:00", tz_offset=0)
    def test_get_error_time_window_zero_skip_hours(self):
        """
        Verify that skip_recent_hours=0 results in end_time being 'now'.

        At 10:30, with skip_recent_hours=0:
        - end_time = 10:30 (current time)
        """
        # Arrange
        from time_window import get_error_time_window

        expected_end = datetime(2024, 1, 15, 10, 30, 0, tzinfo=timezone.utc)

        # Act
        start, end = get_error_time_window(skip_recent_hours=0)

        # Assert
        assert end == expected_end

    @freeze_time("2024-01-15 02:30:00", tz_offset=0)
    def test_get_error_time_window_crosses_midnight(self):
        """
        Verify time window calculation works correctly when crossing midnight.

        At 02:30 on Jan 15, with 24h lookback and 1h skip:
        - end_time = 01:30 (Jan 15)
        - start_time = 02:30 (Jan 14)
        """
        # Arrange
        from time_window import get_error_time_window

        expected_start = datetime(2024, 1, 14, 2, 30, 0, tzinfo=timezone.utc)
        expected_end = datetime(2024, 1, 15, 1, 30, 0, tzinfo=timezone.utc)

        # Act
        start, end = get_error_time_window()

        # Assert
        assert start == expected_start
        assert end == expected_end


class TestGetErrorTimeWindowTimezoneHandling:
    """Tests for timezone-aware datetime handling."""

    @freeze_time("2024-01-15 10:30:00", tz_offset=0)
    def test_get_error_time_window_returns_utc_aware_datetimes(self):
        """
        Verify that returned datetimes are timezone-aware (UTC).
        """
        # Arrange
        from time_window import get_error_time_window

        # Act
        start, end = get_error_time_window()

        # Assert
        assert start.tzinfo is not None
        assert end.tzinfo is not None
        assert start.tzinfo == timezone.utc
        assert end.tzinfo == timezone.utc


class TestGetErrorTimeWindowValidation:
    """Tests for input validation (optional but good practice)."""

    @freeze_time("2024-01-15 10:30:00", tz_offset=0)
    def test_get_error_time_window_negative_lookback_raises_error(self):
        """
        Verify that negative lookback_hours raises an appropriate error.
        """
        # Arrange
        from time_window import get_error_time_window

        # Act & Assert
        with pytest.raises(ValueError, match="lookback_hours"):
            get_error_time_window(lookback_hours=-1)

    @freeze_time("2024-01-15 10:30:00", tz_offset=0)
    def test_get_error_time_window_negative_skip_raises_error(self):
        """
        Verify that negative skip_recent_hours raises an appropriate error.
        """
        # Arrange
        from time_window import get_error_time_window

        # Act & Assert
        with pytest.raises(ValueError, match="skip_recent_hours"):
            get_error_time_window(skip_recent_hours=-1)

    @freeze_time("2024-01-15 10:30:00", tz_offset=0)
    def test_get_error_time_window_skip_exceeds_lookback_raises_error(self):
        """
        Verify that skip_recent_hours > lookback_hours raises an error.

        If skip is larger than lookback, start would be after end, which is invalid.
        """
        # Arrange
        from time_window import get_error_time_window

        # Act & Assert
        with pytest.raises(ValueError, match="skip_recent_hours.*lookback_hours"):
            get_error_time_window(lookback_hours=1, skip_recent_hours=2)
