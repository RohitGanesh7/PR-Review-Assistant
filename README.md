# Automated PR Reviewer & CI Failure Triage Agent

A production-ready agentic system built with **LangGraph**, **FastAPI**, **Gemini**, **Docker/Local Sandboxing**, **SQLite**, and **Streamlit**.

## Architecture

```
GitHub Webhook / UI ─▶ FastAPI (HMAC-SHA256 + Dedupe) ─▶ LangGraph Pipeline
                                                              │
   ┌──────────────────────────────────────────────────────────┘
   ▼
[Context Filter] ─▶ [Baseline Sandbox] ─▶ [Reviewer/Debugger LLM] ─▶ [Patch Verifier Sandbox]
                                                 ▲                            │
                                                 └── self-correct on failure ─┘
                                                              │
                                                              ▼
                                                  [Human-in-the-Loop Approval]
```

## Quick Start

1. Configure `.env` (already pre-configured with `GEMINI_API_KEY`; add `GITHUB_TOKEN` and `GITHUB_WEBHOOK_SECRET` for live GitHub integration).
2. Run the FastAPI server:
   ```bash
   uvicorn app.api.main:app --reload --port 8000
   ```
3. Run the Streamlit dashboard:
   ```bash
   streamlit run streamlit_app.py
   ```
4. Run tests:
   ```bash
   pytest -q
   ```
5. Run automated evals:
   ```bash
   python -m evals.run_evals
   ```
