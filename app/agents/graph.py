"""LangGraph stateful workflow for Context -> Sandbox -> Review/Debug -> Patch Verification."""

from __future__ import annotations

import re
from typing import TypedDict

from langgraph.graph import END, START, StateGraph

from app.config import Settings, get_settings
from app.llm.gemini import GeminiClient
from app.models.schemas import (
    AgentAnalysisOutput,
    PatchProposal,
    SandboxRunResult,
    TriageRequest,
)
from app.sandbox.runner import SandboxRunner

NOISY_FILE_PATTERNS = (
    "package-lock.json",
    "yarn.lock",
    "pnpm-lock.yaml",
    "poetry.lock",
    "Cargo.lock",
    ".min.js",
    ".min.css",
)

SYSTEM_PROMPT = """You are a senior Staff Software Engineer & Security Reviewer acting as an Automated PR Reviewer and CI Failure Triage Agent.

Your job:
1. Analyze the filtered PR diff, relevant source files, CI logs, and sandbox test output.
2. Identify the exact root cause of any CI failure, bug, security vulnerability, or missing edge case.
3. Propose a MINIMAL, surgical patch (`patch`) when code needs fixing.
   - `original_snippet` MUST match the exact substring in the target file so it can be applied deterministically.
   - Do NOT invent APIs, files, or behavior that are not supported by the context.
   - If the PR has no bugs or failures, set `patch` to null and keep findings empty or informational.
4. Be concise, accurate, and avoid false positives."""


class TriageGraphState(TypedDict, total=False):
    request: TriageRequest
    filtered_diff: str
    trimmed_logs: str
    baseline_sandbox: SandboxRunResult | None
    verified_sandbox: SandboxRunResult | None
    analysis: AgentAnalysisOutput | None
    patch_verified: bool
    attempts: int
    prompt_tokens: int
    output_tokens: int
    latency_ms: int
    feedback_history: list[str]
    error: str


def filter_diff(diff: str, max_chars: int) -> str:
    """Remove noisy lockfiles/minified files and enforce token budget."""
    if not diff:
        return ""
    sections = re.split(r"(?=^diff --git )", diff, flags=re.MULTILINE)
    kept: list[str] = []
    for section in sections:
        header = section.splitlines()[0] if section else ""
        if any(pat in header for pat in NOISY_FILE_PATTERNS):
            continue
        kept.append(section)
    result = "".join(kept).strip()
    if len(result) > max_chars:
        return result[:max_chars] + "\n... [diff truncated for token budget]"
    return result


def trim_logs(logs: str, max_chars: int) -> str:
    """Keep the tail of CI logs where tracebacks and assertion errors appear."""
    if not logs or len(logs) <= max_chars:
        return logs
    return "[earlier logs truncated]\n" + logs[-max_chars:]


def apply_patch_to_files(
    files: dict[str, str], patch: PatchProposal
) -> tuple[dict[str, str], str | None]:
    """Apply a PatchProposal deterministically to an in-memory file map."""
    target = patch.file_path
    if target not in files:
        return files, f"Target file '{target}' not found in workspace files."

    content = files[target]
    if patch.original_snippet not in content:
        return (
            files,
            f"original_snippet not found verbatim in '{target}'. Provide an exact match.",
        )

    updated = dict(files)
    updated[target] = content.replace(patch.original_snippet, patch.patched_snippet, 1)
    return updated, None


def build_triage_graph(
    llm: GeminiClient | None = None,
    sandbox: SandboxRunner | None = None,
    settings: Settings | None = None,
):
    """Compile the LangGraph workflow for PR review and CI failure triage."""
    cfg = settings or get_settings()
    gemini = llm or GeminiClient(settings=cfg)
    runner = sandbox or SandboxRunner(settings=cfg)

    def context_node(state: TriageGraphState) -> TriageGraphState:
        req = state["request"]
        return {
            "filtered_diff": filter_diff(req.diff, cfg.max_diff_chars),
            "trimmed_logs": trim_logs(req.ci_logs, cfg.max_log_chars),
            "attempts": 0,
            "prompt_tokens": 0,
            "output_tokens": 0,
            "latency_ms": 0,
            "patch_verified": False,
            "feedback_history": [],
        }

    def baseline_sandbox_node(state: TriageGraphState) -> TriageGraphState:
        req = state["request"]
        if not req.files or not req.test_command:
            return {
                "baseline_sandbox": SandboxRunResult(
                    mode="skipped",
                    command=req.test_command or "",
                    exit_code=0,
                    passed=True,
                    stdout="No files provided for sandbox execution.",
                )
            }
        result = runner.run_tests(files=req.files, command=req.test_command)
        return {"baseline_sandbox": result}

    def reviewer_debugger_node(state: TriageGraphState) -> TriageGraphState:
        req = state["request"]
        baseline = state.get("baseline_sandbox")
        feedback_history = list(state.get("feedback_history") or [])
        attempts = int(state.get("attempts", 0)) + 1

        files_block = "\n\n".join(
            f"--- FILE: {path} ---\n{content}" for path, content in req.files.items()
        )
        baseline_text = ""
        if baseline and baseline.mode != "skipped":
            baseline_text = (
                f"\n\n### Baseline Sandbox Run ({baseline.mode}, exit={baseline.exit_code}):\n"
                f"STDOUT:\n{baseline.stdout}\nSTDERR:\n{baseline.stderr}"
            )

        feedback_text = ""
        if feedback_history:
            feedback_text = "\n\n### Previous Patch Verification Feedback:\n" + "\n".join(
                f"- Attempt {i + 1}: {msg}" for i, msg in enumerate(feedback_history)
            )

        user_prompt = (
            f"Repository: {req.repo} | PR #{req.pr_number} | Branch: {req.branch}\n\n"
            f"### Filtered PR Diff:\n{state.get('filtered_diff') or '(none)'}\n\n"
            f"### CI Logs:\n{state.get('trimmed_logs') or '(none)'}\n\n"
            f"### Source Files:\n{files_block or '(none)'}"
            f"{baseline_text}"
            f"{feedback_text}"
        )

        llm_result = gemini.generate_structured(
            system_prompt=SYSTEM_PROMPT,
            user_prompt=user_prompt,
            response_model=AgentAnalysisOutput,
        )
        analysis: AgentAnalysisOutput = llm_result.parsed  # type: ignore[assignment]

        return {
            "analysis": analysis,
            "attempts": attempts,
            "prompt_tokens": int(state.get("prompt_tokens", 0)) + llm_result.prompt_tokens,
            "output_tokens": int(state.get("output_tokens", 0)) + llm_result.output_tokens,
            "latency_ms": int(state.get("latency_ms", 0)) + llm_result.latency_ms,
        }

    def verify_patch_node(state: TriageGraphState) -> TriageGraphState:
        req = state["request"]
        analysis = state.get("analysis")
        feedback_history = list(state.get("feedback_history") or [])

        if not analysis or not analysis.patch:
            baseline = state.get("baseline_sandbox")
            passed = bool(baseline and baseline.passed)
            return {"patch_verified": passed}

        if not req.files or not req.test_command:
            return {"patch_verified": False}

        patched_files, apply_err = apply_patch_to_files(req.files, analysis.patch)
        if apply_err:
            feedback_history.append(apply_err)
            return {
                "patch_verified": False,
                "feedback_history": feedback_history,
                "verified_sandbox": SandboxRunResult(
                    mode="skipped",
                    command=req.test_command,
                    exit_code=1,
                    passed=False,
                    stderr=apply_err,
                ),
            }

        verified = runner.run_tests(files=patched_files, command=req.test_command)
        if not verified.passed:
            feedback_history.append(
                f"Patch applied but tests still failed (exit={verified.exit_code}): "
                f"{(verified.stdout + verified.stderr)[-1200:]}"
            )
        return {
            "verified_sandbox": verified,
            "patch_verified": verified.passed,
            "feedback_history": feedback_history,
        }

    def route_after_verify(state: TriageGraphState) -> str:
        analysis = state.get("analysis")
        if state.get("patch_verified"):
            return END
        if not analysis or not analysis.patch:
            return END
        if int(state.get("attempts", 0)) >= cfg.max_agent_retries:
            return END
        return "reviewer_debugger"

    graph = StateGraph(TriageGraphState)
    graph.add_node("context", context_node)
    graph.add_node("baseline_sandbox", baseline_sandbox_node)
    graph.add_node("reviewer_debugger", reviewer_debugger_node)
    graph.add_node("verify_patch", verify_patch_node)

    graph.add_edge(START, "context")
    graph.add_edge("context", "baseline_sandbox")
    graph.add_edge("baseline_sandbox", "reviewer_debugger")
    graph.add_edge("reviewer_debugger", "verify_patch")
    graph.add_conditional_edges(
        "verify_patch",
        route_after_verify,
        {
            "reviewer_debugger": "reviewer_debugger",
            END: END,
        },
    )
    return graph.compile()
