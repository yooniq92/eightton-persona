"""GitHub API client."""

import logging
from typing import Any

import httpx
from github import Github, Auth
from github.Issue import Issue as GithubIssue
from github.Repository import Repository

logger = logging.getLogger(__name__)


class GitHubClient:
    """GitHub API client wrapper."""

    def __init__(self, token: str):
        """Initialize GitHub client with token."""
        self._token = token
        self._auth = Auth.Token(token)
        self._client = Github(auth=self._auth)

    @property
    def client(self) -> Github:
        """Get the PyGithub client."""
        return self._client

    def get_repo(self, repo_full_name: str) -> Repository:
        """Get a repository by full name (owner/repo)."""
        return self._client.get_repo(repo_full_name)

    def get_issue(self, repo_full_name: str, issue_number: int) -> GithubIssue:
        """Get an issue by repo and number."""
        repo = self.get_repo(repo_full_name)
        return repo.get_issue(issue_number)

    def get_issue_details(self, repo_full_name: str, issue_number: int) -> dict[str, Any]:
        """Get issue details as a dictionary."""
        issue = self.get_issue(repo_full_name, issue_number)
        return {
            "number": issue.number,
            "title": issue.title,
            "body": issue.body or "",
            "state": issue.state,
            "labels": [label.name for label in issue.labels],
            "assignees": [a.login for a in issue.assignees],
            "created_at": issue.created_at.isoformat() if issue.created_at else None,
            "updated_at": issue.updated_at.isoformat() if issue.updated_at else None,
            "html_url": issue.html_url,
        }

    def list_issues(
        self,
        repo_full_name: str,
        state: str = "open",
        labels: list[str] | None = None,
    ) -> list[dict[str, Any]]:
        """List issues for a repository."""
        repo = self.get_repo(repo_full_name)
        issues = repo.get_issues(state=state, labels=labels or [])
        return [
            {
                "number": issue.number,
                "title": issue.title,
                "state": issue.state,
                "labels": [label.name for label in issue.labels],
                "html_url": issue.html_url,
            }
            for issue in issues
        ]

    def get_user_info(self) -> dict[str, Any]:
        """Get authenticated user info."""
        user = self._client.get_user()
        return {
            "id": str(user.id),
            "login": user.login,
            "name": user.name,
            "avatar_url": user.avatar_url,
            "email": user.email,
        }

    async def exchange_code_for_token(
        self,
        code: str,
        client_id: str,
        client_secret: str,
    ) -> dict[str, str]:
        """Exchange OAuth code for access token."""
        async with httpx.AsyncClient() as client:
            response = await client.post(
                "https://github.com/login/oauth/access_token",
                data={
                    "client_id": client_id,
                    "client_secret": client_secret,
                    "code": code,
                },
                headers={"Accept": "application/json"},
            )
            response.raise_for_status()
            return response.json()

    def create_issue(
        self,
        repo_full_name: str,
        title: str,
        body: str,
        labels: list[str] | None = None,
    ) -> dict[str, Any]:
        """Create a new GitHub issue."""
        repo = self.get_repo(repo_full_name)
        label_objects = [repo.get_label(l) for l in labels] if labels else []
        issue = repo.create_issue(title=title, body=body, labels=label_objects)
        return {
            "number": issue.number,
            "title": issue.title,
            "body": issue.body or "",
            "state": issue.state,
            "labels": [label.name for label in issue.labels],
            "html_url": issue.html_url,
        }

    def update_issue_state(
        self,
        repo_full_name: str,
        issue_number: int,
        state: str,
    ) -> dict[str, Any]:
        """Update issue state (open/closed)."""
        issue = self.get_issue(repo_full_name, issue_number)
        issue.edit(state=state)
        return {
            "number": issue.number,
            "title": issue.title,
            "state": issue.state,
            "html_url": issue.html_url,
        }

    def update_issue_body(
        self,
        repo_full_name: str,
        issue_number: int,
        body: str,
    ) -> dict[str, Any]:
        """Update issue body content."""
        issue = self.get_issue(repo_full_name, issue_number)
        issue.edit(body=body)
        return {
            "number": issue.number,
            "title": issue.title,
            "body": issue.body or "",
            "html_url": issue.html_url,
        }

    def create_pull_request(
        self,
        repo: str,
        title: str,
        body: str,
        head: str,
        base: str,
    ) -> dict[str, Any]:
        """Create a pull request.
        
        NOTE: This only creates the PR. Merge must be done manually by a human.
        """
        repository = self.get_repo(repo)
        pr = repository.create_pull(
            title=title,
            body=body,
            head=head,
            base=base,
        )
        return {
            "number": pr.number,
            "title": pr.title,
            "html_url": pr.html_url,
            "state": pr.state,
            "head": pr.head.ref,
            "base": pr.base.ref,
        }

    def close(self):
        """Close the client connection."""
        self._client.close()
