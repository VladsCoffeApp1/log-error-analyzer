"""
BigQuery client module for error tracking table operations.

Provides functions for:
- Ensuring the error tracking table exists
- Getting tracking records by fingerprint
- Upserting tracking records (MERGE pattern)
- Bulk retrieval of tracking records by multiple fingerprints
"""

from datetime import datetime
from typing import Any

from google.cloud import bigquery
from google.cloud.exceptions import NotFound
from loguru import logger as log


# Schema definition for the error tracking table
ERROR_TRACKING_SCHEMA = [
    bigquery.SchemaField("fingerprint", "STRING", mode="REQUIRED"),
    bigquery.SchemaField("service_name", "STRING", mode="REQUIRED"),
    bigquery.SchemaField("canonical_error", "STRING", mode="REQUIRED"),
    bigquery.SchemaField("first_seen", "TIMESTAMP", mode="REQUIRED"),
    bigquery.SchemaField("last_seen", "TIMESTAMP", mode="REQUIRED"),
    bigquery.SchemaField("occurrence_count", "INTEGER", mode="REQUIRED"),
    bigquery.SchemaField("github_issue_number", "INTEGER", mode="NULLABLE"),
    bigquery.SchemaField("github_issue_url", "STRING", mode="NULLABLE"),
    bigquery.SchemaField("status", "STRING", mode="REQUIRED"),
]


def ensure_table_exists(project_id: str, dataset_id: str, table_id: str) -> None:
    """
    Ensure the error tracking table exists, creating it if necessary.

    :param project_id: GCP project ID
    :param dataset_id: BigQuery dataset ID
    :param table_id: BigQuery table ID
    :raises google.cloud.exceptions.Forbidden: If access is denied
    """
    client = bigquery.Client()
    table_ref = f"{project_id}.{dataset_id}.{table_id}"

    try:
        client.get_table(table_ref)
        log.debug(f"Table {table_ref} already exists")
    except NotFound:
        log.info(f"Table {table_ref} not found, creating...")
        table = bigquery.Table(table_ref, schema=ERROR_TRACKING_SCHEMA)
        client.create_table(table)
        log.info(f"Created table {table_ref}")


def get_tracking(
    project_id: str,
    dataset_id: str,
    table_id: str,
    fingerprint: str,
) -> dict[str, Any] | None:
    """
    Get tracking record for a specific fingerprint.

    :param project_id: GCP project ID
    :param dataset_id: BigQuery dataset ID
    :param table_id: BigQuery table ID
    :param fingerprint: Error fingerprint (12 hex characters)
    :returns: Tracking record dict if found, None otherwise
    :raises google.cloud.exceptions.BadRequest: If query is invalid
    """
    client = bigquery.Client()
    table_ref = f"{project_id}.{dataset_id}.{table_id}"

    query = f"""
        SELECT *
        FROM `{table_ref}`
        WHERE fingerprint = '{fingerprint}'
        LIMIT 1
    """

    log.debug(f"Querying tracking record for fingerprint: {fingerprint}")
    query_job = client.query(query)
    results = query_job.result()

    for row in results:
        return {key: row[key] for key in row.keys()}

    return None


def upsert_tracking(
    project_id: str,
    dataset_id: str,
    table_id: str,
    tracking_data: dict[str, Any],
) -> None:
    """
    Insert or update a tracking record using MERGE statement.

    On match (fingerprint exists): Updates last_seen and occurrence_count.
    On no match: Inserts all fields.

    :param project_id: GCP project ID
    :param dataset_id: BigQuery dataset ID
    :param table_id: BigQuery table ID
    :param tracking_data: Tracking record data containing all required fields
    :raises google.cloud.exceptions.BadRequest: If query is invalid
    """
    client = bigquery.Client()
    table_ref = f"{project_id}.{dataset_id}.{table_id}"

    # Format datetime values for SQL
    first_seen = _format_timestamp(tracking_data["first_seen"])
    last_seen = _format_timestamp(tracking_data["last_seen"])

    # Handle nullable fields
    github_issue_number = tracking_data.get("github_issue_number")
    github_issue_url = tracking_data.get("github_issue_url")

    github_issue_number_sql = "NULL" if github_issue_number is None else str(github_issue_number)
    github_issue_url_sql = "NULL" if github_issue_url is None else f"'{github_issue_url}'"

    query = f"""
        MERGE `{table_ref}` AS target
        USING (
            SELECT
                '{tracking_data["fingerprint"]}' AS fingerprint,
                '{tracking_data["service_name"]}' AS service_name,
                '{_escape_sql(tracking_data["canonical_error"])}' AS canonical_error,
                TIMESTAMP('{first_seen}') AS first_seen,
                TIMESTAMP('{last_seen}') AS last_seen,
                {tracking_data["occurrence_count"]} AS occurrence_count,
                {github_issue_number_sql} AS github_issue_number,
                {github_issue_url_sql} AS github_issue_url,
                '{tracking_data["status"]}' AS status
        ) AS source
        ON target.fingerprint = source.fingerprint
        WHEN MATCHED THEN
            UPDATE SET
                last_seen = source.last_seen,
                occurrence_count = source.occurrence_count,
                github_issue_number = source.github_issue_number,
                github_issue_url = source.github_issue_url,
                status = source.status
        WHEN NOT MATCHED THEN
            INSERT (fingerprint, service_name, canonical_error, first_seen, last_seen, occurrence_count, github_issue_number, github_issue_url, status)
            VALUES (source.fingerprint, source.service_name, source.canonical_error, source.first_seen, source.last_seen, source.occurrence_count, source.github_issue_number, source.github_issue_url, source.status)
    """

    log.debug(f"Upserting tracking record for fingerprint: {tracking_data['fingerprint']}")
    query_job = client.query(query)
    query_job.result()
    log.debug(f"Upserted tracking record for fingerprint: {tracking_data['fingerprint']}")


def bulk_get_tracking(
    project_id: str,
    dataset_id: str,
    table_id: str,
    fingerprints: list[str],
) -> dict[str, dict[str, Any]]:
    """
    Get tracking records for multiple fingerprints in a single query.

    :param project_id: GCP project ID
    :param dataset_id: BigQuery dataset ID
    :param table_id: BigQuery table ID
    :param fingerprints: List of error fingerprints to look up
    :returns: Dict mapping fingerprint to tracking record (only found records)
    :raises google.cloud.exceptions.BadRequest: If query is invalid
    """
    if not fingerprints:
        return {}

    client = bigquery.Client()
    table_ref = f"{project_id}.{dataset_id}.{table_id}"

    # Build IN clause with quoted fingerprints
    fingerprints_quoted = ", ".join(f"'{fp}'" for fp in fingerprints)

    query = f"""
        SELECT *
        FROM `{table_ref}`
        WHERE fingerprint IN ({fingerprints_quoted})
    """

    log.debug(f"Bulk querying {len(fingerprints)} fingerprints")
    query_job = client.query(query)
    results = query_job.result()

    tracking_dict = {}
    for row in results:
        record = {key: row[key] for key in row.keys()}
        tracking_dict[record["fingerprint"]] = record

    log.debug(f"Found {len(tracking_dict)} tracking records")
    return tracking_dict


def _format_timestamp(dt: datetime) -> str:
    """
    Format datetime for BigQuery TIMESTAMP.

    :param dt: Datetime object (with or without timezone)
    :returns: ISO format string suitable for BigQuery
    """
    return dt.strftime("%Y-%m-%d %H:%M:%S")


def _escape_sql(value: str) -> str:
    """
    Escape single quotes in SQL string values.

    :param value: String value to escape
    :returns: Escaped string safe for SQL queries
    """
    return value.replace("'", "''")
