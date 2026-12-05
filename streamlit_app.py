"""Streamlit dashboard for the Automated PR Reviewer & CI Failure Triage Agent."""

from __future__ import annotations

import json
import streamlit as st

from app.config import get_settings
from app.models.schemas import TriageReport, TriageRequest
from app.services.triage import TriageService
from evals.run_evals import run_eval_suite

st.set_page_config(
    page_title="PR Reviewer & CI Triage Agent",
    page_icon="🛠️",
    layout="wide",
)

SAMPLE_CASES = {
    "Off-by-one Discount Bug (Python + Pytest)": {
        "repo": "acme/billing",
        "pr_number": 101,
        "branch": "fix/discount-calc",
        "test_command": "pytest -q",
        "diff": (
            "diff --git a/billing.py b/billing.py\n"
            "--- a/billing.py\n"
            "+++ b/billing.py\n"
            "@@ -1,2 +1,2 @@\n"
            " def apply_discount(price: float, percent: float) -> float:\n"
            "-    return round(price * (1 - percent / 100.0), 2)\n"
            "+    return round(price * (1 - percent), 2)\n"
        ),
        "ci_logs": "FAILED test_billing.py::test_apply_discount - assert -1900.0 == 80.0",
        "files": {
            "billing.py": (
                "def apply_discount(price: float, percent: float) -> float:\n"
                "    return round(price * (1 - percent), 2)\n"
            ),
            "test_billing.py": (
                "from billing import apply_discount\n\n"
                "def test_apply_discount():\n"
                "    assert apply_discount(100.0, 20.0) == 80.0\n"
                "    assert apply_discount(50.0, 0.0) == 50.0\n"
            ),
        },
    },
    "Division by Zero on Empty List": {
        "repo": "acme/metrics",
        "pr_number": 102,
        "branch": "feat/avg-metric",
        "test_command": "pytest -q",
        "diff": (
            "diff --git a/metrics.py b/metrics.py\n"
            "--- a/metrics.py\n"
            "+++ b/metrics.py\n"
            "@@ -1,2 +1,2 @@\n"
            " def average(values: list[float]) -> float:\n"
            "     return sum(values) / len(values)\n"
        ),
        "ci_logs": "ZeroDivisionError: division by zero in test_average_empty",
        "files": {
            "metrics.py": "def average(values: list[float]) -> float:\n    return sum(values) / len(values)\n",
            "test_metrics.py": (
                "from metrics import average\n\n"
                "def test_average_non_empty():\n"
                "    assert average([10.0, 20.0]) == 15.0\n\n"
                "def test_average_empty():\n"
                "    assert average([]) == 0.0\n"
            ),
        },
    },
}


def get_service() -> TriageService:
    return TriageService(settings=get_settings())


def render_report(report: TriageReport, key_prefix: str) -> None:
    """Render a full TriageReport with HITL approval controls."""
    col1, col2, col3, col4 = st.columns(4)
    col1.metric("Status", report.status)
    col2.metric("Patch Verified", "Yes" if report.patch_verified else "No")
    col3.metric("Confidence", f"{report.confidence:.0%}")
    col4.metric("Tokens / Latency", f"{report.prompt_tokens + report.output_tokens} / {report.latency_ms}ms")

    if report.error:
        st.error(f"Agent Error: {report.error}")

    st.subheader("Executive Summary")
    st.write(report.summary or "_No summary_")
    st.markdown(f"**Root Cause:** {report.root_cause or '_N/A_'}")

    if report.findings:
        st.subheader("Findings")
        for f in report.findings:
            st.warning(
                f"**[{f.severity.value.upper()}]** `{f.file_path}:{f.line_start}` "
                f"({f.category.value}) — **{f.title}**\n\n{f.explanation}"
            )

    if report.patch:
        st.subheader(f"Proposed Minimal Patch (`{report.patch.file_path}`)")
        st.caption(report.patch.rationale)
        c1, c2 = st.columns(2)
        with c1:
            st.markdown("**Before**")
            st.code(report.patch.original_snippet, language="python")
        with c2:
            st.markdown("**After**")
            st.code(report.patch.patched_snippet, language="python")

    with st.expander("Sandbox Execution Logs"):
        if report.baseline_sandbox:
            st.markdown(
                f"**Baseline** (`{report.baseline_sandbox.mode}`, exit `{report.baseline_sandbox.exit_code}`)"
            )
            st.code(report.baseline_sandbox.stdout + "\n" + report.baseline_sandbox.stderr)
        if report.verified_sandbox:
            st.markdown(
                f"**After Patch** (`{report.verified_sandbox.mode}`, exit `{report.verified_sandbox.exit_code}`)"
            )
            st.code(report.verified_sandbox.stdout + "\n" + report.verified_sandbox.stderr)

    if report.status == "awaiting_approval":
        st.divider()
        b1, b2 = st.columns(2)
        svc = get_service()
        if b1.button("Approve Patch", key=f"{key_prefix}_approve", type="primary"):
            updated = svc.decide(report.run_id, approve=True, post_to_github=False)
            st.session_state["last_report"] = updated
            st.success("Patch approved!")
            st.rerun()
        if b2.button("Reject Patch", key=f"{key_prefix}_reject"):
            updated = svc.decide(report.run_id, approve=False)
            st.session_state["last_report"] = updated
            st.info("Patch rejected.")
            st.rerun()


def main() -> None:
    cfg = get_settings()
    st.title("Automated PR Reviewer & CI Failure Triage Agent")
    st.caption(
        f"Model: `{cfg.gemini_model}` (fallback: `{cfg.gemini_fallback_model}`) | "
        f"Sandbox: `{cfg.sandbox_mode}` | LangGraph + FastAPI + SQLite"
    )

    tab_run, tab_history, tab_evals = st.tabs(["Run Triage", "Run History", "Automated Evals"])

    with tab_run:
        preset_name = st.selectbox("Load Sample Failing PR", list(SAMPLE_CASES.keys()))
        preset = SAMPLE_CASES[preset_name]

        with st.form("triage_form"):
            c1, c2, c3 = st.columns(3)
            repo = c1.text_input("Repository", value=preset["repo"])
            pr_number = c2.number_input("PR #", min_value=1, value=int(preset["pr_number"]))
            test_cmd = c3.text_input("Test Command", value=preset["test_command"])
            diff = st.text_area("PR Diff", value=preset["diff"], height=140)
            ci_logs = st.text_area("CI Logs", value=preset["ci_logs"], height=90)
            files_json = st.text_area(
                "Workspace Files (JSON map of path -> content)",
                value=json.dumps(preset["files"], indent=2),
                height=180,
            )
            submitted = st.form_submit_button("Run Agentic Triage", type="primary")

        if submitted:
            try:
                files = json.loads(files_json) if files_json.strip() else {}
            except json.JSONDecodeError as exc:
                st.error(f"Invalid files JSON: {exc}")
                files = None

            if files is not None:
                with st.spinner("Running Context -> Sandbox -> Reviewer/Debugger -> Patch Verification..."):
                    req = TriageRequest(
                        repo=repo,
                        pr_number=int(pr_number),
                        branch=preset["branch"],
                        diff=diff,
                        ci_logs=ci_logs,
                        files=files,
                        test_command=test_cmd,
                        source="manual",
                    )
                    report = get_service().execute_triage(req)
                    st.session_state["last_report"] = report

        if "last_report" in st.session_state:
            st.divider()
            render_report(st.session_state["last_report"], key_prefix="current")

    with tab_history:
        runs = get_service().store.list_runs(limit=30)
        if not runs:
            st.info("No triage runs recorded yet.")
        else:
            for r in runs:
                label = f"[{r.status}] {r.repo} PR #{r.pr_number} — {r.run_id} (verified={r.patch_verified})"
                with st.expander(label):
                    render_report(r, key_prefix=f"hist_{r.run_id}")

    with tab_evals:
        st.markdown("Run the benchmark dataset (`evals/dataset.json`) to measure accuracy and false-positive rate.")
        if st.button("Run Eval Suite", type="primary"):
            with st.spinner("Executing evals against live Gemini + Sandbox..."):
                summary = run_eval_suite()
                st.session_state["eval_summary"] = summary

        if "eval_summary" in st.session_state:
            s = st.session_state["eval_summary"]
            m1, m2, m3, m4 = st.columns(4)
            m1.metric("Patch Pass Rate", f"{s.patch_pass_rate:.0%}")
            m2.metric("Root-Cause Accuracy", f"{s.root_cause_accuracy:.0%}")
            m3.metric("False-Positive Rate", f"{s.false_positive_rate:.0%}")
            m4.metric("Avg Latency", f"{s.avg_latency_ms:.0f} ms")
            st.dataframe([r.model_dump() for r in s.results], use_container_width=True)


if __name__ == "__main__":
    main()
