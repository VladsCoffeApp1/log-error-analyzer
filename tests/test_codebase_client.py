"""
Tests for codebase_client module (TDD - written before implementation).

Tests the following functions:
- read_source_file: Reads file content from GitHub repository
- search_codebase: Searches for code patterns in repository
- get_git_history: Retrieves commit history for a file or path

These tests verify:
1. File content retrieval from GitHub Contents API
2. Line range slicing for source files
3. Error handling for missing files (404)
4. Code search functionality with GitHub Search API
5. File pattern filtering for searches
6. Git commit history retrieval
7. Date filtering for commit history
"""

import pytest
import httpx
import respx
import base64
from datetime import datetime, timezone, timedelta


# =============================================================================
# Fixtures
# =============================================================================


@pytest.fixture
def github_token():
    """Sample GitHub token for testing."""
    return "ghp_test_token_codebase_123"


@pytest.fixture
def sample_owner():
    """Sample repository owner."""
    return "TestOwner"


@pytest.fixture
def sample_repo():
    """Sample repository name."""
    return "test-repo"


@pytest.fixture
def sample_file_path():
    """Sample file path in repository."""
    return "app/main.py"


@pytest.fixture
def sample_file_content():
    """Sample file content (plain text)."""
    return """#!/usr/bin/env python3
\"\"\"Main application module.\"\"\"

import logging

logger = logging.getLogger(__name__)


def main():
    \"\"\"Entry point for the application.\"\"\"
    logger.info("Starting application")
    process_data()
    logger.info("Application finished")


def process_data():
    \"\"\"Process incoming data.\"\"\"
    data = fetch_data()
    result = transform(data)
    return result


def fetch_data():
    \"\"\"Fetch data from external source.\"\"\"
    return {"key": "value"}


def transform(data):
    \"\"\"Transform the data.\"\"\"
    return {k.upper(): v for k, v in data.items()}


if __name__ == "__main__":
    main()
"""


@pytest.fixture
def sample_file_content_base64(sample_file_content):
    """Sample file content as base64 encoded string."""
    return base64.b64encode(sample_file_content.encode("utf-8")).decode("utf-8")


@pytest.fixture
def sample_contents_api_response(sample_file_content_base64):
    """Sample GitHub Contents API response for a file."""
    return {
        "name": "main.py",
        "path": "app/main.py",
        "sha": "abc123def456789",
        "size": 512,
        "type": "file",
        "content": sample_file_content_base64,
        "encoding": "base64",
        "url": "https://api.github.com/repos/TestOwner/test-repo/contents/app/main.py",
        "html_url": "https://github.com/TestOwner/test-repo/blob/main/app/main.py",
        "git_url": "https://api.github.com/repos/TestOwner/test-repo/git/blobs/abc123def456789",
        "download_url": "https://raw.githubusercontent.com/TestOwner/test-repo/main/app/main.py",
    }


@pytest.fixture
def sample_search_response():
    """Sample GitHub Code Search API response."""
    return {
        "total_count": 2,
        "incomplete_results": False,
        "items": [
            {
                "name": "main.py",
                "path": "app/main.py",
                "sha": "abc123",
                "url": "https://api.github.com/repos/TestOwner/test-repo/contents/app/main.py",
                "html_url": "https://github.com/TestOwner/test-repo/blob/main/app/main.py",
                "repository": {
                    "id": 12345,
                    "name": "test-repo",
                    "full_name": "TestOwner/test-repo",
                },
                "text_matches": [
                    {
                        "object_url": "https://api.github.com/repos/TestOwner/test-repo/contents/app/main.py",
                        "object_type": "FileContent",
                        "property": "content",
                        "fragment": "def process_data():",
                        "matches": [{"text": "process_data", "indices": [4, 16]}],
                    }
                ],
            },
            {
                "name": "utils.py",
                "path": "app/utils.py",
                "sha": "def456",
                "url": "https://api.github.com/repos/TestOwner/test-repo/contents/app/utils.py",
                "html_url": "https://github.com/TestOwner/test-repo/blob/main/app/utils.py",
                "repository": {
                    "id": 12345,
                    "name": "test-repo",
                    "full_name": "TestOwner/test-repo",
                },
                "text_matches": [
                    {
                        "object_url": "https://api.github.com/repos/TestOwner/test-repo/contents/app/utils.py",
                        "object_type": "FileContent",
                        "property": "content",
                        "fragment": "def helper_process_data():",
                        "matches": [{"text": "process_data", "indices": [11, 23]}],
                    }
                ],
            },
        ],
    }


@pytest.fixture
def sample_commits_response():
    """Sample GitHub Commits API response."""
    return [
        {
            "sha": "abc123456789",
            "commit": {
                "author": {
                    "name": "Test Author",
                    "email": "test@example.com",
                    "date": "2024-01-15T10:30:00Z",
                },
                "committer": {
                    "name": "Test Author",
                    "email": "test@example.com",
                    "date": "2024-01-15T10:30:00Z",
                },
                "message": "Fix bug in data processing",
                "url": "https://api.github.com/repos/TestOwner/test-repo/git/commits/abc123456789",
            },
            "url": "https://api.github.com/repos/TestOwner/test-repo/commits/abc123456789",
            "html_url": "https://github.com/TestOwner/test-repo/commit/abc123456789",
            "author": {"login": "testauthor", "id": 12345},
        },
        {
            "sha": "def987654321",
            "commit": {
                "author": {
                    "name": "Another Author",
                    "email": "another@example.com",
                    "date": "2024-01-10T08:00:00Z",
                },
                "committer": {
                    "name": "Another Author",
                    "email": "another@example.com",
                    "date": "2024-01-10T08:00:00Z",
                },
                "message": "Add new feature for data transformation",
                "url": "https://api.github.com/repos/TestOwner/test-repo/git/commits/def987654321",
            },
            "url": "https://api.github.com/repos/TestOwner/test-repo/commits/def987654321",
            "html_url": "https://github.com/TestOwner/test-repo/commit/def987654321",
            "author": {"login": "anotherauthor", "id": 67890},
        },
    ]


# =============================================================================
# read_source_file Tests
# =============================================================================


class TestReadSourceFile:
    """Test read_source_file function."""

    @respx.mock
    def test_read_source_file_returns_content(
        self,
        github_token,
        sample_owner,
        sample_repo,
        sample_file_path,
        sample_file_content,
        sample_contents_api_response,
    ):
        """Test read_source_file returns file content from GitHub API."""
        # Arrange
        from codebase_client import build_codebase_client, read_source_file

        expected_url = f"https://api.github.com/repos/{sample_owner}/{sample_repo}/contents/{sample_file_path}"

        respx.get(expected_url).mock(
            return_value=httpx.Response(200, json=sample_contents_api_response)
        )

        client = build_codebase_client(github_token)

        # Act
        try:
            result = read_source_file(client, sample_owner, sample_repo, sample_file_path)
        finally:
            client.close()

        # Assert
        assert isinstance(result, dict)
        assert "content" in result
        assert "#!/usr/bin/env python3" in result["content"]
        assert "def main():" in result["content"]
        assert "def process_data():" in result["content"]

    @respx.mock
    def test_read_source_file_with_line_range(
        self,
        github_token,
        sample_owner,
        sample_repo,
        sample_file_path,
        sample_contents_api_response,
    ):
        """Test read_source_file returns only specified line range."""
        # Arrange
        from codebase_client import build_codebase_client, read_source_file

        expected_url = f"https://api.github.com/repos/{sample_owner}/{sample_repo}/contents/{sample_file_path}"

        respx.get(expected_url).mock(
            return_value=httpx.Response(200, json=sample_contents_api_response)
        )

        client = build_codebase_client(github_token)

        # Act - request lines 10-15 (main function)
        try:
            result = read_source_file(
                client, sample_owner, sample_repo, sample_file_path, start_line=10, end_line=15
            )
        finally:
            client.close()

        # Assert
        assert isinstance(result, dict)
        assert "content" in result
        # The sliced content should have exactly the lines requested
        lines = result["content"].strip().split("\n")
        assert len(lines) <= 6  # Lines 10-15 = 6 lines max
        # Should contain main function content (around lines 10-15)
        assert "start_line" in result
        assert "end_line" in result
        assert result["start_line"] == 10
        assert result["end_line"] == 15

    @respx.mock
    def test_read_source_file_not_found_returns_error(
        self,
        github_token,
        sample_owner,
        sample_repo,
    ):
        """Test read_source_file returns error dict for missing file (404)."""
        # Arrange
        from codebase_client import build_codebase_client, read_source_file

        non_existent_path = "app/nonexistent.py"
        expected_url = f"https://api.github.com/repos/{sample_owner}/{sample_repo}/contents/{non_existent_path}"

        respx.get(expected_url).mock(
            return_value=httpx.Response(404, json={"message": "Not Found"})
        )

        client = build_codebase_client(github_token)

        # Act
        try:
            result = read_source_file(client, sample_owner, sample_repo, non_existent_path)
        finally:
            client.close()

        # Assert - should return error dict, not raise exception
        assert isinstance(result, dict)
        assert "error" in result
        assert result["error"] == "not_found"
        assert "message" in result

    @respx.mock
    def test_read_source_file_returns_metadata(
        self,
        github_token,
        sample_owner,
        sample_repo,
        sample_file_path,
        sample_contents_api_response,
    ):
        """Test read_source_file includes file metadata in response."""
        # Arrange
        from codebase_client import build_codebase_client, read_source_file

        expected_url = f"https://api.github.com/repos/{sample_owner}/{sample_repo}/contents/{sample_file_path}"

        respx.get(expected_url).mock(
            return_value=httpx.Response(200, json=sample_contents_api_response)
        )

        client = build_codebase_client(github_token)

        # Act
        try:
            result = read_source_file(client, sample_owner, sample_repo, sample_file_path)
        finally:
            client.close()

        # Assert
        assert "path" in result
        assert result["path"] == sample_file_path
        assert "sha" in result
        assert "html_url" in result


# =============================================================================
# search_codebase Tests
# =============================================================================


class TestSearchCodebase:
    """Test search_codebase function."""

    @respx.mock
    def test_search_codebase_returns_matches(
        self,
        github_token,
        sample_owner,
        sample_repo,
        sample_search_response,
    ):
        """Test search_codebase returns matching files from GitHub Code Search API."""
        # Arrange
        from codebase_client import build_codebase_client, search_codebase

        search_query = "process_data"

        respx.get("https://api.github.com/search/code").mock(
            return_value=httpx.Response(200, json=sample_search_response)
        )

        client = build_codebase_client(github_token)

        # Act
        try:
            result = search_codebase(client, sample_owner, sample_repo, search_query)
        finally:
            client.close()

        # Assert
        assert isinstance(result, dict)
        assert "total_count" in result
        assert result["total_count"] == 2
        assert "items" in result
        assert len(result["items"]) == 2
        assert result["items"][0]["path"] == "app/main.py"
        assert result["items"][1]["path"] == "app/utils.py"

    @respx.mock
    def test_search_codebase_with_file_pattern(
        self,
        github_token,
        sample_owner,
        sample_repo,
        sample_search_response,
    ):
        """Test search_codebase passes file pattern filter to API."""
        # Arrange
        from codebase_client import build_codebase_client, search_codebase

        search_query = "process_data"
        file_pattern = "*.py"

        search_route = respx.get("https://api.github.com/search/code").mock(
            return_value=httpx.Response(200, json=sample_search_response)
        )

        client = build_codebase_client(github_token)

        # Act
        try:
            result = search_codebase(
                client, sample_owner, sample_repo, search_query, file_pattern=file_pattern
            )
        finally:
            client.close()

        # Assert
        assert search_route.called
        request = search_route.calls[0].request
        query_param = str(request.url.params.get("q"))
        # Verify the query includes the file extension filter
        assert f"repo:{sample_owner}/{sample_repo}" in query_param
        assert "extension:py" in query_param or "filename:*.py" in query_param

    @respx.mock
    def test_search_codebase_constructs_correct_query(
        self,
        github_token,
        sample_owner,
        sample_repo,
        sample_search_response,
    ):
        """Test search_codebase constructs proper GitHub search query."""
        # Arrange
        from codebase_client import build_codebase_client, search_codebase

        search_query = "ImportError"

        search_route = respx.get("https://api.github.com/search/code").mock(
            return_value=httpx.Response(200, json=sample_search_response)
        )

        client = build_codebase_client(github_token)

        # Act
        try:
            result = search_codebase(client, sample_owner, sample_repo, search_query)
        finally:
            client.close()

        # Assert
        assert search_route.called
        request = search_route.calls[0].request
        query_param = str(request.url.params.get("q"))
        assert f"repo:{sample_owner}/{sample_repo}" in query_param
        assert "ImportError" in query_param

    @respx.mock
    def test_search_codebase_returns_empty_for_no_matches(
        self,
        github_token,
        sample_owner,
        sample_repo,
    ):
        """Test search_codebase returns empty results when no matches found."""
        # Arrange
        from codebase_client import build_codebase_client, search_codebase

        empty_response = {
            "total_count": 0,
            "incomplete_results": False,
            "items": [],
        }

        respx.get("https://api.github.com/search/code").mock(
            return_value=httpx.Response(200, json=empty_response)
        )

        client = build_codebase_client(github_token)

        # Act
        try:
            result = search_codebase(client, sample_owner, sample_repo, "nonexistent_function_xyz")
        finally:
            client.close()

        # Assert
        assert result["total_count"] == 0
        assert result["items"] == []


# =============================================================================
# get_git_history Tests
# =============================================================================


class TestGetGitHistory:
    """Test get_git_history function."""

    @respx.mock
    def test_get_git_history_returns_commits(
        self,
        github_token,
        sample_owner,
        sample_repo,
        sample_file_path,
        sample_commits_response,
    ):
        """Test get_git_history returns commit history for a file."""
        # Arrange
        from codebase_client import build_codebase_client, get_git_history

        expected_url = f"https://api.github.com/repos/{sample_owner}/{sample_repo}/commits"

        respx.get(expected_url).mock(
            return_value=httpx.Response(200, json=sample_commits_response)
        )

        client = build_codebase_client(github_token)

        # Act
        try:
            result = get_git_history(client, sample_owner, sample_repo, sample_file_path)
        finally:
            client.close()

        # Assert
        assert isinstance(result, list)
        assert len(result) == 2
        assert result[0]["sha"] == "abc123456789"
        assert result[0]["commit"]["message"] == "Fix bug in data processing"
        assert result[1]["sha"] == "def987654321"

    @respx.mock
    def test_get_git_history_filters_by_since_days(
        self,
        github_token,
        sample_owner,
        sample_repo,
        sample_file_path,
        sample_commits_response,
    ):
        """Test get_git_history filters commits by since_days parameter."""
        # Arrange
        from codebase_client import build_codebase_client, get_git_history
        from freezegun import freeze_time

        expected_url = f"https://api.github.com/repos/{sample_owner}/{sample_repo}/commits"

        commits_route = respx.get(expected_url).mock(
            return_value=httpx.Response(200, json=sample_commits_response)
        )

        client = build_codebase_client(github_token)

        # Act - filter to last 7 days
        try:
            with freeze_time("2024-01-16T12:00:00Z"):
                result = get_git_history(
                    client, sample_owner, sample_repo, sample_file_path, since_days=7
                )
        finally:
            client.close()

        # Assert
        assert commits_route.called
        request = commits_route.calls[0].request
        # Verify the 'since' parameter is passed to the API
        since_param = request.url.params.get("since")
        assert since_param is not None
        # The since date should be approximately 7 days before 2024-01-16
        assert "2024-01-09" in since_param

    @respx.mock
    def test_get_git_history_passes_path_parameter(
        self,
        github_token,
        sample_owner,
        sample_repo,
        sample_file_path,
        sample_commits_response,
    ):
        """Test get_git_history passes path parameter to filter commits."""
        # Arrange
        from codebase_client import build_codebase_client, get_git_history

        expected_url = f"https://api.github.com/repos/{sample_owner}/{sample_repo}/commits"

        commits_route = respx.get(expected_url).mock(
            return_value=httpx.Response(200, json=sample_commits_response)
        )

        client = build_codebase_client(github_token)

        # Act
        try:
            result = get_git_history(client, sample_owner, sample_repo, sample_file_path)
        finally:
            client.close()

        # Assert
        assert commits_route.called
        request = commits_route.calls[0].request
        path_param = request.url.params.get("path")
        assert path_param == sample_file_path

    @respx.mock
    def test_get_git_history_returns_empty_for_new_file(
        self,
        github_token,
        sample_owner,
        sample_repo,
    ):
        """Test get_git_history returns empty list for file with no commits."""
        # Arrange
        from codebase_client import build_codebase_client, get_git_history

        expected_url = f"https://api.github.com/repos/{sample_owner}/{sample_repo}/commits"

        respx.get(expected_url).mock(
            return_value=httpx.Response(200, json=[])
        )

        client = build_codebase_client(github_token)

        # Act
        try:
            result = get_git_history(client, sample_owner, sample_repo, "new_file.py")
        finally:
            client.close()

        # Assert
        assert result == []

    @respx.mock
    def test_get_git_history_limits_results(
        self,
        github_token,
        sample_owner,
        sample_repo,
        sample_file_path,
        sample_commits_response,
    ):
        """Test get_git_history respects limit parameter."""
        # Arrange
        from codebase_client import build_codebase_client, get_git_history

        expected_url = f"https://api.github.com/repos/{sample_owner}/{sample_repo}/commits"

        commits_route = respx.get(expected_url).mock(
            return_value=httpx.Response(200, json=sample_commits_response)
        )

        client = build_codebase_client(github_token)

        # Act - limit to 10 commits (per_page parameter)
        try:
            result = get_git_history(
                client, sample_owner, sample_repo, sample_file_path, limit=10
            )
        finally:
            client.close()

        # Assert
        assert commits_route.called
        request = commits_route.calls[0].request
        per_page_param = request.url.params.get("per_page")
        assert per_page_param == "10"


# =============================================================================
# build_codebase_client Tests
# =============================================================================


class TestBuildCodebaseClient:
    """Test build_codebase_client function."""

    def test_build_codebase_client_returns_httpx_client(self, github_token):
        """Test build_codebase_client returns an httpx.Client instance."""
        # Arrange & Act
        from codebase_client import build_codebase_client

        client = build_codebase_client(github_token)

        # Assert
        try:
            assert isinstance(client, httpx.Client)
        finally:
            client.close()

    def test_build_codebase_client_sets_correct_base_url(self, github_token):
        """Test build_codebase_client sets base_url to GitHub API."""
        # Arrange & Act
        from codebase_client import build_codebase_client

        client = build_codebase_client(github_token)

        # Assert
        try:
            assert str(client.base_url) == "https://api.github.com"
        finally:
            client.close()

    def test_build_codebase_client_sets_authorization_header(self, github_token):
        """Test build_codebase_client sets Authorization header with Bearer token."""
        # Arrange & Act
        from codebase_client import build_codebase_client

        client = build_codebase_client(github_token)

        # Assert
        try:
            auth_header = client.headers.get("Authorization")
            assert auth_header == f"Bearer {github_token}"
        finally:
            client.close()

    def test_build_codebase_client_sets_accept_header(self, github_token):
        """Test build_codebase_client sets Accept header for GitHub API."""
        # Arrange & Act
        from codebase_client import build_codebase_client

        client = build_codebase_client(github_token)

        # Assert
        try:
            accept_header = client.headers.get("Accept")
            assert accept_header == "application/vnd.github+json"
        finally:
            client.close()


# =============================================================================
# Error Handling Tests
# =============================================================================


class TestCodebaseClientErrorHandling:
    """Test error handling in codebase_client functions."""

    @respx.mock
    def test_search_codebase_handles_rate_limit(
        self,
        github_token,
        sample_owner,
        sample_repo,
    ):
        """Test search_codebase handles rate limit errors."""
        # Arrange
        from codebase_client import build_codebase_client, search_codebase

        rate_limit_response = {
            "message": "API rate limit exceeded",
            "documentation_url": "https://docs.github.com/rest/overview/resources-in-the-rest-api#rate-limiting",
        }

        respx.get("https://api.github.com/search/code").mock(
            return_value=httpx.Response(403, json=rate_limit_response)
        )

        client = build_codebase_client(github_token)

        # Act & Assert
        try:
            with pytest.raises(httpx.HTTPStatusError):
                search_codebase(client, sample_owner, sample_repo, "test_query")
        finally:
            client.close()

    @respx.mock
    def test_get_git_history_handles_server_error(
        self,
        github_token,
        sample_owner,
        sample_repo,
        sample_file_path,
    ):
        """Test get_git_history handles server errors."""
        # Arrange
        from codebase_client import build_codebase_client, get_git_history

        expected_url = f"https://api.github.com/repos/{sample_owner}/{sample_repo}/commits"

        respx.get(expected_url).mock(
            return_value=httpx.Response(500, json={"message": "Internal Server Error"})
        )

        client = build_codebase_client(github_token)

        # Act & Assert
        try:
            with pytest.raises(httpx.HTTPStatusError):
                get_git_history(client, sample_owner, sample_repo, sample_file_path)
        finally:
            client.close()

    @respx.mock
    def test_read_source_file_handles_server_error(
        self,
        github_token,
        sample_owner,
        sample_repo,
        sample_file_path,
    ):
        """Test read_source_file handles server errors (not 404)."""
        # Arrange
        from codebase_client import build_codebase_client, read_source_file

        expected_url = f"https://api.github.com/repos/{sample_owner}/{sample_repo}/contents/{sample_file_path}"

        respx.get(expected_url).mock(
            return_value=httpx.Response(500, json={"message": "Internal Server Error"})
        )

        client = build_codebase_client(github_token)

        # Act & Assert - 500 errors should raise, unlike 404
        try:
            with pytest.raises(httpx.HTTPStatusError):
                read_source_file(client, sample_owner, sample_repo, sample_file_path)
        finally:
            client.close()
