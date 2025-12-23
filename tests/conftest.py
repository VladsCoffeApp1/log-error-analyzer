"""
Shared pytest fixtures and configuration for the log-error-analyzer test suite.

This module provides common fixtures used across multiple test files.
"""

import pytest
import sys
import os
from unittest.mock import MagicMock

# Mock google.cloud.secretmanager before importing config module
# This is needed because the google-cloud-secret-manager package may not be installed locally
mock_secretmanager = MagicMock()
sys.modules["google.cloud.secretmanager"] = mock_secretmanager

# Add app directory to path for imports
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "app"))


@pytest.fixture
def mock_env_vars_complete():
    """Complete set of environment variables for testing Settings."""
    return {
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
    }


@pytest.fixture
def mock_env_vars_minimal():
    """Minimal required environment variables for testing Settings."""
    return {
        "SERVICE_NAME": "log-error-analyzer",
        "PROJECT_ID": "test-project",
        "REGION": "us-central1",
        "TIMEOUT": "60",
        "RUNTIME_SERVICE_ACCOUNT_EMAIL": "test@test-project.iam.gserviceaccount.com",
    }


@pytest.fixture
def mock_secret_manager_client():
    """Mock for Google Cloud Secret Manager client."""
    mock_client = MagicMock()
    mock_response = MagicMock()
    mock_response.payload.data.decode.return_value = "ghp_secret_manager_token"
    mock_client.access_secret_version.return_value = mock_response
    return mock_client


@pytest.fixture
def sample_log_entry():
    """Sample log entry for testing log analysis."""
    return {
        "severity": "ERROR",
        "timestamp": "2024-01-15T10:30:00Z",
        "textPayload": "ImportError: No module named 'missing_module'",
        "resource": {
            "type": "cloud_function",
            "labels": {
                "function_name": "my-function",
                "region": "us-central1",
            },
        },
    }
