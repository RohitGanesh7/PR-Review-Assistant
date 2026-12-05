"""Shared FastAPI dependencies."""

from __future__ import annotations

from fastapi import Cookie, HTTPException

from app.config import get_settings
from app.services.triage import TriageService
from app.storage.db import TriageStore


def get_store() -> TriageStore:
    return TriageStore(get_settings().database_path)


def get_service() -> TriageService:
    return TriageService(settings=get_settings())


def get_optional_oauth_session(
    gh_session: str | None = Cookie(default=None),
) -> dict | None:
    """Return the active OAuth session if present, else None."""
    return get_store().get_oauth_session(gh_session)


def require_github_token(
    gh_session: str | None = Cookie(default=None),
) -> str:
    """Return the user's OAuth token (or fallback PAT), or raise 401."""
    session = get_store().get_oauth_session(gh_session)
    if session and session.get("access_token"):
        return session["access_token"]
    fallback = get_settings().github_token
    if fallback:
        return fallback
    raise HTTPException(
        status_code=401,
        detail="GitHub is not connected. Click 'Connect GitHub' to sign in.",
    )
