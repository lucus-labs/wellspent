"""A small GitHub API client. Any error or odd response stops the caller."""

from __future__ import annotations

import json
import os
import urllib.error
import urllib.request
from typing import Any


class GitHubError(Exception):
    """GitHub couldn't give a complete answer, so nothing may be approved from it."""


class GitHub:
    def __init__(self, token: str, repo: str, api_url: str) -> None:
        if not token:
            raise GitHubError("GITHUB_TOKEN is not set.")
        self.repo = repo
        self._token = token
        self.api_url = api_url.rstrip("/")

    @classmethod
    def from_environment(cls) -> GitHub:
        return cls(
            os.environ.get("GITHUB_TOKEN", ""),
            os.environ["GITHUB_REPOSITORY"],
            os.environ.get("GITHUB_API_URL", "https://api.github.com"),
        )

    def request(self, method: str, path: str, body: Any = None) -> Any:
        request = urllib.request.Request(
            f"{self.api_url}{path}",
            method=method,
            data=None if body is None else json.dumps(body).encode(),
            headers={
                "Accept": "application/vnd.github+json",
                "Authorization": f"Bearer {self._token}",
                "Content-Type": "application/json",
                "X-GitHub-Api-Version": "2022-11-28",
            },
        )
        try:
            with urllib.request.urlopen(request, timeout=30) as response:
                content = response.read()
            return json.loads(content) if content else None
        except urllib.error.HTTPError as error:
            raise GitHubError(f"{method} {path} returned {error.code}.") from error
        except (OSError, ValueError) as error:
            # The error's text can include the token or the whole answer.
            name = type(error).__name__
            raise GitHubError(f"{method} {path} failed: {name}.") from None

    def get(self, path: str) -> dict[str, Any]:
        """Read one object from the repository."""
        result = self.request("GET", f"/repos/{self.repo}{path}")
        if not isinstance(result, dict):
            raise GitHubError(f"GET {path} did not return an object.")
        return result

    def get_all(self, path: str) -> list[dict[str, Any]]:
        """Read every page of a list from the repository."""
        joiner = "&" if "?" in path else "?"
        items: list[dict[str, Any]] = []
        for page in range(1, 101):
            result = self.request(
                "GET", f"/repos/{self.repo}{path}{joiner}per_page=100&page={page}"
            )
            if not isinstance(result, list):
                raise GitHubError(f"GET {path} did not return a list.")
            items += result
            if len(result) < 100:
                return items
        raise GitHubError(f"GET {path} has too many pages to read completely.")

    def issue_last_edited(self, number: int) -> str | None:
        """Return when an issue's body was last edited. REST doesn't expose this."""
        owner, name = self.repo.split("/")
        return self._last_edited(
            f"issue #{number}",
            "query($owner:String!,$name:String!,$number:Int!)"
            "{repository(owner:$owner,name:$name)"
            "{issue(number:$number){lastEditedAt}}}",
            {"owner": owner, "name": name, "number": number},
            "repository",
            "issue",
        )

    def comment_last_edited(self, node_id: str) -> str | None:
        """Return when a comment was last edited, however soon after it was posted."""
        return self._last_edited(
            "a comment",
            "query($id:ID!){node(id:$id){...on IssueComment{lastEditedAt}}}",
            {"id": node_id},
            "node",
        )

    def _last_edited(
        self, what: str, query: str, variables: dict[str, Any], *keys: str
    ) -> str | None:
        result = self.request(
            "POST", "/graphql", {"query": query, "variables": variables}
        )
        try:
            if result.get("errors"):
                raise GitHubError(f"Could not read edits to {what}.")
            item = result["data"]
            for key in keys:
                item = item[key]
            edited: str | None = item["lastEditedAt"]
        except (AttributeError, KeyError, TypeError) as error:
            raise GitHubError(f"Could not read edits to {what}.") from error
        return edited
