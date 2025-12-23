"""
GitHub Codebase Client for reading source files and searching code.

This module provides functions to interact with GitHub's API for:
- Reading source file contents
- Searching code in repositories
- Retrieving git commit history

All functions use httpx for HTTP requests with proper GitHub API authentication.
"""

import base64
from datetime import datetime, timedelta, timezone

import httpx
from loguru import logger as log


def build_codebase_client(github_token: str) -> httpx.Client:
    """
    Build an httpx client configured for GitHub API access.

    :param github_token: GitHub personal access token or app token
    :returns: Configured httpx.Client instance with proper headers
    """
    return httpx.Client(
        base_url="https://api.github.com",
        headers={
            "Authorization": f"Bearer {github_token}",
            "Accept": "application/vnd.github+json",
        },
    )


def read_source_file(
    client: httpx.Client,
    owner: str,
    repo: str,
    file_path: str,
    start_line: int | None = None,
    end_line: int | None = None,
) -> dict:
    """
    Read source file content from a GitHub repository.

    :param client: Configured httpx client from build_codebase_client
    :param owner: Repository owner (user or organization)
    :param repo: Repository name
    :param file_path: Path to the file within the repository
    :param start_line: Optional starting line number (1-indexed)
    :param end_line: Optional ending line number (inclusive)
    :returns: Dict with content, path, sha, html_url, and line info
    :raises httpx.HTTPStatusError: For server errors (5xx)
    """
    url = f"/repos/{owner}/{repo}/contents/{file_path}"

    log.debug(f"Reading source file: {owner}/{repo}/{file_path}")
    response = client.get(url)

    # Handle 404 as error dict, not exception
    if response.status_code == 404:
        log.warning(f"File not found: {owner}/{repo}/{file_path}")
        return {
            "error": "not_found",
            "message": f"File not found: {file_path}",
        }

    # Raise for other errors (5xx, etc.)
    response.raise_for_status()

    data = response.json()

    # Decode base64 content
    encoded_content = data.get("content", "")
    decoded_content = base64.b64decode(encoded_content).decode("utf-8")

    # Apply line slicing if requested
    result_content = decoded_content
    result_start_line = None
    result_end_line = None

    if start_line is not None or end_line is not None:
        lines = decoded_content.split("\n")
        # Convert to 0-indexed for slicing (lines are 1-indexed in the API)
        start_idx = (start_line - 1) if start_line else 0
        end_idx = end_line if end_line else len(lines)

        sliced_lines = lines[start_idx:end_idx]
        result_content = "\n".join(sliced_lines)
        result_start_line = start_line
        result_end_line = end_line

    result = {
        "content": result_content,
        "path": data.get("path", file_path),
        "sha": data.get("sha"),
        "html_url": data.get("html_url"),
    }

    if result_start_line is not None:
        result["start_line"] = result_start_line
    if result_end_line is not None:
        result["end_line"] = result_end_line

    log.debug(f"Successfully read {len(result_content)} chars from {file_path}")
    return result


def search_codebase(
    client: httpx.Client,
    owner: str,
    repo: str,
    query: str,
    file_pattern: str | None = None,
) -> dict:
    """
    Search for code patterns in a GitHub repository.

    :param client: Configured httpx client from build_codebase_client
    :param owner: Repository owner (user or organization)
    :param repo: Repository name
    :param query: Search query string
    :param file_pattern: Optional file pattern filter (e.g., "*.py")
    :returns: Dict with total_count and items from search results
    :raises httpx.HTTPStatusError: For rate limit (403) or server errors
    """
    # Build the search query
    q_parts = [query, f"repo:{owner}/{repo}"]

    # Handle file pattern - convert glob to extension
    if file_pattern:
        if file_pattern.startswith("*."):
            extension = file_pattern[2:]  # Remove "*."
            q_parts.append(f"extension:{extension}")
        else:
            q_parts.append(f"filename:{file_pattern}")

    q = " ".join(q_parts)

    log.debug(f"Searching codebase: {q}")
    response = client.get("/search/code", params={"q": q})

    # Raise for errors (403 rate limit, 5xx server errors)
    response.raise_for_status()

    return response.json()


def get_git_history(
    client: httpx.Client,
    owner: str,
    repo: str,
    file_path: str,
    since_days: int | None = None,
    limit: int | None = None,
) -> list[dict]:
    """
    Get git commit history for a file in a GitHub repository.

    :param client: Configured httpx client from build_codebase_client
    :param owner: Repository owner (user or organization)
    :param repo: Repository name
    :param file_path: Path to the file to get history for
    :param since_days: Optional number of days to look back
    :param limit: Optional maximum number of commits to return
    :returns: List of commit objects
    :raises httpx.HTTPStatusError: For server errors (5xx)
    """
    url = f"/repos/{owner}/{repo}/commits"

    params = {"path": file_path}

    # Add since parameter if specified
    if since_days is not None:
        since_date = datetime.now(timezone.utc) - timedelta(days=since_days)
        params["since"] = since_date.strftime("%Y-%m-%dT%H:%M:%SZ")

    # Add per_page parameter if limit specified
    if limit is not None:
        params["per_page"] = str(limit)

    log.debug(f"Getting git history for {file_path} with params: {params}")
    response = client.get(url, params=params)

    # Raise for server errors
    response.raise_for_status()

    return response.json()
