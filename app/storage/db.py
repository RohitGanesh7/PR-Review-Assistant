"""SQLite persistence layer for triage runs and idempotency tracking."""

from __future__ import annotations

import sqlite3
from pathlib import Path

from app.models.schemas import TriageReport


class TriageStore:
    """Thread-safe SQLite store for TriageReport records."""

    def __init__(self, db_path: str = "data/triage.db") -> None:
        self.db_path = db_path
        Path(db_path).parent.mkdir(parents=True, exist_ok=True)
        self._init_db()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path, check_same_thread=False)
        conn.row_factory = sqlite3.Row
        return conn

    def _init_db(self) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS triage_runs (
                    run_id TEXT PRIMARY KEY,
                    delivery_id TEXT UNIQUE,
                    repo TEXT NOT NULL,
                    pr_number INTEGER NOT NULL,
                    status TEXT NOT NULL,
                    patch_verified INTEGER NOT NULL DEFAULT 0,
                    payload_json TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                )
                """
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS oauth_sessions (
                    session_id TEXT PRIMARY KEY,
                    username TEXT NOT NULL,
                    avatar_url TEXT NOT NULL DEFAULT '',
                    access_token TEXT NOT NULL,
                    created_at TEXT NOT NULL
                )
                """
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS oauth_states (
                    state TEXT PRIMARY KEY,
                    created_at TEXT NOT NULL
                )
                """
            )

    def has_delivery(self, delivery_id: str) -> bool:
        """Return True if a GitHub webhook delivery ID was already processed."""
        if not delivery_id:
            return False
        with self._connect() as conn:
            row = conn.execute(
                "SELECT 1 FROM triage_runs WHERE delivery_id = ?",
                (delivery_id,),
            ).fetchone()
            return row is not None

    def save(self, report: TriageReport, delivery_id: str | None = None) -> None:
        """Insert or update a TriageReport."""
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO triage_runs (
                    run_id, delivery_id, repo, pr_number, status,
                    patch_verified, payload_json, created_at, updated_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(run_id) DO UPDATE SET
                    status = excluded.status,
                    patch_verified = excluded.patch_verified,
                    payload_json = excluded.payload_json,
                    updated_at = excluded.updated_at
                """,
                (
                    report.run_id,
                    delivery_id,
                    report.repo,
                    report.pr_number,
                    report.status,
                    int(report.patch_verified),
                    report.model_dump_json(),
                    report.created_at,
                    report.updated_at,
                ),
            )

    def get(self, run_id: str) -> TriageReport | None:
        """Fetch a single TriageReport by run_id."""
        with self._connect() as conn:
            row = conn.execute(
                "SELECT payload_json FROM triage_runs WHERE run_id = ?",
                (run_id,),
            ).fetchone()
            if not row:
                return None
            return TriageReport.model_validate_json(row["payload_json"])

    def list_runs(self, limit: int = 50) -> list[TriageReport]:
        """List recent triage runs ordered newest first."""
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT payload_json FROM triage_runs ORDER BY created_at DESC LIMIT ?",
                (limit,),
            ).fetchall()
            return [TriageReport.model_validate_json(r["payload_json"]) for r in rows]

    def save_oauth_state(self, state: str, created_at: str) -> None:
        with self._connect() as conn:
            conn.execute(
                "INSERT OR REPLACE INTO oauth_states (state, created_at) VALUES (?, ?)",
                (state, created_at),
            )

    def consume_oauth_state(self, state: str) -> bool:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT 1 FROM oauth_states WHERE state = ?",
                (state,),
            ).fetchone()
            if not row:
                return False
            conn.execute("DELETE FROM oauth_states WHERE state = ?", (state,))
            return True

    def save_oauth_session(
        self,
        session_id: str,
        username: str,
        avatar_url: str,
        access_token: str,
        created_at: str,
    ) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                INSERT OR REPLACE INTO oauth_sessions (
                    session_id, username, avatar_url, access_token, created_at
                )
                VALUES (?, ?, ?, ?, ?)
                """,
                (session_id, username, avatar_url, access_token, created_at),
            )

    def get_oauth_session(self, session_id: str | None) -> dict | None:
        if not session_id:
            return None
        with self._connect() as conn:
            row = conn.execute(
                "SELECT session_id, username, avatar_url, access_token FROM oauth_sessions WHERE session_id = ?",
                (session_id,),
            ).fetchone()
            return dict(row) if row else None

    def delete_oauth_session(self, session_id: str | None) -> None:
        if not session_id:
            return
        with self._connect() as conn:
            conn.execute("DELETE FROM oauth_sessions WHERE session_id = ?", (session_id,))
