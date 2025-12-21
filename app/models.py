"""
Pydantic data models for log error analysis.

This module defines the core data models used throughout the log-error-analyzer:
- LogEntry: Represents a single Cloud Logging entry
- ErrorGroupKey: Hashable key for grouping similar errors
- ErrorGroup: Collection of similar errors with metadata
- GeminiIssueAnalysis: Structured output from Gemini AI analysis
"""

from datetime import datetime
from typing import Literal, Optional

from pydantic import BaseModel, Field, field_validator, computed_field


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
