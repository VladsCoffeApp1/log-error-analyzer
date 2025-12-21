"""
GitHub client module for interacting with the GitHub API.

Provides functions for:
- Building an authenticated httpx.Client for GitHub API
- Searching for existing issues by fingerprint
- Creating new issues
- Appending comments to existing issues
"""

import httpx


def build_github_client(token: str) -> httpx.Client:
    """
    Create an httpx.Client configured for GitHub API requests.

    :param token: GitHub personal access token or app token
    :returns: Configured httpx.Client with proper headers and base URL
    """
    return httpx.Client(
        base_url="https://api.github.com",
        headers={
            "Authorization": f"Bearer {token}",
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
        },
    )


def find_existing_issue_by_fingerprint(
    client: httpx.Client,
    owner: str,
    repo: str,
    fingerprint: str,
) -> dict | None:
    """
    Search for an existing open issue containing the specified fingerprint.

    :param client: Configured GitHub API client
    :param owner: Repository owner (user or organization)
    :param repo: Repository name
    :param fingerprint: Error fingerprint to search for
    :returns: First matching issue dict, or None if no match found
    :raises httpx.HTTPStatusError: If the API request fails
    """
    query = f'is:issue repo:{owner}/{repo} "{fingerprint}" state:open'
    response = client.get("/search/issues", params={"q": query})
    response.raise_for_status()
    data = response.json()
    items = data.get("items", [])
    return items[0] if items else None


def create_issue(
    client: httpx.Client,
    owner: str,
    repo: str,
    title: str,
    body: str,
    labels: list[str],
) -> dict:
    """
    Create a new issue in the specified repository.

    :param client: Configured GitHub API client
    :param owner: Repository owner (user or organization)
    :param repo: Repository name
    :param title: Issue title
    :param body: Issue body (markdown supported)
    :param labels: List of label names to apply
    :returns: Created issue dict from GitHub API
    :raises httpx.HTTPStatusError: If the API request fails
    """
    response = client.post(
        f"/repos/{owner}/{repo}/issues",
        json={"title": title, "body": body, "labels": labels},
    )
    response.raise_for_status()
    return response.json()


def append_comment_to_issue(
    client: httpx.Client,
    owner: str,
    repo: str,
    issue_number: int,
    body: str,
) -> dict:
    """
    Append a comment to an existing issue.

    :param client: Configured GitHub API client
    :param owner: Repository owner (user or organization)
    :param repo: Repository name
    :param issue_number: Issue number to comment on
    :param body: Comment body (markdown supported)
    :returns: Created comment dict from GitHub API
    :raises httpx.HTTPStatusError: If the API request fails
    """
    response = client.post(
        f"/repos/{owner}/{repo}/issues/{issue_number}/comments",
        json={"body": body},
    )
    response.raise_for_status()
    return response.json()
