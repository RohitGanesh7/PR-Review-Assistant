"""Tests for deterministic PR risk and blast-radius assessment."""

from app.agents.graph import assess_pr_risk


def test_low_risk_small_diff():
    diff = """diff --git a/utils/math.py b/utils/math.py
--- a/utils/math.py
+++ b/utils/math.py
@@ -1,2 +1,2 @@
-def add(a, b): return a - b
+def add(a, b): return a + b
"""
    risk = assess_pr_risk(diff, {})
    assert risk.level == "low"
    assert risk.files_changed == 1
    assert risk.lines_added == 1
    assert risk.lines_removed == 1
    assert risk.sensitive_areas == []


def test_high_risk_sensitive_files_and_ci_logs():
    diff = """diff --git a/app/auth/jwt_handler.py b/app/auth/jwt_handler.py
--- a/app/auth/jwt_handler.py
+++ b/app/auth/jwt_handler.py
@@ -1,1 +1,2 @@
+SECRET = "updated"
diff --git a/app/storage/db.py b/app/storage/db.py
--- a/app/storage/db.py
+++ b/app/storage/db.py
@@ -1,1 +1,2 @@
+ALTER = True
diff --git a/.github/workflows/ci.yml b/.github/workflows/ci.yml
--- a/.github/workflows/ci.yml
+++ b/.github/workflows/ci.yml
@@ -1,1 +1,2 @@
+run: pytest
"""
    risk = assess_pr_risk(diff, {}, ci_logs="FAILED tests/test_auth.py::test_token")
    assert risk.level in ("high", "critical")
    assert risk.score >= 50
    assert risk.files_changed == 3
    assert "auth/security" in risk.sensitive_areas
    assert "database/migrations" in risk.sensitive_areas
    assert "ci/infrastructure" in risk.sensitive_areas
    assert any("CI logs" in r for r in risk.reasons)
