"""Automated evaluation harness measuring root-cause accuracy, patch pass rate, and false positives."""

from __future__ import annotations

import json
from pathlib import Path

from pydantic import BaseModel

from app.config import get_settings
from app.models.schemas import TriageRequest
from app.services.triage import TriageService


class EvalCaseResult(BaseModel):
    case_id: str
    expect_bug: bool
    patch_verified: bool
    root_cause_match: bool
    false_positive: bool
    latency_ms: int
    total_tokens: int


class EvalSummary(BaseModel):
    total_cases: int
    buggy_cases: int
    clean_cases: int
    patch_pass_rate: float
    root_cause_accuracy: float
    false_positive_rate: float
    avg_latency_ms: float
    results: list[EvalCaseResult]


def run_eval_suite(dataset_path: str = "evals/dataset.json") -> EvalSummary:
    """Execute the eval dataset against the live TriageService."""
    cases = json.loads(Path(dataset_path).read_text(encoding="utf-8"))
    svc = TriageService(settings=get_settings())
    results: list[EvalCaseResult] = []

    for case in cases:
        req = TriageRequest(
            repo=case["repo"],
            pr_number=case["pr_number"],
            diff=case["diff"],
            ci_logs=case["ci_logs"],
            files=case["files"],
            test_command=case["test_command"],
            source="eval",
        )
        report = svc.execute_triage(req)

        expect_bug = bool(case["expect_bug"])
        keywords = [k.lower() for k in case.get("expected_root_cause_keywords", [])]
        rc_text = f"{report.root_cause} {report.summary}".lower()
        rc_match = True if not keywords else any(k in rc_text for k in keywords)
        false_pos = (not expect_bug) and (
            report.patch is not None
            or any(f.severity.value in ("critical", "high", "medium") for f in report.findings)
        )

        results.append(
            EvalCaseResult(
                case_id=case["id"],
                expect_bug=expect_bug,
                patch_verified=report.patch_verified,
                root_cause_match=rc_match,
                false_positive=false_pos,
                latency_ms=report.latency_ms,
                total_tokens=report.prompt_tokens + report.output_tokens,
            )
        )

    buggy = [r for r in results if r.expect_bug]
    clean = [r for r in results if not r.expect_bug]

    return EvalSummary(
        total_cases=len(results),
        buggy_cases=len(buggy),
        clean_cases=len(clean),
        patch_pass_rate=(sum(r.patch_verified for r in buggy) / len(buggy)) if buggy else 1.0,
        root_cause_accuracy=(sum(r.root_cause_match for r in results) / len(results)) if results else 1.0,
        false_positive_rate=(sum(r.false_positive for r in clean) / len(clean)) if clean else 0.0,
        avg_latency_ms=(sum(r.latency_ms for r in results) / len(results)) if results else 0.0,
        results=results,
    )


if __name__ == "__main__":
    summary = run_eval_suite()
    print(summary.model_dump_json(indent=2))
