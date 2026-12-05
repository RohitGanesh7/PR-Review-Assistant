"""GitHub repository, PR listing, and 1-click PR triage routes."""

from __future__ import annotations

from fastapi import APIRouter, Depends
from pydantic import BaseModel

from app.api.deps import get_service, require_github_token
from app.config import get_settings
from app.github.client import GitHubClient
from app.models.schemas import TriageReport, TriageRequest

router = APIRouter(prefix="/github", tags=["github"])


class GitHubTriagePRRequest(BaseModel):
    repo: str
    pr_number: int
    branch: str = "main"
    test_command: str = "pytest -q"
    ci_logs: str = ""


@router.get("/repos")
def list_repos(token: str = Depends(require_github_token)) -> list[dict]:
    """List repositories for the signed-in GitHub user."""
    return GitHubClient(settings=get_settings(), token=token).list_user_repos()


@router.get("/repos/{owner}/{repo}/pulls")
def list_pulls(
    owner: str,
    repo: str,
    token: str = Depends(require_github_token),
) -> list[dict]:
    """List open pull requests for a repository."""
    return GitHubClient(settings=get_settings(), token=token).list_pull_requests(f"{owner}/{repo}")


@router.post("/triage-pr", response_model=TriageReport)
def triage_github_pr(
    body: GitHubTriagePRRequest,
    token: str = Depends(require_github_token),
) -> TriageReport:
    """Fetch PR diff + changed files via OAuth token and run the triage agent."""
    gh = GitHubClient(settings=get_settings(), token=token)
    diff = gh.fetch_pr_diff(body.repo, body.pr_number)
    files = gh.fetch_pr_files(body.repo, body.pr_number)

    req = TriageRequest(
        repo=body.repo,
        pr_number=body.pr_number,
        branch=body.branch,
        diff=diff,
        ci_logs=body.ci_logs,
        files=files,
        test_command=body.test_command,
        source="manual",
    )
    return get_service().execute_triage(req)
