"""
Time window utilities for error log analysis.

Provides functions to calculate time windows for querying error logs,
with support for skipping recent hours to avoid in-progress/testing noise.
"""

from datetime import datetime, timedelta, timezone


def get_error_time_window(
    lookback_hours: int = 24,
    skip_recent_hours: int = 1,
) -> tuple[datetime, datetime]:
    """
    Calculate the time window for error analysis.

    Skips the most recent hours to avoid in-progress/testing noise.

    :param lookback_hours: Total hours to look back (default: 24)
    :param skip_recent_hours: Hours to skip at the end (default: 1)
    :returns: Tuple of (start_time, end_time) as UTC-aware datetimes
    :raises ValueError: If lookback_hours < 0, skip_recent_hours < 0,
                        or skip_recent_hours >= lookback_hours
    """
    if lookback_hours < 0:
        raise ValueError("lookback_hours must be non-negative")
    if skip_recent_hours < 0:
        raise ValueError("skip_recent_hours must be non-negative")
    if skip_recent_hours >= lookback_hours:
        raise ValueError("skip_recent_hours must be less than lookback_hours")

    now = datetime.now(timezone.utc)
    end_time = now - timedelta(hours=skip_recent_hours)
    start_time = now - timedelta(hours=lookback_hours)

    return (start_time, end_time)
