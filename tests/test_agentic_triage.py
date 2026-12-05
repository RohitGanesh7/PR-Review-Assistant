"""Unit and integration tests for the PR Reviewer & CI Triage Agent."""

from __future__ import annotations

import hashlib
import hmac
import json

import pytest
from fastapi.testclient import TestClient

from app.agents.graph import build_triage_graph, filter_diff
from app.api.main import app
from app.config import Settings
from app.github.client import verify_webhook_signature
from app.llm.gemini import LLMCallResult
from app.models.schemas import (
    AgentAnalysisOutput,
    FindingCategory,
    PatchProposal,
    ReviewFinding,
    Severity,
    TriageRequest,
)
from app.sandbox.runner import SandboxRunner
from app.services.triage import TriageService
from app.storage.db import TriageStore


def test_webhook_hmac_verification() -> None:
    secret = "super-secret"
    body = b'{"zen":"test"}'
    sig = "sha256=" + hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()

    assert verify_webhook_signature(secret, body, sig) is True
    assert verify_webhook_signature(secret, body, "sha256=deadbeef") is False
    assert verify_webhook_signature(secret, body, None) is False


def test_filter_diff_removes_lockfiles() -> None:
    raw = (
        "diff --git a/package-lock.json b/package-lock.json\n+huge lockfile\n"
        "diff --git a/app.py b/app.py\n+print('hi')\n"
    )
    filtered = filter_diff(raw, max_chars=5000)
    assert "package-lock.json" not in filtered
    assert "app.py" in filtered


def test_sandbox_runner_detects_failure_and_blocks_traversal() -> None:
    runner = SandboxRunner(Settings(sandbox_mode="local"))
    res = runner.run_tests(
        files={"test_sample.py": "def test_fail():\n    assert 1 == 2\n"},
        command="pytest -q",
    )
    assert res.passed is False
    assert res.exit_code != 0

    with pytest.raises(ValueError):
        runner.run_tests(files={"../escape.py": "x = 1"}, command="pytest -q")


def test_langgraph_self_corrects_and_verifies_patch(tmp_path) -> None:
    class MockGemini:
        def __init__(self) -> None:
            self.calls = 0

        def generate_structured(self, system_prompt, user_prompt, response_model, temperature=0.1):
            self.calls += 1
            if self.calls == 1:
                # First attempt: wrong patch
                out = AgentAnalysisOutput(
                    summary="First attempt",
                    root_cause="Missing zero guard",
                    findings=[
                        ReviewFinding(
                            file_path="calc.py",
                            line_start=2,
                            severity=Severity.HIGH,
                            category=FindingCategory.BUG,
                            title="ZeroDivisionError on empty list",
                            explanation="sum/len divides by zero when values is empty",
                        )
                    ],
                    patch=PatchProposal(
                        file_path="calc.py",
                        original_snippet="return sum(values) / len(values)",
                        patched_snippet="return sum(values) / (len(values) or 1) + 99",
                        rationale="Wrong math to trigger retry",
                    ),
                    confidence=0.6,
                )
            else:
                # Second attempt: self-corrected patch
                out = AgentAnalysisOutput(
                    summary="Fixed empty list handling",
                    root_cause="Division by zero when values is empty",
                    findings=[],
                    patch=PatchProposal(
                        file_path="calc.py",
                        original_snippet="return sum(values) / len(values)",
                        patched_snippet="return sum(values) / len(values) if values else 0.0",
                        rationale="Return 0.0 when list is empty",
                    ),
                    confidence=0.95,
                )
            return LLMCallResult(
                parsed=out,
                prompt_tokens=100,
                output_tokens=50,
                latency_ms=10,
                model_used="mock",
            )

    cfg = Settings(
        sandbox_mode="local",
        max_agent_retries=2,
        database_path=str(tmp_path / "test.db"),
    )
    graph = build_triage_graph(
        llm=MockGemini(),  # type: ignore[arg-type]
        sandbox=SandboxRunner(cfg),
        settings=cfg,
    )
    svc = TriageService(store=TriageStore(cfg.database_path), settings=cfg, graph=graph)

    req = TriageRequest(
        repo="acme/calc",
        pr_number=7,
        diff="diff --git a/calc.py b/calc.py",
        ci_logs="ZeroDivisionError",
        files={
            "calc.py": "def avg(values: list[float]) -> float:\n    return sum(values) / len(values)\n",
            "test_calc.py": "from calc import avg\ndef test_avg():\n    assert avg([2, 4]) == 3.0\n    assert avg([]) == 0.0\n",
        },
        test_command="pytest -q",
    )
    report = svc.execute_triage(req)
    assert report.status == "awaiting_approval"
    assert report.attempts == 2
    assert report.patch_verified is True
    assert report.verified_sandbox is not None
    assert report.verified_sandbox.passed is True

    approved = svc.decide(report.run_id, approve=True)
    assert approved.status == "approved"


def test_fastapi_health_and_webhook_auth() -> None:
    client = TestClient(app)
    resp = client.get("/health")
    assert resp.status_code == 200
    assert resp.json()["status"] == "ok"

    bad = client.post("/webhooks/github", json={"zen": "hi"})
    assert bad.status_code == 401

    secret = "dev-webhook-secret"
    payload = json.dumps({"zen": "keep it logically awesome"}).encode()
    sig = "sha256=" + hmac.new(secret.encode(), payload, hashlib.sha256).hexdigest()
    ok = client.post(
        "/webhooks/github",
        content=payload,
        headers={
            "X-Hub-Signature-256": sig,
            "X-GitHub-Event": "ping",
        },
    )
    assert ok.status_code == 200
    assert ok.json()["status"] == "pong"


def test_auth_me_and_github_requires_oauth() -> None:
    client = TestClient(app)
    me = client.get("/auth/me")
    assert me.status_code == 200
    assert me.json()["connected"] is False

    repos = client.get("/github/repos")
    assert repos.status_code == 401
