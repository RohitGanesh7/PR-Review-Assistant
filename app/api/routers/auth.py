"""GitHub OAuth 2.0 routes (/auth/github/login, callback, me, logout)."""

from __future__ import annotations

import secrets
from datetime import datetime, timezone

from fastapi import APIRouter, Cookie, HTTPException
from fastapi.responses import RedirectResponse

from app.api.deps import get_store
from app.auth.github_oauth import (
    build_authorize_url,
    exchange_code_for_token,
    fetch_github_user,
)
from app.config import get_settings

router = APIRouter(prefix="/auth", tags=["auth"])


@router.get("/github/login")
def github_login():
    """Redirect the browser to GitHub's OAuth consent screen."""
    cfg = get_settings()
    if not cfg.github_client_id or not cfg.github_client_secret:
        raise HTTPException(
            status_code=500,
            detail="GITHUB_CLIENT_ID and GITHUB_CLIENT_SECRET must be set in .env for OAuth.",
        )
    state = secrets.token_urlsafe(24)
    get_store().save_oauth_state(state, datetime.now(timezone.utc).isoformat())
    return RedirectResponse(url=build_authorize_url(cfg, state))


@router.get("/github/callback")
def github_callback(code: str, state: str):
    """Exchange OAuth code for token, store session, and redirect to frontend."""
    cfg = get_settings()
    store = get_store()
    if not store.consume_oauth_state(state):
        raise HTTPException(status_code=400, detail="Invalid or expired OAuth state.")

    token = exchange_code_for_token(cfg, code)
    user = fetch_github_user(token)

    session_id = secrets.token_urlsafe(32)
    store.save_oauth_session(
        session_id=session_id,
        username=user.get("login", "unknown"),
        avatar_url=user.get("avatar_url", ""),
        access_token=token,
        created_at=datetime.now(timezone.utc).isoformat(),
    )

    resp = RedirectResponse(url=cfg.frontend_url)
    resp.set_cookie(
        key="gh_session",
        value=session_id,
        httponly=True,
        samesite="lax",
        max_age=60 * 60 * 24 * 7,
    )
    return resp


@router.get("/me")
def auth_me(gh_session: str | None = Cookie(default=None)) -> dict:
    """Return current GitHub OAuth connection status."""
    cfg = get_settings()
    session = get_store().get_oauth_session(gh_session)
    if session:
        return {
            "connected": True,
            "username": session["username"],
            "avatar_url": session["avatar_url"],
            "oauth_configured": bool(cfg.github_client_id and cfg.github_client_secret),
        }
    return {
        "connected": False,
        "username": None,
        "avatar_url": None,
        "oauth_configured": bool(cfg.github_client_id and cfg.github_client_secret),
    }


@router.post("/logout")
def auth_logout(gh_session: str | None = Cookie(default=None)) -> dict:
    """Clear the active GitHub OAuth session."""
    get_store().delete_oauth_session(gh_session)
    from fastapi.responses import JSONResponse

    resp = JSONResponse({"status": "logged_out"})
    resp.delete_cookie("gh_session")
    return resp
