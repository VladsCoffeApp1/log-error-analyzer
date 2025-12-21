"""
Tests for GitHub client module (TDD - written before implementation).

Tests the following functions:
- build_github_client: Creates httpx.Client with proper GitHub API configuration
- find_existing_issue_by_fingerprint: Searches for existing issues by fingerprint
- create_issue: Creates new GitHub issue
- append_comment_to_issue: Appends comment to existing issue

These tests verify:
1. Client creation with correct headers and base_url
2. Search query construction and response handling
3. Issue creation with proper payload
4. Comment creation with proper payload
"""

import pytest
import httpx
import respx


# =============================================================================
# Fixtures
# =============================================================================


@pytest.fixture
def github_token():
    """Sample GitHub token for testing."""
    return "ghp_test_token_abc123xyz789"


@pytest.fixture
def sample_owner():
    """Sample repository owner."""
    return "TestOwner"


@pytest.fixture
def sample_repo():
    """Sample repository name."""
    return "test-repo"


@pytest.fixture
def sample_fingerprint():
    """Sample error fingerprint."""
    return "abc123def456"


@pytest.fixture
def sample_issue_response():
    """Sample GitHub issue response."""
    return {
        "id": 123456789,
        "number": 42,
        "title": "BigQuery Connection Timeout in import-delta",
        "body": "Error fingerprint: abc123def456\n\nDetails here...",
        "state": "open",
        "html_url": "https://github.com/TestOwner/test-repo/issues/42",
        "labels": [{"name": "bug"}, {"name": "auto-created"}],
        "created_at": "2024-01-15T10:30:00Z",
        "updated_at": "2024-01-15T14:30:00Z",
    }


@pytest.fixture
def sample_comment_response():
    """Sample GitHub comment response."""
    return {
        "id": 987654321,
        "body": "New occurrence detected at 2024-01-16T08:00:00Z",
        "html_url": "https://github.com/TestOwner/test-repo/issues/42#issuecomment-987654321",
        "created_at": "2024-01-16T08:00:00Z",
        "user": {"login": "github-actions[bot]"},
    }


@pytest.fixture
def sample_search_response_with_results(sample_issue_response):
    """Sample GitHub search response with matching issues."""
    return {
        "total_count": 1,
        "incomplete_results": False,
        "items": [sample_issue_response],
    }


@pytest.fixture
def sample_search_response_empty():
    """Sample GitHub search response with no matching issues."""
    return {
        "total_count": 0,
        "incomplete_results": False,
        "items": [],
    }


# =============================================================================
# build_github_client Tests
# =============================================================================


class TestBuildGitHubClient:
    """Test build_github_client function."""

    def test_build_github_client_returns_httpx_client(self, github_token):
        """Test build_github_client returns an httpx.Client instance."""
        # Arrange & Act
        from github_client import build_github_client

        client = build_github_client(github_token)

        # Assert
        try:
            assert isinstance(client, httpx.Client)
        finally:
            client.close()

    def test_build_github_client_sets_correct_base_url(self, github_token):
        """Test build_github_client sets base_url to GitHub API."""
        # Arrange & Act
        from github_client import build_github_client

        client = build_github_client(github_token)

        # Assert
        try:
            assert str(client.base_url) == "https://api.github.com"
        finally:
            client.close()

    def test_build_github_client_sets_authorization_header(self, github_token):
        """Test build_github_client sets Authorization header with Bearer token."""
        # Arrange & Act
        from github_client import build_github_client

        client = build_github_client(github_token)

        # Assert
        try:
            auth_header = client.headers.get("Authorization")
            assert auth_header == f"Bearer {github_token}"
        finally:
            client.close()

    def test_build_github_client_sets_accept_header(self, github_token):
        """Test build_github_client sets Accept header for GitHub API v3."""
        # Arrange & Act
        from github_client import build_github_client

        client = build_github_client(github_token)

        # Assert
        try:
            accept_header = client.headers.get("Accept")
            assert accept_header == "application/vnd.github+json"
        finally:
            client.close()

    def test_build_github_client_sets_api_version_header(self, github_token):
        """Test build_github_client sets X-GitHub-Api-Version header."""
        # Arrange & Act
        from github_client import build_github_client

        client = build_github_client(github_token)

        # Assert
        try:
            version_header = client.headers.get("X-GitHub-Api-Version")
            assert version_header == "2022-11-28"
        finally:
            client.close()

    def test_build_github_client_with_different_token(self):
        """Test build_github_client correctly uses different tokens."""
        # Arrange
        token1 = "ghp_first_token_111"
        token2 = "ghp_second_token_222"

        from github_client import build_github_client

        # Act
        client1 = build_github_client(token1)
        client2 = build_github_client(token2)

        # Assert
        try:
            assert client1.headers.get("Authorization") == f"Bearer {token1}"
            assert client2.headers.get("Authorization") == f"Bearer {token2}"
        finally:
            client1.close()
            client2.close()


# =============================================================================
# find_existing_issue_by_fingerprint Tests
# =============================================================================


class TestFindExistingIssueByFingerprint:
    """Test find_existing_issue_by_fingerprint function."""

    @respx.mock
    def test_find_existing_issue_by_fingerprint_constructs_correct_query(
        self, github_token, sample_owner, sample_repo, sample_fingerprint, sample_search_response_empty
    ):
        """Test find_existing_issue_by_fingerprint constructs correct search query."""
        # Arrange
        from github_client import build_github_client, find_existing_issue_by_fingerprint

        expected_query = f'is:issue repo:{sample_owner}/{sample_repo} "{sample_fingerprint}" state:open'

        search_route = respx.get("https://api.github.com/search/issues").mock(
            return_value=httpx.Response(200, json=sample_search_response_empty)
        )

        client = build_github_client(github_token)

        # Act
        try:
            result = find_existing_issue_by_fingerprint(client, sample_owner, sample_repo, sample_fingerprint)
        finally:
            client.close()

        # Assert
        assert search_route.called
        request = search_route.calls[0].request
        # Check the query parameter 'q' in the request URL
        assert "q=" in str(request.url)
        # The query should contain the expected components
        query_param = str(request.url.params.get("q"))
        assert "is:issue" in query_param
        assert f"repo:{sample_owner}/{sample_repo}" in query_param
        assert sample_fingerprint in query_param
        assert "state:open" in query_param

    @respx.mock
    def test_find_existing_issue_by_fingerprint_returns_first_issue_when_found(
        self, github_token, sample_owner, sample_repo, sample_fingerprint, sample_search_response_with_results
    ):
        """Test find_existing_issue_by_fingerprint returns first matching issue."""
        # Arrange
        from github_client import build_github_client, find_existing_issue_by_fingerprint

        respx.get("https://api.github.com/search/issues").mock(return_value=httpx.Response(200, json=sample_search_response_with_results))

        client = build_github_client(github_token)

        # Act
        try:
            result = find_existing_issue_by_fingerprint(client, sample_owner, sample_repo, sample_fingerprint)
        finally:
            client.close()

        # Assert
        assert result is not None
        assert result["number"] == 42
        assert result["title"] == "BigQuery Connection Timeout in import-delta"

    @respx.mock
    def test_find_existing_issue_by_fingerprint_returns_none_when_no_results(
        self, github_token, sample_owner, sample_repo, sample_fingerprint, sample_search_response_empty
    ):
        """Test find_existing_issue_by_fingerprint returns None when no issues found."""
        # Arrange
        from github_client import build_github_client, find_existing_issue_by_fingerprint

        respx.get("https://api.github.com/search/issues").mock(return_value=httpx.Response(200, json=sample_search_response_empty))

        client = build_github_client(github_token)

        # Act
        try:
            result = find_existing_issue_by_fingerprint(client, sample_owner, sample_repo, sample_fingerprint)
        finally:
            client.close()

        # Assert
        assert result is None

    @respx.mock
    def test_find_existing_issue_by_fingerprint_returns_first_of_multiple_matches(
        self, github_token, sample_owner, sample_repo, sample_fingerprint
    ):
        """Test find_existing_issue_by_fingerprint returns first issue when multiple match."""
        # Arrange
        from github_client import build_github_client, find_existing_issue_by_fingerprint

        first_issue = {
            "id": 111,
            "number": 10,
            "title": "First matching issue",
            "state": "open",
        }
        second_issue = {
            "id": 222,
            "number": 20,
            "title": "Second matching issue",
            "state": "open",
        }
        search_response = {
            "total_count": 2,
            "incomplete_results": False,
            "items": [first_issue, second_issue],
        }

        respx.get("https://api.github.com/search/issues").mock(return_value=httpx.Response(200, json=search_response))

        client = build_github_client(github_token)

        # Act
        try:
            result = find_existing_issue_by_fingerprint(client, sample_owner, sample_repo, sample_fingerprint)
        finally:
            client.close()

        # Assert
        assert result is not None
        assert result["number"] == 10
        assert result["title"] == "First matching issue"

    @respx.mock
    def test_find_existing_issue_by_fingerprint_handles_special_characters_in_fingerprint(
        self, github_token, sample_owner, sample_repo, sample_search_response_empty
    ):
        """Test find_existing_issue_by_fingerprint handles special characters in fingerprint."""
        # Arrange
        from github_client import build_github_client, find_existing_issue_by_fingerprint

        special_fingerprint = "error-123+abc/def"

        respx.get("https://api.github.com/search/issues").mock(return_value=httpx.Response(200, json=sample_search_response_empty))

        client = build_github_client(github_token)

        # Act
        try:
            result = find_existing_issue_by_fingerprint(client, sample_owner, sample_repo, special_fingerprint)
        finally:
            client.close()

        # Assert - should not raise exception
        assert result is None


# =============================================================================
# create_issue Tests
# =============================================================================


class TestCreateIssue:
    """Test create_issue function."""

    @respx.mock
    def test_create_issue_sends_correct_post_request(self, github_token, sample_owner, sample_repo, sample_issue_response):
        """Test create_issue sends POST to correct endpoint."""
        # Arrange
        from github_client import build_github_client, create_issue

        expected_url = f"https://api.github.com/repos/{sample_owner}/{sample_repo}/issues"

        create_route = respx.post(expected_url).mock(return_value=httpx.Response(201, json=sample_issue_response))

        client = build_github_client(github_token)

        # Act
        try:
            result = create_issue(
                client,
                sample_owner,
                sample_repo,
                title="Test Issue",
                body="Test body",
                labels=["bug"],
            )
        finally:
            client.close()

        # Assert
        assert create_route.called
        assert create_route.calls[0].request.method == "POST"

    @respx.mock
    def test_create_issue_includes_title_in_payload(self, github_token, sample_owner, sample_repo, sample_issue_response):
        """Test create_issue includes title in request payload."""
        # Arrange
        from github_client import build_github_client, create_issue
        import json

        expected_title = "BigQuery Connection Timeout Issue"
        expected_url = f"https://api.github.com/repos/{sample_owner}/{sample_repo}/issues"

        create_route = respx.post(expected_url).mock(return_value=httpx.Response(201, json=sample_issue_response))

        client = build_github_client(github_token)

        # Act
        try:
            result = create_issue(
                client,
                sample_owner,
                sample_repo,
                title=expected_title,
                body="Test body",
                labels=["bug"],
            )
        finally:
            client.close()

        # Assert
        request_body = json.loads(create_route.calls[0].request.content)
        assert request_body["title"] == expected_title

    @respx.mock
    def test_create_issue_includes_body_in_payload(self, github_token, sample_owner, sample_repo, sample_issue_response):
        """Test create_issue includes body in request payload."""
        # Arrange
        from github_client import build_github_client, create_issue
        import json

        expected_body = "## Error Details\n\nFingerprint: abc123\n\nStack trace here..."
        expected_url = f"https://api.github.com/repos/{sample_owner}/{sample_repo}/issues"

        create_route = respx.post(expected_url).mock(return_value=httpx.Response(201, json=sample_issue_response))

        client = build_github_client(github_token)

        # Act
        try:
            result = create_issue(
                client,
                sample_owner,
                sample_repo,
                title="Test Issue",
                body=expected_body,
                labels=["bug"],
            )
        finally:
            client.close()

        # Assert
        request_body = json.loads(create_route.calls[0].request.content)
        assert request_body["body"] == expected_body

    @respx.mock
    def test_create_issue_includes_labels_in_payload(self, github_token, sample_owner, sample_repo, sample_issue_response):
        """Test create_issue includes labels in request payload."""
        # Arrange
        from github_client import build_github_client, create_issue
        import json

        expected_labels = ["bug", "auto-created", "high-priority"]
        expected_url = f"https://api.github.com/repos/{sample_owner}/{sample_repo}/issues"

        create_route = respx.post(expected_url).mock(return_value=httpx.Response(201, json=sample_issue_response))

        client = build_github_client(github_token)

        # Act
        try:
            result = create_issue(
                client,
                sample_owner,
                sample_repo,
                title="Test Issue",
                body="Test body",
                labels=expected_labels,
            )
        finally:
            client.close()

        # Assert
        request_body = json.loads(create_route.calls[0].request.content)
        assert request_body["labels"] == expected_labels

    @respx.mock
    def test_create_issue_returns_issue_dict(self, github_token, sample_owner, sample_repo, sample_issue_response):
        """Test create_issue returns the created issue dict."""
        # Arrange
        from github_client import build_github_client, create_issue

        expected_url = f"https://api.github.com/repos/{sample_owner}/{sample_repo}/issues"

        respx.post(expected_url).mock(return_value=httpx.Response(201, json=sample_issue_response))

        client = build_github_client(github_token)

        # Act
        try:
            result = create_issue(
                client,
                sample_owner,
                sample_repo,
                title="Test Issue",
                body="Test body",
                labels=["bug"],
            )
        finally:
            client.close()

        # Assert
        assert isinstance(result, dict)
        assert result["number"] == 42
        assert result["title"] == "BigQuery Connection Timeout in import-delta"
        assert result["html_url"] == "https://github.com/TestOwner/test-repo/issues/42"

    @respx.mock
    def test_create_issue_with_empty_labels(self, github_token, sample_owner, sample_repo, sample_issue_response):
        """Test create_issue works with empty labels list."""
        # Arrange
        from github_client import build_github_client, create_issue
        import json

        expected_url = f"https://api.github.com/repos/{sample_owner}/{sample_repo}/issues"

        create_route = respx.post(expected_url).mock(return_value=httpx.Response(201, json=sample_issue_response))

        client = build_github_client(github_token)

        # Act
        try:
            result = create_issue(
                client,
                sample_owner,
                sample_repo,
                title="Test Issue",
                body="Test body",
                labels=[],
            )
        finally:
            client.close()

        # Assert
        request_body = json.loads(create_route.calls[0].request.content)
        assert request_body["labels"] == []
        assert result is not None


# =============================================================================
# append_comment_to_issue Tests
# =============================================================================


class TestAppendCommentToIssue:
    """Test append_comment_to_issue function."""

    @respx.mock
    def test_append_comment_to_issue_sends_correct_post_request(self, github_token, sample_owner, sample_repo, sample_comment_response):
        """Test append_comment_to_issue sends POST to correct endpoint."""
        # Arrange
        from github_client import build_github_client, append_comment_to_issue

        issue_number = 42
        expected_url = f"https://api.github.com/repos/{sample_owner}/{sample_repo}/issues/{issue_number}/comments"

        comment_route = respx.post(expected_url).mock(return_value=httpx.Response(201, json=sample_comment_response))

        client = build_github_client(github_token)

        # Act
        try:
            result = append_comment_to_issue(
                client,
                sample_owner,
                sample_repo,
                issue_number=issue_number,
                body="New occurrence detected",
            )
        finally:
            client.close()

        # Assert
        assert comment_route.called
        assert comment_route.calls[0].request.method == "POST"

    @respx.mock
    def test_append_comment_to_issue_includes_body_in_payload(self, github_token, sample_owner, sample_repo, sample_comment_response):
        """Test append_comment_to_issue includes body in request payload."""
        # Arrange
        from github_client import build_github_client, append_comment_to_issue
        import json

        issue_number = 42
        expected_body = "## New Occurrence\n\nDetected at 2024-01-16T08:00:00Z\n\nCount: 5"
        expected_url = f"https://api.github.com/repos/{sample_owner}/{sample_repo}/issues/{issue_number}/comments"

        comment_route = respx.post(expected_url).mock(return_value=httpx.Response(201, json=sample_comment_response))

        client = build_github_client(github_token)

        # Act
        try:
            result = append_comment_to_issue(
                client,
                sample_owner,
                sample_repo,
                issue_number=issue_number,
                body=expected_body,
            )
        finally:
            client.close()

        # Assert
        request_body = json.loads(comment_route.calls[0].request.content)
        assert request_body["body"] == expected_body

    @respx.mock
    def test_append_comment_to_issue_returns_comment_dict(self, github_token, sample_owner, sample_repo, sample_comment_response):
        """Test append_comment_to_issue returns the created comment dict."""
        # Arrange
        from github_client import build_github_client, append_comment_to_issue

        issue_number = 42
        expected_url = f"https://api.github.com/repos/{sample_owner}/{sample_repo}/issues/{issue_number}/comments"

        respx.post(expected_url).mock(return_value=httpx.Response(201, json=sample_comment_response))

        client = build_github_client(github_token)

        # Act
        try:
            result = append_comment_to_issue(
                client,
                sample_owner,
                sample_repo,
                issue_number=issue_number,
                body="Test comment",
            )
        finally:
            client.close()

        # Assert
        assert isinstance(result, dict)
        assert result["id"] == 987654321
        assert result["body"] == "New occurrence detected at 2024-01-16T08:00:00Z"
        assert "issuecomment" in result["html_url"]

    @respx.mock
    def test_append_comment_to_issue_uses_correct_issue_number(self, github_token, sample_owner, sample_repo, sample_comment_response):
        """Test append_comment_to_issue uses correct issue number in URL."""
        # Arrange
        from github_client import build_github_client, append_comment_to_issue

        issue_number = 999
        expected_url = f"https://api.github.com/repos/{sample_owner}/{sample_repo}/issues/{issue_number}/comments"

        comment_route = respx.post(expected_url).mock(return_value=httpx.Response(201, json=sample_comment_response))

        client = build_github_client(github_token)

        # Act
        try:
            result = append_comment_to_issue(
                client,
                sample_owner,
                sample_repo,
                issue_number=issue_number,
                body="Test comment",
            )
        finally:
            client.close()

        # Assert
        assert comment_route.called
        # Verify the URL contains the correct issue number
        request_url = str(comment_route.calls[0].request.url)
        assert f"/issues/{issue_number}/comments" in request_url


# =============================================================================
# Error Handling Tests
# =============================================================================


class TestGitHubClientErrorHandling:
    """Test error handling in github_client functions."""

    @respx.mock
    def test_find_existing_issue_handles_api_error_gracefully(self, github_token, sample_owner, sample_repo, sample_fingerprint):
        """Test find_existing_issue_by_fingerprint handles API errors."""
        # Arrange
        from github_client import build_github_client, find_existing_issue_by_fingerprint

        respx.get("https://api.github.com/search/issues").mock(return_value=httpx.Response(500, json={"message": "Internal Server Error"}))

        client = build_github_client(github_token)

        # Act & Assert - should raise an exception for 5xx errors
        try:
            with pytest.raises(httpx.HTTPStatusError):
                find_existing_issue_by_fingerprint(client, sample_owner, sample_repo, sample_fingerprint)
        finally:
            client.close()

    @respx.mock
    def test_create_issue_handles_validation_error(self, github_token, sample_owner, sample_repo):
        """Test create_issue handles validation errors from GitHub API."""
        # Arrange
        from github_client import build_github_client, create_issue

        error_response = {
            "message": "Validation Failed",
            "errors": [{"resource": "Issue", "code": "missing_field", "field": "title"}],
        }

        expected_url = f"https://api.github.com/repos/{sample_owner}/{sample_repo}/issues"
        respx.post(expected_url).mock(return_value=httpx.Response(422, json=error_response))

        client = build_github_client(github_token)

        # Act & Assert
        try:
            with pytest.raises(httpx.HTTPStatusError):
                create_issue(
                    client,
                    sample_owner,
                    sample_repo,
                    title="",
                    body="Test body",
                    labels=["bug"],
                )
        finally:
            client.close()

    @respx.mock
    def test_append_comment_handles_not_found_error(self, github_token, sample_owner, sample_repo):
        """Test append_comment_to_issue handles 404 errors for non-existent issues."""
        # Arrange
        from github_client import build_github_client, append_comment_to_issue

        non_existent_issue = 99999
        expected_url = f"https://api.github.com/repos/{sample_owner}/{sample_repo}/issues/{non_existent_issue}/comments"

        respx.post(expected_url).mock(return_value=httpx.Response(404, json={"message": "Not Found"}))

        client = build_github_client(github_token)

        # Act & Assert
        try:
            with pytest.raises(httpx.HTTPStatusError):
                append_comment_to_issue(
                    client,
                    sample_owner,
                    sample_repo,
                    issue_number=non_existent_issue,
                    body="Test comment",
                )
        finally:
            client.close()

    @respx.mock
    def test_create_issue_handles_rate_limit_error(self, github_token, sample_owner, sample_repo):
        """Test create_issue handles rate limit errors."""
        # Arrange
        from github_client import build_github_client, create_issue

        rate_limit_response = {
            "message": "API rate limit exceeded",
            "documentation_url": "https://docs.github.com/rest/overview/resources-in-the-rest-api#rate-limiting",
        }

        expected_url = f"https://api.github.com/repos/{sample_owner}/{sample_repo}/issues"
        respx.post(expected_url).mock(return_value=httpx.Response(403, json=rate_limit_response))

        client = build_github_client(github_token)

        # Act & Assert
        try:
            with pytest.raises(httpx.HTTPStatusError):
                create_issue(
                    client,
                    sample_owner,
                    sample_repo,
                    title="Test Issue",
                    body="Test body",
                    labels=["bug"],
                )
        finally:
            client.close()
