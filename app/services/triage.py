"""Service layer executing the LangGraph triage pipeline and HITL approvals."""

from __future__ import annotations

import uuid
from datetime import datetime, timezone

from app.agents.graph import build_triage_graph
from app.config import Settings, get_settings
from app.github.client import GitHubClient, format_pr_comment
from app.models.schemas import AgentAnalysisOutput, TriageReport, TriageRequest
from app.storage.db import TriageStore


class TriageService:
    """Coordinates LangGraph execution, persistence, and human approval."""

    def __init__(
        self,
        store: TriageStore | None = None,
        settings: Settings | None = None,
        graph=None,
    ) -> None:
        self.settings = settings or get_settings()
        self.store = store or TriageStore(self.settings.database_path)
        self.graph = graph or build_triage_graph(settings=self.settings)

    def create_queued_report(
        self, req: TriageRequest, delivery_id: str | None = None
    ) -> TriageReport:
        """Persist an initial queued TriageReport."""
        report = TriageReport(
            run_id=str(uuid.uuid4())[:12],
            repo=req.repo,
            pr_number=req.pr_number,
            branch=req.branch,
            commit_sha=req.commit_sha,
            status="queued",
        )
        self.store.save(report, delivery_id=delivery_id)
        return report

    def execute_triage(
        self,
        req: TriageRequest,
        run_id: str | None = None,
        delivery_id: str | None = None,
    ) -> TriageReport:
        """Run the full LangGraph workflow synchronously and persist results."""
        if run_id and (existing := self.store.get(run_id)):
            report = existing
        else:
            report = self.create_queued_report(req, delivery_id=delivery_id)

        report.status = "running"
        report.updated_at = datetime.now(timezone.utc).isoformat()
        self.store.save(report)

        try:
            final_state = self.graph.invoke({"request": req})
            analysis: AgentAnalysisOutput | None = final_state.get("analysis")
            report.baseline_sandbox = final_state.get("baseline_sandbox")
            report.verified_sandbox = final_state.get("verified_sandbox")
            report.patch_verified = bool(final_state.get("patch_verified", False))
            report.risk_assessment = final_state.get("risk_assessment")
            report.attempts = int(final_state.get("attempts", 0))
            report.prompt_tokens = int(final_state.get("prompt_tokens", 0))
            report.output_tokens = int(final_state.get("output_tokens", 0))
            report.latency_ms = int(final_state.get("latency_ms", 0))

            if analysis:
                report.summary = analysis.summary
                report.root_cause = analysis.root_cause
                report.findings = analysis.findings
                report.patch = analysis.patch
                report.confidence = analysis.confidence

            report.status = "awaiting_approval"
        except Exception as exc:
            report.status = "failed"
            report.error = str(exc)

        report.updated_at = datetime.now(timezone.utc).isoformat()
        self.store.save(report)
        return report

    def decide(
        self,
        run_id: str,
        approve: bool,
        post_to_github: bool = False,
        github_token: str | None = None,
    ) -> TriageReport:
        """Approve or reject a triage report, optionally posting to GitHub."""
        report = self.store.get(run_id)
        if not report:
            raise KeyError(f"Run '{run_id}' not found.")

        report.status = "approved" if approve else "rejected"
        report.updated_at = datetime.now(timezone.utc).isoformat()

        if approve and post_to_github:
            gh = GitHubClient(settings=self.settings, token=github_token)
            gh.post_pr_comment(
                repo=report.repo,
                pr_number=report.pr_number,
                body=format_pr_comment(report),
            )

        self.store.save(report)
        return report
