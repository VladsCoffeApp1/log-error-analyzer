#!/usr/bin/env python3
# /// script
# requires-python = "==3.12.9"
# dependencies = []
# ///

"""
SPDX-License-Identifier: LicenseRef-NonCommercial-Only
2025 github.com/defmon3 - Non-commercial use only. Commercial use requires permission.
Format docstrings according to PEP 287
File: config.py
uv add pydantic pydantic-settings pydantic[email] google-cloud-secret-manager --no-cache-dir
"""

from typing import Optional

from google.cloud import secretmanager
from loguru import logger as log
from pydantic import EmailStr, Field, model_validator
from pydantic_settings import BaseSettings


def _get_secret_from_secret_manager(project_id: str, secret_id: str) -> Optional[str]:
    """
    Fetch a secret from Google Cloud Secret Manager.

    :param project_id: Google Cloud project ID
    :param secret_id: The ID of the secret to fetch
    :returns: Secret value string if found, None otherwise
    """
    try:
        client = secretmanager.SecretManagerServiceClient()
        secret_name = f"projects/{project_id}/secrets/{secret_id}/versions/latest"
        log.info(f"Fetching {secret_id} from Secret Manager...")
        response = client.access_secret_version(name=secret_name)
        return response.payload.data.decode("UTF-8")
    except Exception as e:
        log.debug(f"Could not fetch {secret_id} from Secret Manager: {e}")
        return None


class Settings(BaseSettings):
    """
    Configuration settings for the log-error-analyzer function.

    Loads environment variables from `project.env` file for local development.
    In production (Cloud Run), sensitive values like GITHUB_TOKEN can be fetched
    from Google Cloud Secret Manager.
    """

    # Required fields
    service_name: str = Field(..., alias="SERVICE_NAME")
    project_id: str = Field(..., alias="PROJECT_ID")
    region: str = Field(..., alias="REGION")
    timeout: int = Field(..., alias="TIMEOUT")
    runtime_service_account_email: EmailStr = Field(..., alias="RUNTIME_SERVICE_ACCOUNT_EMAIL")

    # Fields with defaults
    runtime: str = Field(default="python312", alias="RUNTIME")
    discord_hook_url: str = Field(default="", alias="DISCORD_HOOK_URL")
    log_lookback_hours: int = Field(default=24, alias="LOG_LOOKBACK_HOURS")
    log_severity_min: str = Field(default="ERROR", alias="LOG_SEVERITY_MIN")
    gemini_model: str = Field(default="gemini-2.5-flash", alias="GEMINI_MODEL")

    # GitHub settings
    github_token: Optional[str] = Field(default=None, alias="GITHUB_TOKEN")
    github_repo_owner: str = Field(default="VladsCoffeApp1", alias="GITHUB_REPO_OWNER")
    github_repo_name: str = Field(default="log-error-analyzer", alias="GITHUB_REPO_NAME")

    # Gemini API key (for direct API access instead of Vertex AI)
    gemini_api_key: Optional[str] = Field(default=None, alias="GEMINI_API_KEY")

    # BigQuery settings
    bigquery_dataset: str = Field(default="error_tracking", alias="BIGQUERY_DATASET")
    bigquery_error_table: str = Field(default="error_tracking", alias="BIGQUERY_ERROR_TABLE")

    # Codebase settings (for fetching source code context)
    codebase_repo_owner: str = Field(default="Defmon3", alias="CODEBASE_REPO_OWNER")
    codebase_repo_name: str = Field(default="cloud-functions-meta", alias="CODEBASE_REPO_NAME")

    @model_validator(mode="after")
    def fetch_secrets_from_secret_manager(self) -> "Settings":
        """
        Fetch secrets from Secret Manager if not provided in environment.

        This validator attempts to fetch secrets from Secret Manager
        if they were not provided via environment variables.
        Secrets fetched: GITHUB_TOKEN, GEMINI_API_KEY.

        :returns: Settings instance with secrets populated
        """
        if not self.github_token:
            secret_value = _get_secret_from_secret_manager(self.project_id, "GITHUB_TOKEN")
            if secret_value:
                object.__setattr__(self, "github_token", secret_value)

        if not self.gemini_api_key:
            secret_value = _get_secret_from_secret_manager(self.project_id, "GEMINI_API_KEY")
            if secret_value:
                object.__setattr__(self, "gemini_api_key", secret_value)

        return self

    model_config = {
        "env_file": "project.env",
        "case_sensitive": False,
        "extra": "allow",
    }
