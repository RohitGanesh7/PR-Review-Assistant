"""Pydantic schemas for PR reviews, CI triage, sandbox runs, and evals."""

from __future__ import annotations

from datetime import datetime, timezone
from enum import Enum
from typing import Literal
from pydantic import BaseModel, Field


class Severity(str, Enum):
    CRITICAL = "critical"
    HIGH = "high"
    MEDIUM = "medium"
    LOW = "low"
    INFO = "info"


class FindingCategory(str, Enum):
    BUG = "bug"
    SECURITY = "security"
    EDGE_CASE = "edge_case"
    CI_FAILURE = "ci_failure"
    PERFORMANCE = "performance"


class ReviewFinding(BaseModel):
    """A single code review or CI failure finding."""

    file_path: str = Field(description="Relative path to the affected file.")
    line_start: int = Field(default=1, ge=1, description="Starting line number.")
    severity: Severity = Field(description="Issue severity.")
    category: FindingCategory = Field(description="Type of finding.")
    title: str = Field(description="Short summary of the issue.")
    explanation: str = Field(description="Detailed root-cause explanation.")
    suggested_fix: str = Field(default="", description="Actionable fix description.")


class PatchProposal(BaseModel):
    """Minimal unified diff or file replacement proposed by the debugger agent."""

    file_path: str = Field(description="Target file path relative to repo root.")
    original_snippet: str = Field(description="Exact existing code snippet to replace.")
    patched_snippet: str = Field(description="Replacement code snippet.")
    rationale: str = Field(description="Why this minimal patch resolves the root cause.")


class AgentAnalysisOutput(BaseModel):
    """Structured output returned by the Reviewer/Debugger LLM call."""

    summary: str = Field(description="Concise executive summary of the PR / CI triage.")
    root_cause: str = Field(description="Primary root cause of any failure or bug.")
    findings: list[ReviewFinding] = Field(default_factory=list)
    patch: PatchProposal | None = Field(
        default=None,
        description="Minimal patch to fix the root cause, or null if no code change needed.",
    )
    confidence: float = Field(ge=0.0, le=1.0, description="Confidence score 0.0-1.0.")


class SandboxRunResult(BaseModel):
    """Result of executing tests inside the isolated sandbox."""

    mode: Literal["docker", "local", "skipped"]
    command: str
    exit_code: int
    passed: bool
    stdout: str = ""
    stderr: str = ""
    duration_ms: int = 0


class TriageRequest(BaseModel):
    """Input payload for running PR review & CI triage."""

    repo: str = Field(default="local/demo", description="owner/repo slug.")
    pr_number: int = Field(default=1, ge=1)
    branch: str = Field(default="main")
    commit_sha: str = Field(default="HEAD")
    diff: str = Field(default="", description="Unified git diff.")
    ci_logs: str = Field(default="", description="Failed CI output logs.")
    files: dict[str, str] = Field(
        default_factory=dict,
        description="Map of relative file path -> file content for sandbox execution.",
    )
    test_command: str = Field(default="pytest -q", description="Test command to run.")
    source: Literal["webhook", "manual", "eval"] = "manual"


class RiskAssessment(BaseModel):
    """Deterministic PR risk and blast-radius assessment."""

    score: int = Field(ge=0, le=100, description="Risk score 0-100.")
    level: Literal["low", "medium", "high", "critical"] = "low"
    files_changed: int = 0
    lines_added: int = 0
    lines_removed: int = 0
    sensitive_areas: list[str] = Field(default_factory=list)
    reasons: list[str] = Field(default_factory=list)


class TriageReport(BaseModel):
    """Complete persisted report for a triage run."""

    run_id: str
    repo: str
    pr_number: int
    branch: str
    commit_sha: str
    status: Literal["queued", "running", "awaiting_approval", "approved", "rejected", "failed"]
    summary: str = ""
    root_cause: str = ""
    findings: list[ReviewFinding] = Field(default_factory=list)
    patch: PatchProposal | None = None
    confidence: float = 0.0
    baseline_sandbox: SandboxRunResult | None = None
    verified_sandbox: SandboxRunResult | None = None
    patch_verified: bool = False
    risk_assessment: RiskAssessment | None = None
    attempts: int = 0
    prompt_tokens: int = 0
    output_tokens: int = 0
    latency_ms: int = 0
    error: str = ""
    created_at: str = Field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
    updated_at: str = Field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
