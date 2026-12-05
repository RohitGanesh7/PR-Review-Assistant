import React, { useEffect, useState } from "react";
import { Github, GitPullRequest, Loader2, Play } from "lucide-react";
import { api } from "../api";
import ReportPanel from "../components/ReportPanel";

const SAMPLE_PRESETS = {
  "Discount Calculation Bug": {
    repo: "acme/billing",
    pr_number: 101,
    branch: "fix/discount-calc",
    test_command: "pytest -q",
    diff: `diff --git a/billing.py b/billing.py
--- a/billing.py
+++ b/billing.py
@@ -1,2 +1,2 @@
 def apply_discount(price: float, percent: float) -> float:
-    return round(price * (1 - percent / 100.0), 2)
+    return round(price * (1 - percent), 2)`,
    ci_logs: "FAILED test_billing.py::test_apply_discount - assert -1900.0 == 80.0",
    files: {
      "billing.py":
        "def apply_discount(price: float, percent: float) -> float:\n    return round(price * (1 - percent), 2)\n",
      "test_billing.py":
        "from billing import apply_discount\n\ndef test_apply_discount():\n    assert apply_discount(100.0, 20.0) == 80.0\n    assert apply_discount(50.0, 0.0) == 50.0\n",
    },
  },
  "Empty List Crash": {
    repo: "acme/metrics",
    pr_number: 102,
    branch: "feat/avg-metric",
    test_command: "pytest -q",
    diff: `diff --git a/metrics.py b/metrics.py
--- a/metrics.py
+++ b/metrics.py
@@ -1,2 +1,2 @@
 def average(values: list[float]) -> float:
     return sum(values) / len(values)`,
    ci_logs: "ZeroDivisionError: division by zero in test_average_empty",
    files: {
      "metrics.py":
        "def average(values: list[float]) -> float:\n    return sum(values) / len(values)\n",
      "test_metrics.py":
        "from metrics import average\n\ndef test_average_non_empty():\n    assert average([10.0, 20.0]) == 15.0\n\ndef test_average_empty():\n    assert average([]) == 0.0\n",
    },
  },
};

export default function ReviewPage({ auth, activeReport, setActiveReport, onDecision, deciding, setError }) {
  const [mode, setMode] = useState(auth?.connected ? "github" : "manual");
  const [running, setRunning] = useState(false);

  // GitHub OAuth Repo/PR picker state
  const [repos, setRepos] = useState([]);
  const [selectedRepo, setSelectedRepo] = useState("");
  const [pulls, setPulls] = useState([]);
  const [selectedPr, setSelectedPr] = useState("");
  const [ghTestCmd, setGhTestCmd] = useState("pytest -q");
  const [ghLogs, setGhLogs] = useState("");

  // Manual mode state
  const [presetKey, setPresetKey] = useState(Object.keys(SAMPLE_PRESETS)[0]);
  const initial = SAMPLE_PRESETS[Object.keys(SAMPLE_PRESETS)[0]];
  const [repo, setRepo] = useState(initial.repo);
  const [prNumber, setPrNumber] = useState(initial.pr_number);
  const [testCmd, setTestCmd] = useState(initial.test_command);
  const [diff, setDiff] = useState(initial.diff);
  const [ciLogs, setCiLogs] = useState(initial.ci_logs);
  const [filesJson, setFilesJson] = useState(JSON.stringify(initial.files, null, 2));

  useEffect(() => {
    if (auth?.connected) {
      setMode("github");
      api
        .listRepos()
        .then((list) => {
          setRepos(list);
          if (list.length > 0) setSelectedRepo(list[0].full_name);
        })
        .catch((e) => setError(e.message));
    }
  }, [auth?.connected]);

  useEffect(() => {
    if (!selectedRepo || !auth?.connected) return;
    const [owner, name] = selectedRepo.split("/");
    api
      .listPulls(owner, name)
      .then((list) => {
        setPulls(list);
        setSelectedPr(list.length > 0 ? String(list[0].number) : "");
      })
      .catch((e) => setError(e.message));
  }, [selectedRepo, auth?.connected]);

  function handlePresetChange(name) {
    setPresetKey(name);
    const p = SAMPLE_PRESETS[name];
    setRepo(p.repo);
    setPrNumber(p.pr_number);
    setTestCmd(p.test_command);
    setDiff(p.diff);
    setCiLogs(p.ci_logs);
    setFilesJson(JSON.stringify(p.files, null, 2));
  }

  async function handleGithubTriage(e) {
    e.preventDefault();
    if (!selectedRepo || !selectedPr) {
      setError("Please select a repository and an open pull request.");
      return;
    }
    setError("");
    setRunning(true);
    try {
      const prObj = pulls.find((p) => String(p.number) === String(selectedPr));
      const report = await api.triageGithubPr({
        repo: selectedRepo,
        pr_number: Number(selectedPr),
        branch: prObj?.branch || "main",
        test_command: ghTestCmd,
        ci_logs: ghLogs,
      });
      setActiveReport(report);
    } catch (err) {
      setError(err.message);
    } finally {
      setRunning(false);
    }
  }

  async function handleManualTriage(e) {
    e.preventDefault();
    setError("");
    let parsedFiles = {};
    try {
      parsedFiles = filesJson.trim() ? JSON.parse(filesJson) : {};
    } catch (err) {
      setError(`Invalid Project Files JSON: ${err.message}`);
      return;
    }

    setRunning(true);
    try {
      const report = await api.runTriage({
        repo,
        pr_number: Number(prNumber),
        branch: SAMPLE_PRESETS[presetKey]?.branch || "main",
        diff,
        ci_logs: ciLogs,
        files: parsedFiles,
        test_command: testCmd,
        source: "manual",
      });
      setActiveReport(report);
    } catch (err) {
      setError(err.message);
    } finally {
      setRunning(false);
    }
  }

  return (
    <div className="grid-2">
      <div className="card">
        <div className="card-header">
          <h2 className="card-title">
            <GitPullRequest size={18} /> Pull Request Details
          </h2>
          <div style={{ display: "flex", gap: 6 }}>
            <button
              type="button"
              className={`btn ${mode === "github" ? "btn-primary" : ""}`}
              style={{ padding: "5px 10px", fontSize: "0.78rem" }}
              onClick={() => setMode("github")}
            >
              <Github size={14} /> From GitHub
            </button>
            <button
              type="button"
              className={`btn ${mode === "manual" ? "btn-primary" : ""}`}
              style={{ padding: "5px 10px", fontSize: "0.78rem" }}
              onClick={() => setMode("manual")}
            >
              Paste Manually
            </button>
          </div>
        </div>

        {mode === "github" ? (
          auth?.connected ? (
            <form onSubmit={handleGithubTriage}>
              <div style={{ marginBottom: 12 }}>
                <label>Select Repository</label>
                <select value={selectedRepo} onChange={(e) => setSelectedRepo(e.target.value)}>
                  {repos.map((r) => (
                    <option key={r.full_name} value={r.full_name}>
                      {r.full_name} {r.private ? "(Private)" : ""}
                    </option>
                  ))}
                </select>
              </div>

              <div style={{ marginBottom: 12 }}>
                <label>Select Open Pull Request</label>
                {pulls.length === 0 ? (
                  <div style={{ fontSize: "0.84rem", color: "var(--muted)", padding: "8px 0" }}>
                    No open pull requests in this repository.
                  </div>
                ) : (
                  <select value={selectedPr} onChange={(e) => setSelectedPr(e.target.value)}>
                    {pulls.map((pr) => (
                      <option key={pr.number} value={pr.number}>
                        #{pr.number} — {pr.title} (@{pr.author})
                      </option>
                    ))}
                  </select>
                )}
              </div>

              <div style={{ marginBottom: 12 }}>
                <label>Test Command</label>
                <input
                  placeholder="e.g. pytest -q"
                  value={ghTestCmd}
                  onChange={(e) => setGhTestCmd(e.target.value)}
                />
              </div>

              <div style={{ marginBottom: 16 }}>
                <label>Error / Build Logs (optional)</label>
                <textarea
                  rows={4}
                  placeholder="Paste any CI failure output if you have it..."
                  value={ghLogs}
                  onChange={(e) => setGhLogs(e.target.value)}
                />
              </div>

              <button
                className="btn btn-primary"
                type="submit"
                disabled={running || !selectedPr}
                style={{ width: "100%" }}
              >
                {running ? (
                  <>
                    <Loader2 size={16} /> Fetching PR &amp; Analyzing...
                  </>
                ) : (
                  <>
                    <Play size={16} /> Analyze &amp; Fix PR
                  </>
                )}
              </button>
            </form>
          ) : (
            <div style={{ textAlign: "center", padding: "36px 16px" }}>
              <Github size={34} style={{ color: "var(--muted)", marginBottom: 10 }} />
              <div style={{ fontWeight: 600, marginBottom: 6 }}>Connect your GitHub account</div>
              <div style={{ fontSize: "0.85rem", color: "var(--muted)", marginBottom: 16 }}>
                Sign in with GitHub OAuth to pick any repository and pull request without copying tokens.
              </div>
              <a
                href={api.getGithubLoginUrl()}
                className="btn btn-primary"
                style={{ textDecoration: "none" }}
              >
                <Github size={16} /> Connect GitHub
              </a>
            </div>
          )
        ) : (
          <form onSubmit={handleManualTriage}>
            <div style={{ marginBottom: 12 }}>
              <label>Load Example</label>
              <select value={presetKey} onChange={(e) => handlePresetChange(e.target.value)}>
                {Object.keys(SAMPLE_PRESETS).map((k) => (
                  <option key={k} value={k}>
                    {k}
                  </option>
                ))}
              </select>
            </div>

            <div className="field-row">
              <div>
                <label>Repository (owner/name)</label>
                <input value={repo} onChange={(e) => setRepo(e.target.value)} />
              </div>
              <div>
                <label>Pull Request #</label>
                <input
                  type="number"
                  min={1}
                  value={prNumber}
                  onChange={(e) => setPrNumber(e.target.value)}
                />
              </div>
              <div>
                <label>Test Command</label>
                <input
                  placeholder="e.g. pytest -q"
                  value={testCmd}
                  onChange={(e) => setTestCmd(e.target.value)}
                />
              </div>
            </div>

            <div style={{ marginBottom: 12 }}>
              <label>Code Changes (git diff)</label>
              <textarea rows={6} value={diff} onChange={(e) => setDiff(e.target.value)} />
            </div>

            <div style={{ marginBottom: 12 }}>
              <label>Error / Build Logs</label>
              <textarea rows={3} value={ciLogs} onChange={(e) => setCiLogs(e.target.value)} />
            </div>

            <div style={{ marginBottom: 16 }}>
              <label>Project Files (JSON)</label>
              <textarea rows={7} value={filesJson} onChange={(e) => setFilesJson(e.target.value)} />
            </div>

            <button className="btn btn-primary" type="submit" disabled={running} style={{ width: "100%" }}>
              {running ? (
                <>
                  <Loader2 size={16} /> Analyzing &amp; Testing Fix...
                </>
              ) : (
                <>
                  <Play size={16} /> Analyze &amp; Fix PR
                </>
              )}
            </button>
          </form>
        )}
      </div>

      <ReportPanel
        report={activeReport}
        onDecision={onDecision}
        deciding={deciding}
        githubConnected={Boolean(auth?.connected)}
      />
    </div>
  );
}
