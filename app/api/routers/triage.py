"""Triage execution, run history, HITL approvals, and eval routes."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from app.api.deps import get_optional_oauth_session, get_service
from app.models.schemas import TriageReport, TriageRequest
from evals.run_evals import EvalSummary, run_eval_suite

router = APIRouter(tags=["triage"])


class DecisionRequest(BaseModel):
    post_to_github: bool = False


@router.post("/triage", response_model=TriageReport)
def run_triage(req: TriageRequest) -> TriageReport:
    """Run synchronous PR review / CI triage."""
    return get_service().execute_triage(req)


@router.get("/runs", response_model=list[TriageReport])
def list_runs(limit: int = 50) -> list[TriageReport]:
    """List recent triage runs."""
    return get_service().store.list_runs(limit=limit)


@router.get("/runs/{run_id}", response_model=TriageReport)
def get_run(run_id: str) -> TriageReport:
    """Get a single triage run by ID."""
    report = get_service().store.get(run_id)
    if not report:
        raise HTTPException(status_code=404, detail="Run not found.")
    return report


@router.post("/runs/{run_id}/approve", response_model=TriageReport)
def approve_run(
    run_id: str,
    body: DecisionRequest | None = None,
    session: dict | None = Depends(get_optional_oauth_session),
) -> TriageReport:
    """Approve a triage report and optionally post the review to GitHub."""
    token = session["access_token"] if session else None
    try:
        return get_service().decide(
            run_id=run_id,
            approve=True,
            post_to_github=bool(body and body.post_to_github),
            github_token=token,
        )
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.post("/runs/{run_id}/reject", response_model=TriageReport)
def reject_run(run_id: str) -> TriageReport:
    """Reject a triage report."""
    try:
        return get_service().decide(run_id=run_id, approve=False)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.post("/evals/run", response_model=EvalSummary)
def trigger_evals() -> EvalSummary:
    """Run the benchmark evaluation suite and return aggregate metrics."""
    return run_eval_suite()
