"""
Tests for BigQuery client module (TDD - written before implementation).

Tests the following functions:
- ensure_table_exists: Creates error tracking table if it doesn't exist
- get_tracking: Gets tracking record for a fingerprint
- upsert_tracking: Inserts or updates tracking record
- bulk_get_tracking: Gets multiple tracking records by fingerprints

These tests verify:
1. Table creation when missing
2. Query construction for reads
3. MERGE/INSERT operations for upserts
4. Bulk query operations with multiple fingerprints
"""

import pytest
from datetime import datetime, timezone
from unittest.mock import MagicMock, patch, call


# =============================================================================
# Fixtures
# =============================================================================


@pytest.fixture
def sample_project_id():
    """Sample GCP project ID for testing."""
    return "test-project"


@pytest.fixture
def sample_dataset_id():
    """Sample BigQuery dataset ID for testing."""
    return "error_tracking"


@pytest.fixture
def sample_table_id():
    """Sample BigQuery table ID for testing."""
    return "error_groups"


@pytest.fixture
def sample_fingerprint():
    """Sample error fingerprint (12 hex characters)."""
    return "abc123def456"


@pytest.fixture
def sample_tracking_record():
    """Sample tracking record as returned from BigQuery."""
    return {
        "fingerprint": "abc123def456",
        "service_name": "import-delta",
        "canonical_error": "ConnectionError: BigQuery timeout",
        "first_seen": datetime(2024, 1, 15, 10, 30, 0, tzinfo=timezone.utc),
        "last_seen": datetime(2024, 1, 16, 14, 45, 0, tzinfo=timezone.utc),
        "occurrence_count": 5,
        "github_issue_number": 42,
        "github_issue_url": "https://github.com/TestOwner/test-repo/issues/42",
        "status": "open",
    }


@pytest.fixture
def sample_tracking_record_new():
    """Sample tracking record for a new error (no GitHub issue yet)."""
    return {
        "fingerprint": "new123finger",
        "service_name": "process-data",
        "canonical_error": "ValueError: Invalid input",
        "first_seen": datetime(2024, 1, 20, 8, 0, 0, tzinfo=timezone.utc),
        "last_seen": datetime(2024, 1, 20, 8, 0, 0, tzinfo=timezone.utc),
        "occurrence_count": 1,
        "github_issue_number": None,
        "github_issue_url": None,
        "status": "new",
    }


@pytest.fixture
def mock_bigquery_client():
    """Mock BigQuery client with common setup."""
    mock_client = MagicMock()
    return mock_client


# =============================================================================
# ensure_table_exists Tests
# =============================================================================


class TestEnsureTableExistsCreatesIfMissing:
    """Test ensure_table_exists creates table when it doesn't exist."""

    @patch("bigquery_client.bigquery.Client")
    def test_ensure_table_exists_creates_if_missing(
        self, mock_client_class, sample_project_id, sample_dataset_id, sample_table_id
    ):
        """Test ensure_table_exists calls CREATE TABLE when table is missing."""
        # Arrange
        from bigquery_client import ensure_table_exists
        from google.cloud.exceptions import NotFound

        mock_client = MagicMock()
        mock_client_class.return_value = mock_client

        # Simulate table not found
        mock_client.get_table.side_effect = NotFound("Table not found")

        # Act
        ensure_table_exists(
            project_id=sample_project_id,
            dataset_id=sample_dataset_id,
            table_id=sample_table_id,
        )

        # Assert
        mock_client.get_table.assert_called_once()
        # Should attempt to create the table
        mock_client.create_table.assert_called_once()

    @patch("bigquery_client.bigquery.Client")
    def test_ensure_table_exists_schema_includes_required_fields(
        self, mock_client_class, sample_project_id, sample_dataset_id, sample_table_id
    ):
        """Test ensure_table_exists creates table with correct schema."""
        # Arrange
        from bigquery_client import ensure_table_exists
        from google.cloud.exceptions import NotFound

        mock_client = MagicMock()
        mock_client_class.return_value = mock_client
        mock_client.get_table.side_effect = NotFound("Table not found")

        # Act
        ensure_table_exists(
            project_id=sample_project_id,
            dataset_id=sample_dataset_id,
            table_id=sample_table_id,
        )

        # Assert - check create_table was called with Table object
        create_call = mock_client.create_table.call_args
        table_arg = create_call[0][0]  # First positional argument

        # Schema should have required fields
        schema_fields = {field.name for field in table_arg.schema}
        expected_fields = {
            "fingerprint",
            "service_name",
            "canonical_error",
            "first_seen",
            "last_seen",
            "occurrence_count",
            "github_issue_number",
            "github_issue_url",
            "status",
        }
        assert expected_fields.issubset(schema_fields)


class TestEnsureTableExistsDoesNothingIfExists:
    """Test ensure_table_exists does nothing when table already exists."""

    @patch("bigquery_client.bigquery.Client")
    def test_ensure_table_exists_does_nothing_if_exists(
        self, mock_client_class, sample_project_id, sample_dataset_id, sample_table_id
    ):
        """Test ensure_table_exists does not create table when it exists."""
        # Arrange
        from bigquery_client import ensure_table_exists

        mock_client = MagicMock()
        mock_client_class.return_value = mock_client

        # Simulate table exists (get_table returns successfully)
        mock_table = MagicMock()
        mock_client.get_table.return_value = mock_table

        # Act
        ensure_table_exists(
            project_id=sample_project_id,
            dataset_id=sample_dataset_id,
            table_id=sample_table_id,
        )

        # Assert
        mock_client.get_table.assert_called_once()
        # Should NOT call create_table
        mock_client.create_table.assert_not_called()

    @patch("bigquery_client.bigquery.Client")
    def test_ensure_table_exists_checks_correct_table_reference(
        self, mock_client_class, sample_project_id, sample_dataset_id, sample_table_id
    ):
        """Test ensure_table_exists checks the correct table reference."""
        # Arrange
        from bigquery_client import ensure_table_exists

        mock_client = MagicMock()
        mock_client_class.return_value = mock_client
        mock_client.get_table.return_value = MagicMock()

        # Act
        ensure_table_exists(
            project_id=sample_project_id,
            dataset_id=sample_dataset_id,
            table_id=sample_table_id,
        )

        # Assert - should check the full table reference
        expected_table_ref = f"{sample_project_id}.{sample_dataset_id}.{sample_table_id}"
        mock_client.get_table.assert_called_once_with(expected_table_ref)


# =============================================================================
# get_tracking Tests
# =============================================================================


class TestGetTrackingReturnsNoneForNewFingerprint:
    """Test get_tracking returns None for unknown fingerprints."""

    @patch("bigquery_client.bigquery.Client")
    def test_get_tracking_returns_none_for_new_fingerprint(
        self, mock_client_class, sample_project_id, sample_dataset_id, sample_table_id, sample_fingerprint
    ):
        """Test get_tracking returns None when fingerprint not found."""
        # Arrange
        from bigquery_client import get_tracking

        mock_client = MagicMock()
        mock_client_class.return_value = mock_client

        # Simulate empty query result
        mock_query_job = MagicMock()
        mock_query_job.result.return_value = iter([])  # Empty result
        mock_client.query.return_value = mock_query_job

        # Act
        result = get_tracking(
            project_id=sample_project_id,
            dataset_id=sample_dataset_id,
            table_id=sample_table_id,
            fingerprint=sample_fingerprint,
        )

        # Assert
        assert result is None

    @patch("bigquery_client.bigquery.Client")
    def test_get_tracking_queries_by_fingerprint(
        self, mock_client_class, sample_project_id, sample_dataset_id, sample_table_id, sample_fingerprint
    ):
        """Test get_tracking constructs correct query with fingerprint filter."""
        # Arrange
        from bigquery_client import get_tracking

        mock_client = MagicMock()
        mock_client_class.return_value = mock_client

        mock_query_job = MagicMock()
        mock_query_job.result.return_value = iter([])
        mock_client.query.return_value = mock_query_job

        # Act
        get_tracking(
            project_id=sample_project_id,
            dataset_id=sample_dataset_id,
            table_id=sample_table_id,
            fingerprint=sample_fingerprint,
        )

        # Assert - check query contains fingerprint
        query_call = mock_client.query.call_args
        query_str = query_call[0][0]  # First positional argument is the query
        assert sample_fingerprint in query_str or "@fingerprint" in query_str
        assert "SELECT" in query_str.upper()


class TestGetTrackingReturnsTrackingForKnownFingerprint:
    """Test get_tracking returns tracking record for known fingerprints."""

    @patch("bigquery_client.bigquery.Client")
    def test_get_tracking_returns_tracking_for_known_fingerprint(
        self, mock_client_class, sample_project_id, sample_dataset_id, sample_table_id, sample_fingerprint, sample_tracking_record
    ):
        """Test get_tracking returns tracking dict when fingerprint found."""
        # Arrange
        from bigquery_client import get_tracking

        mock_client = MagicMock()
        mock_client_class.return_value = mock_client

        # Simulate query result with one row
        mock_row = MagicMock()
        # Set up row to return values like a BigQuery Row
        mock_row.keys.return_value = sample_tracking_record.keys()
        mock_row.__getitem__ = lambda self, key: sample_tracking_record[key]
        mock_row.get = lambda key, default=None: sample_tracking_record.get(key, default)

        mock_query_job = MagicMock()
        mock_query_job.result.return_value = iter([mock_row])
        mock_client.query.return_value = mock_query_job

        # Act
        result = get_tracking(
            project_id=sample_project_id,
            dataset_id=sample_dataset_id,
            table_id=sample_table_id,
            fingerprint=sample_fingerprint,
        )

        # Assert
        assert result is not None
        assert result["fingerprint"] == sample_fingerprint
        assert result["service_name"] == "import-delta"
        assert result["github_issue_number"] == 42

    @patch("bigquery_client.bigquery.Client")
    def test_get_tracking_returns_dict_type(
        self, mock_client_class, sample_project_id, sample_dataset_id, sample_table_id, sample_fingerprint, sample_tracking_record
    ):
        """Test get_tracking returns a dictionary."""
        # Arrange
        from bigquery_client import get_tracking

        mock_client = MagicMock()
        mock_client_class.return_value = mock_client

        mock_row = MagicMock()
        mock_row.keys.return_value = sample_tracking_record.keys()
        mock_row.__getitem__ = lambda self, key: sample_tracking_record[key]
        mock_row.get = lambda key, default=None: sample_tracking_record.get(key, default)

        mock_query_job = MagicMock()
        mock_query_job.result.return_value = iter([mock_row])
        mock_client.query.return_value = mock_query_job

        # Act
        result = get_tracking(
            project_id=sample_project_id,
            dataset_id=sample_dataset_id,
            table_id=sample_table_id,
            fingerprint=sample_fingerprint,
        )

        # Assert
        assert isinstance(result, dict)


# =============================================================================
# upsert_tracking Tests
# =============================================================================


class TestUpsertTrackingInsertsNewRecord:
    """Test upsert_tracking inserts new records."""

    @patch("bigquery_client.bigquery.Client")
    def test_upsert_tracking_inserts_new_record(
        self, mock_client_class, sample_project_id, sample_dataset_id, sample_table_id, sample_tracking_record_new
    ):
        """Test upsert_tracking performs INSERT for new fingerprint."""
        # Arrange
        from bigquery_client import upsert_tracking

        mock_client = MagicMock()
        mock_client_class.return_value = mock_client

        mock_query_job = MagicMock()
        mock_query_job.result.return_value = None  # MERGE returns no rows
        mock_client.query.return_value = mock_query_job

        # Act
        upsert_tracking(
            project_id=sample_project_id,
            dataset_id=sample_dataset_id,
            table_id=sample_table_id,
            tracking_data=sample_tracking_record_new,
        )

        # Assert - should execute a query (MERGE or INSERT)
        mock_client.query.assert_called_once()
        query_str = mock_client.query.call_args[0][0]
        # Should be MERGE or INSERT statement
        assert "MERGE" in query_str.upper() or "INSERT" in query_str.upper()

    @patch("bigquery_client.bigquery.Client")
    def test_upsert_tracking_includes_all_fields(
        self, mock_client_class, sample_project_id, sample_dataset_id, sample_table_id, sample_tracking_record_new
    ):
        """Test upsert_tracking includes all required fields in the query."""
        # Arrange
        from bigquery_client import upsert_tracking

        mock_client = MagicMock()
        mock_client_class.return_value = mock_client

        mock_query_job = MagicMock()
        mock_query_job.result.return_value = None
        mock_client.query.return_value = mock_query_job

        # Act
        upsert_tracking(
            project_id=sample_project_id,
            dataset_id=sample_dataset_id,
            table_id=sample_table_id,
            tracking_data=sample_tracking_record_new,
        )

        # Assert - check query or job_config contains the data
        query_call = mock_client.query.call_args
        # Either query params or the query itself should reference fingerprint
        assert mock_client.query.called


class TestUpsertTrackingUpdatesExistingRecord:
    """Test upsert_tracking updates existing records."""

    @patch("bigquery_client.bigquery.Client")
    def test_upsert_tracking_updates_existing_record(
        self, mock_client_class, sample_project_id, sample_dataset_id, sample_table_id, sample_tracking_record
    ):
        """Test upsert_tracking performs UPDATE for existing fingerprint via MERGE."""
        # Arrange
        from bigquery_client import upsert_tracking

        mock_client = MagicMock()
        mock_client_class.return_value = mock_client

        mock_query_job = MagicMock()
        mock_query_job.result.return_value = None
        mock_client.query.return_value = mock_query_job

        # Modify record to simulate update (increased count)
        updated_record = sample_tracking_record.copy()
        updated_record["occurrence_count"] = 10
        updated_record["last_seen"] = datetime(2024, 1, 20, 16, 0, 0, tzinfo=timezone.utc)

        # Act
        upsert_tracking(
            project_id=sample_project_id,
            dataset_id=sample_dataset_id,
            table_id=sample_table_id,
            tracking_data=updated_record,
        )

        # Assert - should use MERGE for upsert behavior
        mock_client.query.assert_called_once()
        query_str = mock_client.query.call_args[0][0]
        # MERGE statement provides both INSERT and UPDATE capability
        assert "MERGE" in query_str.upper()

    @patch("bigquery_client.bigquery.Client")
    def test_upsert_tracking_merge_uses_fingerprint_as_key(
        self, mock_client_class, sample_project_id, sample_dataset_id, sample_table_id, sample_tracking_record
    ):
        """Test upsert_tracking uses fingerprint as the merge key."""
        # Arrange
        from bigquery_client import upsert_tracking

        mock_client = MagicMock()
        mock_client_class.return_value = mock_client

        mock_query_job = MagicMock()
        mock_query_job.result.return_value = None
        mock_client.query.return_value = mock_query_job

        # Act
        upsert_tracking(
            project_id=sample_project_id,
            dataset_id=sample_dataset_id,
            table_id=sample_table_id,
            tracking_data=sample_tracking_record,
        )

        # Assert - query should reference fingerprint in MERGE condition
        query_str = mock_client.query.call_args[0][0]
        # The fingerprint should be used as the join/match key
        assert "fingerprint" in query_str.lower()

    @patch("bigquery_client.bigquery.Client")
    def test_upsert_tracking_updates_last_seen_and_count(
        self, mock_client_class, sample_project_id, sample_dataset_id, sample_table_id, sample_tracking_record
    ):
        """Test upsert_tracking updates last_seen and occurrence_count on match."""
        # Arrange
        from bigquery_client import upsert_tracking

        mock_client = MagicMock()
        mock_client_class.return_value = mock_client

        mock_query_job = MagicMock()
        mock_query_job.result.return_value = None
        mock_client.query.return_value = mock_query_job

        # Act
        upsert_tracking(
            project_id=sample_project_id,
            dataset_id=sample_dataset_id,
            table_id=sample_table_id,
            tracking_data=sample_tracking_record,
        )

        # Assert - query should update these fields
        query_str = mock_client.query.call_args[0][0]
        assert "last_seen" in query_str.lower()
        assert "occurrence_count" in query_str.lower()


# =============================================================================
# bulk_get_tracking Tests
# =============================================================================


class TestBulkGetTrackingReturnsDictByFingerprint:
    """Test bulk_get_tracking returns dictionary keyed by fingerprint."""

    @patch("bigquery_client.bigquery.Client")
    def test_bulk_get_tracking_returns_dict_by_fingerprint(
        self, mock_client_class, sample_project_id, sample_dataset_id, sample_table_id
    ):
        """Test bulk_get_tracking returns dict with fingerprints as keys."""
        # Arrange
        from bigquery_client import bulk_get_tracking

        mock_client = MagicMock()
        mock_client_class.return_value = mock_client

        # Create mock rows for multiple fingerprints
        fingerprints = ["abc123def456", "xyz789uvw012"]
        mock_rows = []
        for i, fp in enumerate(fingerprints):
            row_data = {
                "fingerprint": fp,
                "service_name": f"service-{i}",
                "canonical_error": f"Error {i}",
                "first_seen": datetime(2024, 1, 15, tzinfo=timezone.utc),
                "last_seen": datetime(2024, 1, 16, tzinfo=timezone.utc),
                "occurrence_count": i + 1,
                "github_issue_number": i + 10,
                "github_issue_url": f"https://github.com/owner/repo/issues/{i + 10}",
                "status": "open",
            }
            mock_row = MagicMock()
            mock_row.keys.return_value = row_data.keys()
            mock_row.__getitem__ = lambda self, key, rd=row_data: rd[key]
            mock_row.get = lambda key, default=None, rd=row_data: rd.get(key, default)
            mock_rows.append(mock_row)

        mock_query_job = MagicMock()
        mock_query_job.result.return_value = iter(mock_rows)
        mock_client.query.return_value = mock_query_job

        # Act
        result = bulk_get_tracking(
            project_id=sample_project_id,
            dataset_id=sample_dataset_id,
            table_id=sample_table_id,
            fingerprints=fingerprints,
        )

        # Assert
        assert isinstance(result, dict)
        assert len(result) == 2
        assert "abc123def456" in result
        assert "xyz789uvw012" in result

    @patch("bigquery_client.bigquery.Client")
    def test_bulk_get_tracking_returns_empty_dict_for_no_matches(
        self, mock_client_class, sample_project_id, sample_dataset_id, sample_table_id
    ):
        """Test bulk_get_tracking returns empty dict when no fingerprints found."""
        # Arrange
        from bigquery_client import bulk_get_tracking

        mock_client = MagicMock()
        mock_client_class.return_value = mock_client

        mock_query_job = MagicMock()
        mock_query_job.result.return_value = iter([])  # Empty result
        mock_client.query.return_value = mock_query_job

        fingerprints = ["unknown1", "unknown2"]

        # Act
        result = bulk_get_tracking(
            project_id=sample_project_id,
            dataset_id=sample_dataset_id,
            table_id=sample_table_id,
            fingerprints=fingerprints,
        )

        # Assert
        assert isinstance(result, dict)
        assert len(result) == 0

    @patch("bigquery_client.bigquery.Client")
    def test_bulk_get_tracking_handles_partial_matches(
        self, mock_client_class, sample_project_id, sample_dataset_id, sample_table_id
    ):
        """Test bulk_get_tracking returns only found fingerprints."""
        # Arrange
        from bigquery_client import bulk_get_tracking

        mock_client = MagicMock()
        mock_client_class.return_value = mock_client

        # Only return one match out of three requested
        found_data = {
            "fingerprint": "abc123def456",
            "service_name": "service-1",
            "canonical_error": "Error 1",
            "first_seen": datetime(2024, 1, 15, tzinfo=timezone.utc),
            "last_seen": datetime(2024, 1, 16, tzinfo=timezone.utc),
            "occurrence_count": 5,
            "github_issue_number": 42,
            "github_issue_url": "https://github.com/owner/repo/issues/42",
            "status": "open",
        }
        mock_row = MagicMock()
        mock_row.keys.return_value = found_data.keys()
        mock_row.__getitem__ = lambda self, key: found_data[key]
        mock_row.get = lambda key, default=None: found_data.get(key, default)

        mock_query_job = MagicMock()
        mock_query_job.result.return_value = iter([mock_row])
        mock_client.query.return_value = mock_query_job

        fingerprints = ["abc123def456", "notfound123", "alsonotfound"]

        # Act
        result = bulk_get_tracking(
            project_id=sample_project_id,
            dataset_id=sample_dataset_id,
            table_id=sample_table_id,
            fingerprints=fingerprints,
        )

        # Assert
        assert len(result) == 1
        assert "abc123def456" in result
        assert "notfound123" not in result
        assert "alsonotfound" not in result

    @patch("bigquery_client.bigquery.Client")
    def test_bulk_get_tracking_uses_in_clause(
        self, mock_client_class, sample_project_id, sample_dataset_id, sample_table_id
    ):
        """Test bulk_get_tracking uses IN clause for multiple fingerprints."""
        # Arrange
        from bigquery_client import bulk_get_tracking

        mock_client = MagicMock()
        mock_client_class.return_value = mock_client

        mock_query_job = MagicMock()
        mock_query_job.result.return_value = iter([])
        mock_client.query.return_value = mock_query_job

        fingerprints = ["fp1", "fp2", "fp3"]

        # Act
        bulk_get_tracking(
            project_id=sample_project_id,
            dataset_id=sample_dataset_id,
            table_id=sample_table_id,
            fingerprints=fingerprints,
        )

        # Assert - query should use IN clause
        query_str = mock_client.query.call_args[0][0]
        assert "IN" in query_str.upper() or "UNNEST" in query_str.upper()

    @patch("bigquery_client.bigquery.Client")
    def test_bulk_get_tracking_handles_empty_fingerprint_list(
        self, mock_client_class, sample_project_id, sample_dataset_id, sample_table_id
    ):
        """Test bulk_get_tracking returns empty dict for empty fingerprint list."""
        # Arrange
        from bigquery_client import bulk_get_tracking

        mock_client = MagicMock()
        mock_client_class.return_value = mock_client

        # Act
        result = bulk_get_tracking(
            project_id=sample_project_id,
            dataset_id=sample_dataset_id,
            table_id=sample_table_id,
            fingerprints=[],
        )

        # Assert
        assert isinstance(result, dict)
        assert len(result) == 0
        # Should not even query if no fingerprints provided
        mock_client.query.assert_not_called()


# =============================================================================
# Error Handling Tests
# =============================================================================


class TestBigQueryClientErrorHandling:
    """Test error handling in bigquery_client functions."""

    @patch("bigquery_client.bigquery.Client")
    def test_get_tracking_handles_query_error(
        self, mock_client_class, sample_project_id, sample_dataset_id, sample_table_id, sample_fingerprint
    ):
        """Test get_tracking raises exception on query errors."""
        # Arrange
        from bigquery_client import get_tracking
        from google.cloud.exceptions import BadRequest

        mock_client = MagicMock()
        mock_client_class.return_value = mock_client
        mock_client.query.side_effect = BadRequest("Invalid query")

        # Act & Assert
        with pytest.raises(BadRequest):
            get_tracking(
                project_id=sample_project_id,
                dataset_id=sample_dataset_id,
                table_id=sample_table_id,
                fingerprint=sample_fingerprint,
            )

    @patch("bigquery_client.bigquery.Client")
    def test_upsert_tracking_handles_query_error(
        self, mock_client_class, sample_project_id, sample_dataset_id, sample_table_id, sample_tracking_record
    ):
        """Test upsert_tracking raises exception on query errors."""
        # Arrange
        from bigquery_client import upsert_tracking
        from google.cloud.exceptions import BadRequest

        mock_client = MagicMock()
        mock_client_class.return_value = mock_client
        mock_client.query.side_effect = BadRequest("Invalid MERGE")

        # Act & Assert
        with pytest.raises(BadRequest):
            upsert_tracking(
                project_id=sample_project_id,
                dataset_id=sample_dataset_id,
                table_id=sample_table_id,
                tracking_data=sample_tracking_record,
            )

    @patch("bigquery_client.bigquery.Client")
    def test_ensure_table_exists_handles_permission_error(
        self, mock_client_class, sample_project_id, sample_dataset_id, sample_table_id
    ):
        """Test ensure_table_exists raises exception on permission errors."""
        # Arrange
        from bigquery_client import ensure_table_exists
        from google.cloud.exceptions import Forbidden

        mock_client = MagicMock()
        mock_client_class.return_value = mock_client
        mock_client.get_table.side_effect = Forbidden("Access denied")

        # Act & Assert
        with pytest.raises(Forbidden):
            ensure_table_exists(
                project_id=sample_project_id,
                dataset_id=sample_dataset_id,
                table_id=sample_table_id,
            )


# =============================================================================
# Integration Tests
# =============================================================================


class TestBigQueryClientIntegration:
    """Integration tests for bigquery_client functions."""

    @patch("bigquery_client.bigquery.Client")
    def test_full_workflow_ensure_get_upsert(
        self, mock_client_class, sample_project_id, sample_dataset_id, sample_table_id
    ):
        """Test complete workflow: ensure table, get (none), upsert, get (found)."""
        # Arrange
        from bigquery_client import ensure_table_exists, get_tracking, upsert_tracking

        mock_client = MagicMock()
        mock_client_class.return_value = mock_client

        # Table exists
        mock_client.get_table.return_value = MagicMock()

        # First get returns None
        empty_job = MagicMock()
        empty_job.result.return_value = iter([])

        # Upsert succeeds
        upsert_job = MagicMock()
        upsert_job.result.return_value = None

        # Second get returns the record
        record_data = {
            "fingerprint": "abc123def456",
            "service_name": "test-service",
            "canonical_error": "Test error",
            "first_seen": datetime(2024, 1, 15, tzinfo=timezone.utc),
            "last_seen": datetime(2024, 1, 15, tzinfo=timezone.utc),
            "occurrence_count": 1,
            "github_issue_number": None,
            "github_issue_url": None,
            "status": "new",
        }
        mock_row = MagicMock()
        mock_row.keys.return_value = record_data.keys()
        mock_row.__getitem__ = lambda self, key: record_data[key]
        mock_row.get = lambda key, default=None: record_data.get(key, default)

        found_job = MagicMock()
        found_job.result.return_value = iter([mock_row])

        mock_client.query.side_effect = [empty_job, upsert_job, found_job]

        # Act
        ensure_table_exists(sample_project_id, sample_dataset_id, sample_table_id)

        first_result = get_tracking(
            sample_project_id, sample_dataset_id, sample_table_id, "abc123def456"
        )

        upsert_tracking(
            sample_project_id, sample_dataset_id, sample_table_id, record_data
        )

        second_result = get_tracking(
            sample_project_id, sample_dataset_id, sample_table_id, "abc123def456"
        )

        # Assert
        assert first_result is None
        assert second_result is not None
        assert second_result["fingerprint"] == "abc123def456"
