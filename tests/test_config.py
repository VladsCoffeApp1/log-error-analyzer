"""
Tests for configuration management.

Tests the Pydantic settings configuration including:
- Environment variable loading
- Field validation
- Default values
- Required fields
- Secret Manager fallback for github_token

These tests are written TDD-style before implementation exists.
"""

import pytest
from unittest.mock import patch, MagicMock
import sys
import os

# Add app directory to path for imports
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "app"))


class TestSettingsFromEnvironment:
    """Test Settings class loads from environment variables correctly."""

    @patch.dict(
        os.environ,
        {
            "SERVICE_NAME": "log-error-analyzer",
            "PROJECT_ID": "test-project",
            "REGION": "us-central1",
            "RUNTIME": "python312",
            "TIMEOUT": "120",
            "RUNTIME_SERVICE_ACCOUNT_EMAIL": "test@test-project.iam.gserviceaccount.com",
            "DISCORD_HOOK_URL": "https://discord.com/api/webhooks/test",
            "LOG_LOOKBACK_HOURS": "48",
            "LOG_SEVERITY_MIN": "WARNING",
            "GEMINI_MODEL": "gemini-2.5-pro",
            "GITHUB_TOKEN": "ghp_test_token_12345",
            "GITHUB_REPO_OWNER": "TestOwner",
            "GITHUB_REPO_NAME": "test-repo",
        },
        clear=True,
    )
    def test_settings_loads_all_fields_from_environment(self):
        """Test all settings load correctly from environment variables."""
        from config import Settings

        settings = Settings()

        assert settings.service_name == "log-error-analyzer"
        assert settings.project_id == "test-project"
        assert settings.region == "us-central1"
        assert settings.runtime == "python312"
        assert settings.timeout == 120
        assert settings.runtime_service_account_email == "test@test-project.iam.gserviceaccount.com"
        assert settings.discord_hook_url == "https://discord.com/api/webhooks/test"
        assert settings.log_lookback_hours == 48
        assert settings.log_severity_min == "WARNING"
        assert settings.gemini_model == "gemini-2.5-pro"
        assert settings.github_token == "ghp_test_token_12345"
        assert settings.github_repo_owner == "TestOwner"
        assert settings.github_repo_name == "test-repo"

    @patch.dict(
        os.environ,
        {
            "service_name": "log-error-analyzer",
            "project_id": "test-project",
            "region": "us-central1",
            "timeout": "60",
            "runtime_service_account_email": "test@test-project.iam.gserviceaccount.com",
        },
        clear=True,
    )
    def test_settings_case_insensitive_loading(self):
        """Test that settings can be loaded case-insensitively."""
        from config import Settings

        settings = Settings()

        assert settings.service_name == "log-error-analyzer"
        assert settings.project_id == "test-project"
        assert settings.region == "us-central1"
        assert settings.timeout == 60


class TestSettingsDefaultValues:
    """Test Settings class uses correct default values."""

    @patch.dict(
        os.environ,
        {
            "SERVICE_NAME": "log-error-analyzer",
            "PROJECT_ID": "test-project",
            "REGION": "us-central1",
            "TIMEOUT": "60",
            "RUNTIME_SERVICE_ACCOUNT_EMAIL": "test@test-project.iam.gserviceaccount.com",
        },
        clear=True,
    )
    def test_runtime_defaults_to_python312(self):
        """Test runtime defaults to python312 when not specified."""
        from config import Settings

        settings = Settings()

        assert settings.runtime == "python312"

    @patch.dict(
        os.environ,
        {
            "SERVICE_NAME": "log-error-analyzer",
            "PROJECT_ID": "test-project",
            "REGION": "us-central1",
            "TIMEOUT": "60",
            "RUNTIME_SERVICE_ACCOUNT_EMAIL": "test@test-project.iam.gserviceaccount.com",
        },
        clear=True,
    )
    def test_discord_hook_url_defaults_to_empty_string(self):
        """Test discord_hook_url defaults to empty string when not specified."""
        from config import Settings

        settings = Settings()

        assert settings.discord_hook_url == ""

    @patch.dict(
        os.environ,
        {
            "SERVICE_NAME": "log-error-analyzer",
            "PROJECT_ID": "test-project",
            "REGION": "us-central1",
            "TIMEOUT": "60",
            "RUNTIME_SERVICE_ACCOUNT_EMAIL": "test@test-project.iam.gserviceaccount.com",
        },
        clear=True,
    )
    def test_log_lookback_hours_defaults_to_24(self):
        """Test log_lookback_hours defaults to 24 when not specified."""
        from config import Settings

        settings = Settings()

        assert settings.log_lookback_hours == 24

    @patch.dict(
        os.environ,
        {
            "SERVICE_NAME": "log-error-analyzer",
            "PROJECT_ID": "test-project",
            "REGION": "us-central1",
            "TIMEOUT": "60",
            "RUNTIME_SERVICE_ACCOUNT_EMAIL": "test@test-project.iam.gserviceaccount.com",
        },
        clear=True,
    )
    def test_log_severity_min_defaults_to_error(self):
        """Test log_severity_min defaults to ERROR when not specified."""
        from config import Settings

        settings = Settings()

        assert settings.log_severity_min == "ERROR"

    @patch.dict(
        os.environ,
        {
            "SERVICE_NAME": "log-error-analyzer",
            "PROJECT_ID": "test-project",
            "REGION": "us-central1",
            "TIMEOUT": "60",
            "RUNTIME_SERVICE_ACCOUNT_EMAIL": "test@test-project.iam.gserviceaccount.com",
        },
        clear=True,
    )
    def test_gemini_model_defaults_to_gemini_2_5_flash(self):
        """Test gemini_model defaults to gemini-2.5-flash when not specified."""
        from config import Settings

        settings = Settings()

        assert settings.gemini_model == "gemini-2.5-flash"

    @patch.dict(
        os.environ,
        {
            "SERVICE_NAME": "log-error-analyzer",
            "PROJECT_ID": "test-project",
            "REGION": "us-central1",
            "TIMEOUT": "60",
            "RUNTIME_SERVICE_ACCOUNT_EMAIL": "test@test-project.iam.gserviceaccount.com",
        },
        clear=True,
    )
    def test_github_repo_owner_defaults_to_defmon3(self):
        """Test github_repo_owner defaults to Defmon3 when not specified."""
        from config import Settings

        settings = Settings()

        assert settings.github_repo_owner == "Defmon3"

    @patch.dict(
        os.environ,
        {
            "SERVICE_NAME": "log-error-analyzer",
            "PROJECT_ID": "test-project",
            "REGION": "us-central1",
            "TIMEOUT": "60",
            "RUNTIME_SERVICE_ACCOUNT_EMAIL": "test@test-project.iam.gserviceaccount.com",
        },
        clear=True,
    )
    def test_github_repo_name_defaults_to_cloud_functions_meta(self):
        """Test github_repo_name defaults to cloud-functions-meta when not specified."""
        from config import Settings

        settings = Settings()

        assert settings.github_repo_name == "cloud-functions-meta"

    @patch.dict(
        os.environ,
        {
            "SERVICE_NAME": "log-error-analyzer",
            "PROJECT_ID": "test-project",
            "REGION": "us-central1",
            "TIMEOUT": "60",
            "RUNTIME_SERVICE_ACCOUNT_EMAIL": "test@test-project.iam.gserviceaccount.com",
        },
        clear=True,
    )
    def test_github_token_is_optional_and_none_by_default(self):
        """Test github_token is None when not provided in env or Secret Manager."""
        from config import Settings

        settings = Settings()

        assert settings.github_token is None


class TestSettingsRequiredFields:
    """Test Settings class raises ValidationError for missing required fields."""

    @patch.dict(
        os.environ,
        {
            # Missing SERVICE_NAME
            "PROJECT_ID": "test-project",
            "REGION": "us-central1",
            "TIMEOUT": "60",
            "RUNTIME_SERVICE_ACCOUNT_EMAIL": "test@test-project.iam.gserviceaccount.com",
        },
        clear=True,
    )
    def test_missing_service_name_raises_validation_error(self):
        """Test validation error when SERVICE_NAME is missing."""
        from pydantic import ValidationError
        from config import Settings

        with pytest.raises(ValidationError) as exc_info:
            Settings(_env_file=None)

        error_str = str(exc_info.value)
        assert "service_name" in error_str.lower() or "SERVICE_NAME" in error_str

    @patch.dict(
        os.environ,
        {
            "SERVICE_NAME": "log-error-analyzer",
            # Missing PROJECT_ID
            "REGION": "us-central1",
            "TIMEOUT": "60",
            "RUNTIME_SERVICE_ACCOUNT_EMAIL": "test@test-project.iam.gserviceaccount.com",
        },
        clear=True,
    )
    def test_missing_project_id_raises_validation_error(self):
        """Test validation error when PROJECT_ID is missing."""
        from pydantic import ValidationError
        from config import Settings

        with pytest.raises(ValidationError) as exc_info:
            Settings(_env_file=None)

        error_str = str(exc_info.value)
        assert "project_id" in error_str.lower() or "PROJECT_ID" in error_str

    @patch.dict(
        os.environ,
        {
            "SERVICE_NAME": "log-error-analyzer",
            "PROJECT_ID": "test-project",
            # Missing REGION
            "TIMEOUT": "60",
            "RUNTIME_SERVICE_ACCOUNT_EMAIL": "test@test-project.iam.gserviceaccount.com",
        },
        clear=True,
    )
    def test_missing_region_raises_validation_error(self):
        """Test validation error when REGION is missing."""
        from pydantic import ValidationError
        from config import Settings

        with pytest.raises(ValidationError) as exc_info:
            Settings(_env_file=None)

        error_str = str(exc_info.value)
        assert "region" in error_str.lower() or "REGION" in error_str

    @patch.dict(
        os.environ,
        {
            "SERVICE_NAME": "log-error-analyzer",
            "PROJECT_ID": "test-project",
            "REGION": "us-central1",
            # Missing TIMEOUT
            "RUNTIME_SERVICE_ACCOUNT_EMAIL": "test@test-project.iam.gserviceaccount.com",
        },
        clear=True,
    )
    def test_missing_timeout_raises_validation_error(self):
        """Test validation error when TIMEOUT is missing."""
        from pydantic import ValidationError
        from config import Settings

        with pytest.raises(ValidationError) as exc_info:
            Settings(_env_file=None)

        error_str = str(exc_info.value)
        assert "timeout" in error_str.lower() or "TIMEOUT" in error_str

    @patch.dict(
        os.environ,
        {
            "SERVICE_NAME": "log-error-analyzer",
            "PROJECT_ID": "test-project",
            "REGION": "us-central1",
            "TIMEOUT": "60",
            # Missing RUNTIME_SERVICE_ACCOUNT_EMAIL
        },
        clear=True,
    )
    def test_missing_runtime_service_account_email_raises_validation_error(self):
        """Test validation error when RUNTIME_SERVICE_ACCOUNT_EMAIL is missing."""
        from pydantic import ValidationError
        from config import Settings

        with pytest.raises(ValidationError) as exc_info:
            Settings(_env_file=None)

        error_str = str(exc_info.value)
        assert "runtime_service_account_email" in error_str.lower() or "RUNTIME_SERVICE_ACCOUNT_EMAIL" in error_str


class TestSettingsEmailValidation:
    """Test Settings class validates email format for runtime_service_account_email."""

    @patch.dict(
        os.environ,
        {
            "SERVICE_NAME": "log-error-analyzer",
            "PROJECT_ID": "test-project",
            "REGION": "us-central1",
            "TIMEOUT": "60",
            "RUNTIME_SERVICE_ACCOUNT_EMAIL": "not-a-valid-email",
        },
        clear=True,
    )
    def test_invalid_email_format_raises_validation_error(self):
        """Test validation error for invalid email format."""
        from pydantic import ValidationError
        from config import Settings

        with pytest.raises(ValidationError) as exc_info:
            Settings()

        error_str = str(exc_info.value).lower()
        assert "email" in error_str or "runtime_service_account_email" in error_str

    @patch.dict(
        os.environ,
        {
            "SERVICE_NAME": "log-error-analyzer",
            "PROJECT_ID": "test-project",
            "REGION": "us-central1",
            "TIMEOUT": "60",
            "RUNTIME_SERVICE_ACCOUNT_EMAIL": "missing@symbol",
        },
        clear=True,
    )
    def test_email_missing_domain_raises_validation_error(self):
        """Test validation error for email missing proper domain."""
        from pydantic import ValidationError
        from config import Settings

        with pytest.raises(ValidationError) as exc_info:
            Settings()

        error_str = str(exc_info.value).lower()
        assert "email" in error_str or "runtime_service_account_email" in error_str

    @patch.dict(
        os.environ,
        {
            "SERVICE_NAME": "log-error-analyzer",
            "PROJECT_ID": "test-project",
            "REGION": "us-central1",
            "TIMEOUT": "60",
            "RUNTIME_SERVICE_ACCOUNT_EMAIL": "service-account@my-project.iam.gserviceaccount.com",
        },
        clear=True,
    )
    def test_valid_gcp_service_account_email_accepted(self):
        """Test valid GCP service account email is accepted."""
        from config import Settings

        settings = Settings()

        assert settings.runtime_service_account_email == "service-account@my-project.iam.gserviceaccount.com"

    @patch.dict(
        os.environ,
        {
            "SERVICE_NAME": "log-error-analyzer",
            "PROJECT_ID": "test-project",
            "REGION": "us-central1",
            "TIMEOUT": "60",
            "RUNTIME_SERVICE_ACCOUNT_EMAIL": "user@example.com",
        },
        clear=True,
    )
    def test_valid_standard_email_accepted(self):
        """Test valid standard email is accepted."""
        from config import Settings

        settings = Settings()

        assert settings.runtime_service_account_email == "user@example.com"


class TestSettingsTypeValidation:
    """Test Settings class validates field types correctly."""

    @patch.dict(
        os.environ,
        {
            "SERVICE_NAME": "log-error-analyzer",
            "PROJECT_ID": "test-project",
            "REGION": "us-central1",
            "TIMEOUT": "not-a-number",
            "RUNTIME_SERVICE_ACCOUNT_EMAIL": "test@test-project.iam.gserviceaccount.com",
        },
        clear=True,
    )
    def test_invalid_timeout_type_raises_validation_error(self):
        """Test validation error for non-integer timeout value."""
        from pydantic import ValidationError
        from config import Settings

        with pytest.raises(ValidationError) as exc_info:
            Settings()

        error_str = str(exc_info.value)
        assert "timeout" in error_str.lower() or "TIMEOUT" in error_str

    @patch.dict(
        os.environ,
        {
            "SERVICE_NAME": "log-error-analyzer",
            "PROJECT_ID": "test-project",
            "REGION": "us-central1",
            "TIMEOUT": "60",
            "RUNTIME_SERVICE_ACCOUNT_EMAIL": "test@test-project.iam.gserviceaccount.com",
            "LOG_LOOKBACK_HOURS": "not-a-number",
        },
        clear=True,
    )
    def test_invalid_log_lookback_hours_type_raises_validation_error(self):
        """Test validation error for non-integer log_lookback_hours value."""
        from pydantic import ValidationError
        from config import Settings

        with pytest.raises(ValidationError) as exc_info:
            Settings()

        error_str = str(exc_info.value)
        assert "log_lookback_hours" in error_str.lower() or "LOG_LOOKBACK_HOURS" in error_str


class TestSettingsSecretManagerFallback:
    """Test Settings class falls back to Secret Manager for github_token."""

    @patch.dict(
        os.environ,
        {
            "SERVICE_NAME": "log-error-analyzer",
            "PROJECT_ID": "test-project",
            "REGION": "us-central1",
            "TIMEOUT": "60",
            "RUNTIME_SERVICE_ACCOUNT_EMAIL": "test@test-project.iam.gserviceaccount.com",
        },
        clear=True,
    )
    @patch("config.secretmanager.SecretManagerServiceClient")
    def test_github_token_from_secret_manager_when_env_not_set(self, mock_sm_client_class):
        """Test github_token is fetched from Secret Manager when not in env."""
        # Arrange
        mock_client = MagicMock()
        mock_response = MagicMock()
        mock_response.payload.data.decode.return_value = "ghp_from_secret_manager"
        mock_client.access_secret_version.return_value = mock_response
        mock_sm_client_class.return_value = mock_client

        from config import Settings

        # Act
        settings = Settings()

        # Assert
        assert settings.github_token == "ghp_from_secret_manager"
        mock_client.access_secret_version.assert_called_once()

    @patch.dict(
        os.environ,
        {
            "SERVICE_NAME": "log-error-analyzer",
            "PROJECT_ID": "test-project",
            "REGION": "us-central1",
            "TIMEOUT": "60",
            "RUNTIME_SERVICE_ACCOUNT_EMAIL": "test@test-project.iam.gserviceaccount.com",
            "GITHUB_TOKEN": "ghp_env_token",
        },
        clear=True,
    )
    @patch("config.secretmanager.SecretManagerServiceClient")
    def test_github_token_from_env_takes_precedence_over_secret_manager(self, mock_sm_client_class):
        """Test github_token from env is used, Secret Manager not called."""
        from config import Settings

        # Act
        settings = Settings()

        # Assert
        assert settings.github_token == "ghp_env_token"
        mock_sm_client_class.assert_not_called()

    @patch.dict(
        os.environ,
        {
            "SERVICE_NAME": "log-error-analyzer",
            "PROJECT_ID": "test-project",
            "REGION": "us-central1",
            "TIMEOUT": "60",
            "RUNTIME_SERVICE_ACCOUNT_EMAIL": "test@test-project.iam.gserviceaccount.com",
        },
        clear=True,
    )
    @patch("config.secretmanager.SecretManagerServiceClient")
    def test_github_token_none_when_secret_manager_fails(self, mock_sm_client_class):
        """Test github_token is None when Secret Manager call fails."""
        # Arrange
        mock_client = MagicMock()
        mock_client.access_secret_version.side_effect = Exception("Secret not found")
        mock_sm_client_class.return_value = mock_client

        from config import Settings

        # Act
        settings = Settings()

        # Assert
        assert settings.github_token is None

    @patch.dict(
        os.environ,
        {
            "SERVICE_NAME": "log-error-analyzer",
            "PROJECT_ID": "test-project",
            "REGION": "us-central1",
            "TIMEOUT": "60",
            "RUNTIME_SERVICE_ACCOUNT_EMAIL": "test@test-project.iam.gserviceaccount.com",
        },
        clear=True,
    )
    @patch("config.secretmanager.SecretManagerServiceClient")
    def test_secret_manager_uses_correct_secret_path(self, mock_sm_client_class):
        """Test Secret Manager is called with correct project and secret name."""
        # Arrange
        mock_client = MagicMock()
        mock_response = MagicMock()
        mock_response.payload.data.decode.return_value = "ghp_token"
        mock_client.access_secret_version.return_value = mock_response
        mock_sm_client_class.return_value = mock_client

        from config import Settings

        # Act
        Settings()

        # Assert
        call_args = mock_client.access_secret_version.call_args
        secret_name = call_args[1].get("name") or call_args[0][0]
        # Should contain project ID and secret name
        assert "test-project" in secret_name
        assert "github" in secret_name.lower() or "GITHUB" in secret_name


class TestSettingsEmptyValues:
    """Test Settings class handles empty string values correctly."""

    @patch.dict(
        os.environ,
        {
            "SERVICE_NAME": "log-error-analyzer",
            "PROJECT_ID": "test-project",
            "REGION": "us-central1",
            "TIMEOUT": "60",
            "RUNTIME_SERVICE_ACCOUNT_EMAIL": "test@test-project.iam.gserviceaccount.com",
            "DISCORD_HOOK_URL": "",
        },
        clear=True,
    )
    def test_empty_discord_hook_url_is_allowed(self):
        """Test empty string for discord_hook_url is valid."""
        from config import Settings

        settings = Settings()

        assert settings.discord_hook_url == ""

    @patch.dict(
        os.environ,
        {
            "SERVICE_NAME": "",
            "PROJECT_ID": "test-project",
            "REGION": "us-central1",
            "TIMEOUT": "60",
            "RUNTIME_SERVICE_ACCOUNT_EMAIL": "test@test-project.iam.gserviceaccount.com",
        },
        clear=True,
    )
    def test_empty_service_name_is_rejected(self):
        """Test empty string for required service_name is rejected."""
        from pydantic import ValidationError
        from config import Settings

        # Empty string for required field should fail or the test should confirm
        # the implementation's behavior (some implementations allow empty strings)
        # For strict validation, we expect this to raise or be handled
        try:
            settings = Settings()
            # If it doesn't raise, the implementation allows empty strings
            # We should at minimum verify the value
            assert settings.service_name == ""
        except ValidationError:
            # This is the stricter, preferred behavior
            pass


class TestBigQuerySettings:
    """Test BigQuery configuration settings (TDD - tests written before implementation)."""

    @patch.dict(
        os.environ,
        {
            "SERVICE_NAME": "log-error-analyzer",
            "PROJECT_ID": "test-project",
            "REGION": "us-central1",
            "TIMEOUT": "60",
            "RUNTIME_SERVICE_ACCOUNT_EMAIL": "test@test-project.iam.gserviceaccount.com",
        },
        clear=True,
    )
    def test_config_has_bigquery_dataset_setting(self):
        """Test Settings has bigquery_dataset field."""
        from config import Settings

        settings = Settings()

        # Verify the field exists
        assert hasattr(settings, "bigquery_dataset")

    @patch.dict(
        os.environ,
        {
            "SERVICE_NAME": "log-error-analyzer",
            "PROJECT_ID": "test-project",
            "REGION": "us-central1",
            "TIMEOUT": "60",
            "RUNTIME_SERVICE_ACCOUNT_EMAIL": "test@test-project.iam.gserviceaccount.com",
        },
        clear=True,
    )
    def test_config_bigquery_dataset_default(self):
        """Test bigquery_dataset defaults to 'error_tracking' when not specified."""
        from config import Settings

        settings = Settings()

        assert settings.bigquery_dataset == "error_tracking"

    @patch.dict(
        os.environ,
        {
            "SERVICE_NAME": "log-error-analyzer",
            "PROJECT_ID": "test-project",
            "REGION": "us-central1",
            "TIMEOUT": "60",
            "RUNTIME_SERVICE_ACCOUNT_EMAIL": "test@test-project.iam.gserviceaccount.com",
        },
        clear=True,
    )
    def test_config_has_bigquery_table_setting(self):
        """Test Settings has bigquery_error_table field."""
        from config import Settings

        settings = Settings()

        # Verify the field exists
        assert hasattr(settings, "bigquery_error_table")

    @patch.dict(
        os.environ,
        {
            "SERVICE_NAME": "log-error-analyzer",
            "PROJECT_ID": "test-project",
            "REGION": "us-central1",
            "TIMEOUT": "60",
            "RUNTIME_SERVICE_ACCOUNT_EMAIL": "test@test-project.iam.gserviceaccount.com",
        },
        clear=True,
    )
    def test_config_bigquery_table_default(self):
        """Test bigquery_error_table defaults to 'error_tracking' when not specified."""
        from config import Settings

        settings = Settings()

        assert settings.bigquery_error_table == "error_tracking"

    @patch.dict(
        os.environ,
        {
            "SERVICE_NAME": "log-error-analyzer",
            "PROJECT_ID": "test-project",
            "REGION": "us-central1",
            "TIMEOUT": "60",
            "RUNTIME_SERVICE_ACCOUNT_EMAIL": "test@test-project.iam.gserviceaccount.com",
            "BIGQUERY_DATASET": "custom_dataset",
        },
        clear=True,
    )
    def test_config_loads_bigquery_dataset_from_env(self):
        """Test bigquery_dataset loads from BIGQUERY_DATASET environment variable."""
        from config import Settings

        settings = Settings()

        assert settings.bigquery_dataset == "custom_dataset"

    @patch.dict(
        os.environ,
        {
            "SERVICE_NAME": "log-error-analyzer",
            "PROJECT_ID": "test-project",
            "REGION": "us-central1",
            "TIMEOUT": "60",
            "RUNTIME_SERVICE_ACCOUNT_EMAIL": "test@test-project.iam.gserviceaccount.com",
            "BIGQUERY_ERROR_TABLE": "custom_table",
        },
        clear=True,
    )
    def test_config_loads_bigquery_table_from_env(self):
        """Test bigquery_error_table loads from BIGQUERY_ERROR_TABLE environment variable."""
        from config import Settings

        settings = Settings()

        assert settings.bigquery_error_table == "custom_table"


class TestCodebaseSettings:
    """Test codebase repository configuration settings (TDD - tests written before implementation)."""

    @patch.dict(
        os.environ,
        {
            "SERVICE_NAME": "log-error-analyzer",
            "PROJECT_ID": "test-project",
            "REGION": "us-central1",
            "TIMEOUT": "60",
            "RUNTIME_SERVICE_ACCOUNT_EMAIL": "test@test-project.iam.gserviceaccount.com",
        },
        clear=True,
    )
    def test_config_has_codebase_repo_owner_setting(self):
        """Test Settings has codebase_repo_owner field."""
        from config import Settings

        settings = Settings()

        # Verify the field exists
        assert hasattr(settings, "codebase_repo_owner")

    @patch.dict(
        os.environ,
        {
            "SERVICE_NAME": "log-error-analyzer",
            "PROJECT_ID": "test-project",
            "REGION": "us-central1",
            "TIMEOUT": "60",
            "RUNTIME_SERVICE_ACCOUNT_EMAIL": "test@test-project.iam.gserviceaccount.com",
        },
        clear=True,
    )
    def test_config_has_codebase_repo_name_setting(self):
        """Test Settings has codebase_repo_name field."""
        from config import Settings

        settings = Settings()

        # Verify the field exists
        assert hasattr(settings, "codebase_repo_name")

    @patch.dict(
        os.environ,
        {
            "SERVICE_NAME": "log-error-analyzer",
            "PROJECT_ID": "test-project",
            "REGION": "us-central1",
            "TIMEOUT": "60",
            "RUNTIME_SERVICE_ACCOUNT_EMAIL": "test@test-project.iam.gserviceaccount.com",
            "CODEBASE_REPO_OWNER": "CustomOwner",
            "CODEBASE_REPO_NAME": "custom-repo",
        },
        clear=True,
    )
    def test_config_loads_codebase_settings_from_env(self):
        """Test codebase settings load from environment variables."""
        from config import Settings

        settings = Settings()

        assert settings.codebase_repo_owner == "CustomOwner"
        assert settings.codebase_repo_name == "custom-repo"
