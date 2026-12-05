"""GitHub OAuth 2.0 helper functions (authorize URL, code exchange, user profile)."""

from __future__ import annotations

from urllib.parse import urlencode

import httpx

from app.config import Settings

GITHUB_AUTHORIZE_URL = "https://github.com/login/oauth/authorize"
GITHUB_TOKEN_URL = "https://github.com/login/oauth/access_token"
GITHUB_USER_URL = "https://api.github.com/user"


def build_authorize_url(settings: Settings, state: str) -> str:
    """Build the GitHub OAuth consent URL."""
    params = urlencode(
        {
            "client_id": settings.github_client_id,
            "redirect_uri": settings.github_oauth_redirect_uri,
            "scope": "repo read:user",
            "state": state,
        }
    )
    return f"{GITHUB_AUTHORIZE_URL}?{params}"


def exchange_code_for_token(settings: Settings, code: str) -> str:
    """Exchange OAuth authorization code for a GitHub access token."""
    with httpx.Client(timeout=15.0) as client:
        resp = client.post(
            GITHUB_TOKEN_URL,
            headers={"Accept": "application/json"},
            data={
                "client_id": settings.github_client_id,
                "client_secret": settings.github_client_secret,
                "code": code,
                "redirect_uri": settings.github_oauth_redirect_uri,
            },
        )
        resp.raise_for_status()
        data = resp.json()

    token = data.get("access_token")
    if not token:
        raise RuntimeError(f"GitHub OAuth failed: {data.get('error_description') or data}")
    return token


def fetch_github_user(access_token: str) -> dict:
    """Fetch the authenticated GitHub user's profile."""
    with httpx.Client(timeout=15.0) as client:
        resp = client.get(
            GITHUB_USER_URL,
            headers={
                "Authorization": f"Bearer {access_token}",
                "Accept": "application/vnd.github+json",
            },
        )
        resp.raise_for_status()
        return resp.json()
