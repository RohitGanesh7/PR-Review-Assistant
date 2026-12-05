"""GitHub REST API client and HMAC-SHA256 webhook signature verification."""

from __future__ import annotations

import base64
import hashlib
import hmac

import httpx

from app.config import Settings, get_settings
from app.models.schemas import TriageReport

GITHUB_API_BASE = "https://api.github.com"


def verify_webhook_signature(secret: str, payload_body: bytes, signature_header: str | None) -> bool:
    """Verify GitHub X-Hub-Signature-256 header in constant time."""
    if not secret or not signature_header:
        return False
    if not signature_header.startswith("sha256="):
        return False
    expected = "sha256=" + hmac.new(
        secret.encode("utf-8"),
        payload_body,
        hashlib.sha256,
    ).hexdigest()
    return hmac.compare_digest(expected, signature_header)


def format_pr_comment(report: TriageReport) -> str:
    """Render a TriageReport as a concise GitHub Markdown PR review comment."""
    badge = "Verified in Sandbox" if report.patch_verified else "Needs Human Review"
    lines = [
        f"## Automated PR & CI Triage (`{badge}`)",
        "",
        f"**Summary:** {report.summary}",
        f"**Root Cause:** {report.root_cause}",
        f"**Confidence:** `{report.confidence:.0%}` | **Attempts:** `{report.attempts}`",
        "",
    ]
    if report.findings:
        lines.append("### Findings")
        for f in report.findings:
            lines.append(
                f"- **[{f.severity.value.upper()}]** `{f.file_path}:{f.line_start}` "
                f"({f.category.value}) — **{f.title}**: {f.explanation}"
            )
        lines.append("")

    if report.patch:
        lines.extend(
            [
                f"### Proposed Minimal Patch (`{report.patch.file_path}`)",
                f"_{report.patch.rationale}_",
                "",
                "```diff",
                *[f"- {line}" for line in report.patch.original_snippet.splitlines()],
                *[f"+ {line}" for line in report.patch.patched_snippet.splitlines()],
                "```",
            ]
        )
    return "\n".join(lines)


class GitHubClient:
    """GitHub API client supporting per-user OAuth tokens or a fallback PAT."""

    def __init__(self, settings: Settings | None = None, token: str | None = None) -> None:
        self.settings = settings or get_settings()
        self.token = token or self.settings.github_token

    def _headers(self, accept: str = "application/vnd.github+json") -> dict[str, str]:
        headers = {
            "Accept": accept,
            "X-GitHub-Api-Version": "2022-11-28",
        }
        if self.token:
            headers["Authorization"] = f"Bearer {self.token}"
        return headers

    def list_user_repos(self, per_page: int = 30) -> list[dict]:
        """List repositories accessible to the authenticated user."""
        url = f"{GITHUB_API_BASE}/user/repos"
        with httpx.Client(timeout=20.0) as client:
            resp = client.get(
                url,
                headers=self._headers(),
                params={"sort": "updated", "per_page": per_page},
            )
            resp.raise_for_status()
            return [
                {
                    "full_name": r["full_name"],
                    "private": r["private"],
                    "default_branch": r["default_branch"],
                }
                for r in resp.json()
            ]

    def list_pull_requests(self, repo: str, state: str = "open") -> list[dict]:
        """List pull requests for a repository."""
        url = f"{GITHUB_API_BASE}/repos/{repo}/pulls"
        with httpx.Client(timeout=20.0) as client:
            resp = client.get(
                url,
                headers=self._headers(),
                params={"state": state, "per_page": 25},
            )
            resp.raise_for_status()
            return [
                {
                    "number": pr["number"],
                    "title": pr["title"],
                    "branch": pr["head"]["ref"],
                    "sha": pr["head"]["sha"],
                    "author": pr["user"]["login"],
                }
                for pr in resp.json()
            ]

    def fetch_pr_diff(self, repo: str, pr_number: int) -> str:
        """Fetch unified diff for a pull request."""
        url = f"{GITHUB_API_BASE}/repos/{repo}/pulls/{pr_number}"
        with httpx.Client(timeout=20.0, follow_redirects=True) as client:
            resp = client.get(url, headers=self._headers("application/vnd.github.v3.diff"))
            resp.raise_for_status()
            return resp.text

    def fetch_pr_files(self, repo: str, pr_number: int, max_files: int = 12) -> dict[str, str]:
        """Fetch PR metadata and contents of changed text files at head SHA."""
        with httpx.Client(timeout=20.0) as client:
            pr_resp = client.get(
                f"{GITHUB_API_BASE}/repos/{repo}/pulls/{pr_number}",
                headers=self._headers(),
            )
            pr_resp.raise_for_status()
            head_sha = pr_resp.json()["head"]["sha"]

            files_resp = client.get(
                f"{GITHUB_API_BASE}/repos/{repo}/pulls/{pr_number}/files",
                headers=self._headers(),
                params={"per_page": max_files},
            )
            files_resp.raise_for_status()

            contents: dict[str, str] = {}
            for item in files_resp.json():
                filename = item["filename"]
                if item.get("status") == "removed":
                    continue
                content_resp = client.get(
                    f"{GITHUB_API_BASE}/repos/{repo}/contents/{filename}",
                    headers=self._headers(),
                    params={"ref": head_sha},
                )
                if content_resp.status_code == 200:
                    data = content_resp.json()
                    if data.get("encoding") == "base64" and data.get("content"):
                        try:
                            contents[filename] = base64.b64decode(data["content"]).decode("utf-8")
                        except UnicodeDecodeError:
                            pass
            return contents

    def post_pr_comment(self, repo: str, pr_number: int, body: str) -> dict:
        """Post an issue/PR comment (called only after human approval)."""
        if not self.token:
            raise RuntimeError("No GitHub token available. Connect GitHub via OAuth first.")
        url = f"{GITHUB_API_BASE}/repos/{repo}/issues/{pr_number}/comments"
        with httpx.Client(timeout=20.0) as client:
            resp = client.post(url, headers=self._headers(), json={"body": body})
            resp.raise_for_status()
            return resp.json()
