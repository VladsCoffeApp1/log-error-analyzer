"""
Pydantic data models for log error analysis.

This module defines the core data models used throughout the log-error-analyzer:
- LogEntry: Represents a single Cloud Logging entry
- ErrorGroupKey: Hashable key for grouping similar errors
- ErrorGroup: Collection of similar errors with metadata
- GeminiIssueAnalysis: Structured output from Gemini AI analysis
- Disposition: Enum for error disposition states (v2)
- TriageResult: Enum for triage decision outcomes (v2)
- ErrorTracking: Full error tracking with disposition and GitHub integration (v2)
"""

from datetime import datetime
from enum import Enum
from typing import Literal, Optional

from pydantic import BaseModel, Field, field_validator, computed_field


class Disposition(str, Enum):
    """
    Disposition states for error tracking.

    :cvar actionable: Error requires action/investigation
    :cvar accepted: Error is acknowledged and accepted (known limitation)
    :cvar temporary: Error is transient and expected to resolve
    :cvar resolved: Error has been fixed
    """

    actionable = "actionable"
    accepted = "accepted"
    temporary = "temporary"
    resolved = "resolved"


class TriageResult(str, Enum):
    """
    Triage decision outcomes for error analysis.

    :cvar SKIP: Skip analysis (e.g., error is resolved or accepted)
    :cvar ANALYZE_NEW: Analyze as a new error pattern
    :cvar ANALYZE_REGRESSION: Analyze as a regression of a previously resolved error
    :cvar UPDATE_ISSUE: Update existing GitHub issue with new occurrence data
    """

    SKIP = "SKIP"
    ANALYZE_NEW = "ANALYZE_NEW"
    ANALYZE_REGRESSION = "ANALYZE_REGRESSION"
    UPDATE_ISSUE = "UPDATE_ISSUE"


class LogEntry(BaseModel):
    """
    Represents a single log entry from Cloud Logging.

    :param timestamp: When the log entry was recorded
    :param severity: Log level (ERROR, WARNING, INFO, etc.)
    :param message: The log message content
    :param resource_type: Type of resource that generated the log
    :param resource_name: Name of the resource
    :param trace_id: Optional trace ID for distributed tracing
    :param insert_id: Unique identifier for the log entry
    :param labels: Key-value metadata labels
    """

    timestamp: datetime
    severity: str
    message: str
    resource_type: str
    resource_name: str
    trace_id: Optional[str] = None
    insert_id: str
    labels: dict[str, str] = Field(default_factory=dict)

    @computed_field
    @property
    def service_name(self) -> str:
        """
        Returns the service name from labels or falls back to resource_name.

        :returns: The function_name label if present, otherwise resource_name
        """
        return self.labels.get("function_name", self.resource_name)


class ErrorGroupKey(BaseModel):
    """
    Hashable key for grouping similar errors together.

    This model is frozen (immutable) to enable use as dictionary keys and in sets.

    :param service_name: Name of the service/function that produced the error
    :param canonical_error: Normalized error message for grouping
    """

    model_config = {"frozen": True}

    service_name: str
    canonical_error: str


class ErrorGroup(BaseModel):
    """
    A group of similar errors with aggregated metadata.

    :param key: The ErrorGroupKey identifying this group
    :param fingerprint: 12-character hex fingerprint for the error group
    :param count: Number of occurrences (must be >= 1)
    :param first_seen: Timestamp of the first occurrence
    :param last_seen: Timestamp of the most recent occurrence
    :param sample_messages: Up to 5 sample error messages
    :param sample_stack_traces: Up to 3 sample stack traces
    """

    key: ErrorGroupKey
    fingerprint: str
    count: int = Field(ge=1)
    first_seen: datetime
    last_seen: datetime
    sample_messages: list[str] = Field(default_factory=list, max_length=5)
    sample_stack_traces: list[str] = Field(default_factory=list, max_length=3)

    @field_validator("fingerprint")
    @classmethod
    def validate_fingerprint(cls, v: str) -> str:
        """
        Validate that fingerprint is exactly 12 hex characters.

        :param v: The fingerprint value to validate
        :returns: The validated fingerprint
        :raises ValueError: If fingerprint is not 12 hex characters
        """
        if len(v) != 12:
            raise ValueError("fingerprint must be exactly 12 characters")
        # Check if all characters are valid hex (case-insensitive)
        try:
            int(v, 16)
        except ValueError:
            raise ValueError("fingerprint must contain only hex characters")
        return v


class GeminiIssueAnalysis(BaseModel):
    """
    Structured analysis output from Gemini AI.

    :param title: Short descriptive title for the issue
    :param summary: Brief summary of the problem
    :param root_cause: Analysis of the underlying cause
    :param suggested_fix: Recommended remediation steps
    :param test_suggestions: Ideas for testing the fix
    :param severity: Issue severity level
    :param probable_cause_type: Category of the cause (code, infrastructure, etc.)
    :param should_open_issue: Whether to create a new GitHub issue
    :param should_append_comment: Whether to add a comment to existing issue
    :param should_attempt_pr: Whether to attempt automated PR (v1: always False)
    :param disposition: Suggested disposition for the error (v2)
    :param disposition_reason: Reason for the suggested disposition (v2)
    :param likely_already_fixed: Whether this error appears to be already fixed (v2)
    :param related_files: List of files likely related to this error (v2)
    """

    title: str
    summary: str
    root_cause: str
    suggested_fix: str
    test_suggestions: str
    severity: Literal["critical", "high", "medium", "low"]
    probable_cause_type: str
    should_open_issue: bool
    should_append_comment: bool
    should_attempt_pr: bool = False
    # v2 fields
    disposition: str | None = None
    disposition_reason: str | None = None
    likely_already_fixed: bool = False
    related_files: list[str] = Field(default_factory=list)


class ErrorTracking(BaseModel):
    """
    Full error tracking model with disposition and GitHub integration.

    This model tracks error patterns across time, including their disposition
    status and any linked GitHub issues.

    :param fingerprint: Unique fingerprint identifying this error pattern
    :param service_name: Name of the service/function that produced the error
    :param canonical_message: Normalized/canonical form of the error message
    :param first_seen: When this error was first observed
    :param last_seen: When this error was most recently observed
    :param total_count: Total number of occurrences
    :param disposition: Current disposition status of the error
    :param disposition_reason: Reason for the current disposition
    :param disposition_set_by: Who/what set the disposition
    :param disposition_set_at: When the disposition was set
    :param github_issue_number: Linked GitHub issue number
    :param github_issue_state: State of the linked GitHub issue
    :param last_analysis_at: When the error was last analyzed
    :param last_analysis_summary: Summary of the last analysis
    :param created_at: When this tracking record was created
    :param updated_at: When this tracking record was last updated
    """

    fingerprint: str
    service_name: str
    canonical_message: str = ""
    first_seen: datetime | None = None
    last_seen: datetime | None = None
    total_count: int = 0
    disposition: Disposition
    disposition_reason: str | None = None
    disposition_set_by: str | None = None
    disposition_set_at: datetime | None = None
    github_issue_number: int | None = None
    github_issue_state: str | None = None
    last_analysis_at: datetime | None = None
    last_analysis_summary: str | None = None
    created_at: datetime | None = None
    updated_at: datetime | None = None
