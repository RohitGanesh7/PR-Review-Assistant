"""GitHub webhook ingestion router."""

from __future__ import annotations

from fastapi import APIRouter, BackgroundTasks, Header, HTTPException, Request

from app.api.deps import get_service
from app.config import get_settings
from app.github.client import GitHubClient, verify_webhook_signature
from app.models.schemas import TriageRequest

router = APIRouter(prefix="/webhooks", tags=["webhooks"])


@router.post("/github")
async def github_webhook(
    request: Request,
    background_tasks: BackgroundTasks,
    x_hub_signature_256: str | None = Header(default=None),
    x_github_event: str = Header(default="ping"),
    x_github_delivery: str = Header(default=""),
) -> dict:
    """Verify GitHub HMAC-SHA256 signature, deduplicate, and enqueue triage."""
    cfg = get_settings()
    body = await request.body()

    if not verify_webhook_signature(cfg.github_webhook_secret, body, x_hub_signature_256):
        raise HTTPException(status_code=401, detail="Invalid webhook signature.")

    if x_github_event == "ping":
        return {"status": "pong"}

    svc = get_service()
    if x_github_delivery and svc.store.has_delivery(x_github_delivery):
        return {"status": "duplicate_ignored", "delivery_id": x_github_delivery}

    payload = await request.json()
    if x_github_event == "pull_request":
        action = payload.get("action")
        if action not in ("opened", "synchronize", "reopened"):
            return {"status": "ignored", "reason": f"PR action '{action}' ignored"}
        pr = payload.get("pull_request", {})
        repo = payload.get("repository", {}).get("full_name", "unknown/repo")
        pr_number = int(pr.get("number", 1))
        branch = pr.get("head", {}).get("ref", "main")
        commit_sha = pr.get("head", {}).get("sha", "HEAD")

        diff = ""
        if cfg.github_token:
            try:
                diff = GitHubClient(cfg).fetch_pr_diff(repo, pr_number)
            except Exception:
                diff = ""

        req = TriageRequest(
            repo=repo,
            pr_number=pr_number,
            branch=branch,
            commit_sha=commit_sha,
            diff=diff,
            source="webhook",
        )
    elif x_github_event == "workflow_run":
        wf = payload.get("workflow_run", {})
        if wf.get("conclusion") != "failure":
            return {"status": "ignored", "reason": "workflow_run did not fail"}
        repo = payload.get("repository", {}).get("full_name", "unknown/repo")
        prs = wf.get("pull_requests") or []
        pr_number = int(prs[0].get("number", 1)) if prs else 1
        req = TriageRequest(
            repo=repo,
            pr_number=pr_number,
            branch=wf.get("head_branch", "main"),
            commit_sha=wf.get("head_sha", "HEAD"),
            ci_logs=f"Workflow '{wf.get('name')}' failed at {wf.get('html_url')}",
            source="webhook",
        )
    else:
        return {"status": "ignored", "reason": f"Unsupported event '{x_github_event}'"}

    queued = svc.create_queued_report(req, delivery_id=x_github_delivery or None)
    background_tasks.add_task(svc.execute_triage, req, queued.run_id)
    return {"status": "queued", "run_id": queued.run_id}
