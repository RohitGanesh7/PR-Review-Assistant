"""FastAPI application entrypoint and router registration."""

from __future__ import annotations

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.routers import auth, github, triage, webhooks
from app.config import get_settings

app = FastAPI(
    title="PR Review & CI Fix Assistant",
    version="1.0.0",
    description="Automated PR reviewer and sandboxed CI failure debugger.",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth.router)
app.include_router(github.router)
app.include_router(triage.router)
app.include_router(webhooks.router)


@app.get("/health", tags=["health"])
def health() -> dict[str, str]:
    """Liveness probe."""
    cfg = get_settings()
    return {
        "status": "ok",
        "model": cfg.gemini_model,
        "sandbox_mode": cfg.sandbox_mode,
    }
