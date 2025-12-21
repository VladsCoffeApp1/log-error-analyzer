# log-error-analyzer

Daily error log analysis Cloud Function that uses Gemini AI to analyze errors and automatically create GitHub issues.

## Overview

This Cloud Function automates error triage by:

1. Fetching ERROR+ severity logs from Cloud Logging
2. Grouping similar errors using message canonicalization and fingerprinting
3. Analyzing error groups with Gemini AI (Vertex AI)
4. Creating or updating GitHub issues based on AI recommendations

The function runs daily via Cloud Scheduler and maintains issue state through fingerprint tracking embedded in GitHub issue bodies.

## Features

- **Log Fetching**: Retrieves ERROR and higher severity logs from the past 24 hours (configurable via `LOG_LOOKBACK_HOURS`)
- **Error Grouping**: Canonicalizes messages by replacing dynamic content (UUIDs, timestamps, IPs, line numbers) with placeholders, then generates 12-character SHA1 fingerprints
- **AI Analysis**: Uses Gemini AI to generate structured analysis including root cause, suggested fixes, severity assessment, and test suggestions
- **GitHub Integration**: Creates new issues or appends comments to existing issues based on fingerprint matching
- **Deduplication**: Prevents duplicate issues by searching for existing issues containing the fingerprint marker

## Architecture

```
Cloud Scheduler (daily 6 AM)
        |
        v
  HTTP Function (main.py)
        |
        v
  Cloud Logging API
   (fetch_error_entries)
        |
        v
  Error Grouping (pipeline.py)
   - Canonicalize messages
   - Compute fingerprints
        |
        v
  Gemini AI (Vertex AI)
   (analyze_error_group)
        |
        v
  GitHub API
   - Create issue OR
   - Append comment
```

## Configuration

### Environment Variables

Configuration is loaded from `project.env` for local development. In production, values come from Cloud Function environment variables.

| Variable | Required | Default | Description |
|----------|----------|---------|-------------|
| `PROJECT_ID` | Yes | - | GCP project ID |
| `REGION` | Yes | - | GCP region (e.g., `europe-west3`) |
| `SERVICE_NAME` | Yes | - | Cloud Function name |
| `RUNTIME` | No | `python312` | Python runtime version |
| `RUNTIME_SERVICE_ACCOUNT_EMAIL` | Yes | - | Service account email |
| `TIMEOUT` | Yes | - | Function timeout in seconds |
| `LOG_LOOKBACK_HOURS` | No | `24` | Hours of logs to analyze |
| `LOG_SEVERITY_MIN` | No | `ERROR` | Minimum log severity to fetch |
| `GEMINI_MODEL` | No | `gemini-2.5-flash` | Gemini model to use |
| `GITHUB_REPO_OWNER` | No | `VladsCoffeApp1` | GitHub repository owner |
| `GITHUB_REPO_NAME` | No | `log-error-analyzer` | GitHub repository name |
| `DISCORD_HOOK_URL` | No | - | Discord webhook for notifications |

### Creating a GitHub Personal Access Token

1. Go to [GitHub Settings → Developer settings → Personal access tokens → Tokens (classic)](https://github.com/settings/tokens)
2. Click **Generate new token (classic)**
3. Set a descriptive name (e.g., `log-error-analyzer`)
4. Select expiration (recommend 90 days, then rotate)
5. Select scopes:
   - `repo` (Full control of private repositories) - required for creating issues
6. Click **Generate token**
7. Copy the token immediately (it won't be shown again)

### Secret Manager Setup

Store the GitHub token in Google Cloud Secret Manager:

```bash
# Create the secret
gcloud secrets create GITHUB_TOKEN \
    --project=YOUR_PROJECT_ID

# Add the token value
echo -n "ghp_your_github_token_here" | \
    gcloud secrets versions add GITHUB_TOKEN \
    --project=YOUR_PROJECT_ID \
    --data-file=-

# Grant access to the service account
gcloud secrets add-iam-policy-binding GITHUB_TOKEN \
    --project=YOUR_PROJECT_ID \
    --member="serviceAccount:YOUR_SERVICE_ACCOUNT@YOUR_PROJECT_ID.iam.gserviceaccount.com" \
    --role="roles/secretmanager.secretAccessor"
```

## Setup

### Prerequisites

- GCP project with Cloud Functions, Cloud Logging, Secret Manager, and Vertex AI APIs enabled
- Service account with the following roles:
  - `roles/logging.viewer` - Read Cloud Logging entries
  - `roles/secretmanager.secretAccessor` - Access GitHub token
  - `roles/aiplatform.user` - Call Vertex AI (Gemini)
- GitHub personal access token with `repo` scope

### Deploy

```bash
# From the function directory
cd functions/log-error-analyzer

# Deploy the function
gcloud functions deploy log-error-analyzer \
    --gen2 \
    --runtime=python312 \
    --region=europe-west3 \
    --source=./app \
    --entry-point=main \
    --trigger-http \
    --timeout=300s \
    --service-account=YOUR_SERVICE_ACCOUNT@YOUR_PROJECT_ID.iam.gserviceaccount.com \
    --set-env-vars="PROJECT_ID=YOUR_PROJECT_ID,REGION=europe-west3,SERVICE_NAME=log-error-analyzer,RUNTIME_SERVICE_ACCOUNT_EMAIL=YOUR_SERVICE_ACCOUNT@YOUR_PROJECT_ID.iam.gserviceaccount.com,TIMEOUT=300"
```

### Cloud Scheduler Setup

```bash
# Create a daily trigger at 6 AM UTC
gcloud scheduler jobs create http log-error-analyzer-daily \
    --schedule="0 6 * * *" \
    --uri="https://REGION-PROJECT_ID.cloudfunctions.net/log-error-analyzer" \
    --http-method=POST \
    --headers="Content-Type=application/json" \
    --message-body='{}' \
    --oidc-service-account-email=YOUR_SERVICE_ACCOUNT@YOUR_PROJECT_ID.iam.gserviceaccount.com
```

## Local Development

### Setup

```bash
cd functions/log-error-analyzer

# Install dependencies with uv
uv sync

# Install dev dependencies
uv sync --group dev
```

### Running Tests

```bash
# Run all tests
uv run pytest

# Run with coverage
uv run pytest --cov=app

# Run specific test file
uv run pytest tests/test_pipeline.py -v
```

### Running Locally

```bash
# Set up environment (copy project.env and configure)
cp project.env .env

# Run the function locally
cd app
python main.py
```

For testing with the functions framework:

```bash
cd app
uv run functions-framework --target=main --debug
```

Then trigger with:

```bash
curl -X POST http://localhost:8080 \
    -H "Content-Type: application/json" \
    -d '{"dry_run": true}'
```

## API

### HTTP Endpoint

**POST** `https://REGION-PROJECT_ID.cloudfunctions.net/log-error-analyzer`

### Request Body

| Field | Type | Default | Description |
|-------|------|---------|-------------|
| `dry_run` | boolean | `false` | If true, logs analysis but does not create GitHub issues |

**Example Request:**

```json
{
    "dry_run": false
}
```

### Response Format

**Success (200):**

```json
{
    "status": "success",
    "message": "Log analysis complete: 42 logs, 5 groups, 2 issues created, 1 issues updated",
    "result": {
        "logs_fetched": 42,
        "groups_found": 5,
        "issues_created": 2,
        "issues_updated": 1,
        "errors": []
    }
}
```

**Error (500):**

```json
{
    "status": "error",
    "message": "Error in log-error-analyzer: <error details>"
}
```

### Response Fields

| Field | Type | Description |
|-------|------|-------------|
| `logs_fetched` | integer | Number of log entries retrieved from Cloud Logging |
| `groups_found` | integer | Number of unique error groups after canonicalization |
| `issues_created` | integer | Number of new GitHub issues created |
| `issues_updated` | integer | Number of existing issues updated with comments |
| `errors` | array | List of error messages if any groups failed processing |

## Data Models

### Error Fingerprinting

Errors are grouped by:
1. **Service name**: Extracted from `function_name` label or resource name
2. **Canonical message**: Original message with dynamic content replaced:
   - UUIDs replaced with `<UUID>`
   - Timestamps replaced with `<TIMESTAMP>`
   - IP addresses replaced with `<IP>`
   - Long numeric IDs replaced with `<ID>`
   - Line numbers replaced with `<LINE>`

A 12-character SHA1 fingerprint is computed from `{service_name}|{canonical_message}`.

### GitHub Issue Format

Issues are created with:
- **Labels**: `bug`, `auto-generated`
- **Body**: Contains fingerprint marker `<!-- fingerprint: abc123def456 -->` for deduplication
- **Sections**: Error Summary, Analysis, Root Cause, Suggested Fix, Test Suggestions, Sample Messages

## License

SPDX-License-Identifier: LicenseRef-NonCommercial-Only

2025 github.com/defmon3 - Non-commercial use only. Commercial use requires permission.
