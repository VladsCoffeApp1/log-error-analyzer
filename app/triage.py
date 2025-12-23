"""
Triage logic for log-error-analyzer v2.

This module determines what action to take for an error group based on its
tracking disposition status:
- New errors -> ANALYZE_NEW
- Accepted errors -> SKIP
- Temporary errors below threshold -> SKIP
- Temporary errors at/above threshold -> ANALYZE_NEW
- Resolved errors that recur -> ANALYZE_REGRESSION
- Actionable errors -> UPDATE_ISSUE

Beads Issue: FIRMS-1c4
"""

from models import Disposition, ErrorGroup, ErrorTracking, TriageResult

# Threshold for temporary errors before escalating to analysis
# Errors marked as 'temporary' with count >= this value will be re-analyzed
TEMPORARY_THRESHOLD: int = 10


def triage(group: ErrorGroup, tracking: ErrorTracking | None) -> TriageResult:
    """
    Determine what action to take for an error group.

    :param group: ErrorGroup with error details and count
    :param tracking: ErrorTracking record if exists, None if new error
    :returns: TriageResult enum value indicating the recommended action
    """
    # New errors always need analysis
    if tracking is None:
        return TriageResult.ANALYZE_NEW

    # Skip accepted errors (known limitations)
    if tracking.disposition == Disposition.accepted:
        return TriageResult.SKIP

    # Temporary errors need sustained occurrence before escalating
    if tracking.disposition == Disposition.temporary:
        if group.count < TEMPORARY_THRESHOLD:
            return TriageResult.SKIP
        else:
            return TriageResult.ANALYZE_NEW

    # Resolved errors that recur indicate a regression
    if tracking.disposition == Disposition.resolved:
        return TriageResult.ANALYZE_REGRESSION

    # Actionable errors with existing issues should be updated
    if tracking.disposition == Disposition.actionable:
        return TriageResult.UPDATE_ISSUE

    # Default fallback for any unhandled cases
    return TriageResult.ANALYZE_NEW
