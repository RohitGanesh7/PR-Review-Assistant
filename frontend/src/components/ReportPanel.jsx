import React, { useState } from "react";
import {
  AlertTriangle,
  Bot,
  CheckCircle2,
  GitPullRequest,
  Terminal,
  XCircle,
} from "lucide-react";

export function statusBadgeClass(status) {
  if (status === "approved") return "green";
  if (status === "rejected" || status === "failed") return "red";
  if (status === "awaiting_approval") return "amber";
  return "blue";
}

export function statusLabel(status) {
  const labels = {
    awaiting_approval: "Needs Approval",
    approved: "Approved",
    rejected: "Rejected",
    running: "Running",
    queued: "Queued",
    failed: "Failed",
  };
  return labels[status] || status;
}

export default function ReportPanel({ report, onDecision, deciding, githubConnected }) {
  const [postToGithub, setPostToGithub] = useState(false);

  if (!report) {
    return (
      <div className="card" style={{ display: "grid", placeItems: "center", minHeight: 420 }}>
        <div style={{ textAlign: "center", color: "var(--muted)" }}>
          <Bot size={40} style={{ marginBottom: 10, opacity: 0.7 }} />
          <div>Submit a PR on the left to see why it failed and get a tested code fix.</div>
        </div>
      </div>
    );
  }

  return (
    <div className="card">
      <div className="card-header">
        <h2 className="card-title">
          <GitPullRequest size={18} />
          {report.repo} #{report.pr_number}
        </h2>
        <span className={`badge ${statusBadgeClass(report.status)}`}>{statusLabel(report.status)}</span>
      </div>

      {report.error && <div className="alert-err">{report.error}</div>}

      <div className="kpi-grid">
        <div className="kpi">
          <div className="kpi-label">Tests After Fix</div>
          <div className="kpi-value">
            {report.patch_verified ? (
              <span className="badge green">
                <CheckCircle2 size={13} /> Passed
              </span>
            ) : (
              <span className="badge amber">Not Verified</span>
            )}
          </div>
        </div>
        <div className="kpi">
          <div className="kpi-label">AI Confidence</div>
          <div className="kpi-value">{Math.round((report.confidence || 0) * 100)}%</div>
        </div>
        <div className="kpi">
          <div className="kpi-label">Fix Attempts</div>
          <div className="kpi-value">{report.attempts}</div>
        </div>
        <div className="kpi">
          <div className="kpi-label">Response Time</div>
          <div className="kpi-value">{(report.latency_ms / 1000).toFixed(1)}s</div>
        </div>
      </div>

      <div style={{ marginBottom: 16 }}>
        <label>What Happened</label>
        <div style={{ fontSize: "0.9rem" }}>{report.summary || "—"}</div>
      </div>

      <div style={{ marginBottom: 16 }}>
        <label>Why It Failed</label>
        <div style={{ fontSize: "0.9rem" }}>{report.root_cause || "—"}</div>
      </div>

      {report.findings?.length > 0 && (
        <div style={{ marginBottom: 16 }}>
          <label>Issues Found ({report.findings.length})</label>
          {report.findings.map((f, idx) => (
            <div key={idx} className="finding-item">
              <div style={{ display: "flex", justifyContent: "space-between", marginBottom: 4 }}>
                <strong>{f.title}</strong>
                <span className="badge amber">
                  <AlertTriangle size={12} /> {f.severity}
                </span>
              </div>
              <div style={{ fontSize: "0.78rem", color: "var(--muted)", marginBottom: 6 }}>
                <code>
                  {f.file_path}:{f.line_start}
                </code>
              </div>
              <div style={{ fontSize: "0.84rem" }}>{f.explanation}</div>
            </div>
          ))}
        </div>
      )}

      {report.patch && (
        <div style={{ marginBottom: 16 }}>
          <label>
            Suggested Code Fix — <code>{report.patch.file_path}</code>
          </label>
          <div style={{ fontSize: "0.82rem", color: "var(--muted)", marginBottom: 8 }}>
            {report.patch.rationale}
          </div>
          <div className="grid-2" style={{ gap: 10 }}>
            <div>
              <label>Current Code</label>
              <pre className="code-block" style={{ borderColor: "rgba(207,34,46,0.35)" }}>
                {report.patch.original_snippet}
              </pre>
            </div>
            <div>
              <label>Fixed Code</label>
              <pre className="code-block" style={{ borderColor: "rgba(26,127,55,0.35)" }}>
                {report.patch.patched_snippet}
              </pre>
            </div>
          </div>
        </div>
      )}

      <details style={{ marginBottom: 16 }}>
        <summary style={{ cursor: "pointer", fontSize: "0.84rem", color: "var(--muted)" }}>
          <Terminal size={14} style={{ verticalAlign: "middle", marginRight: 6 }} />
          Test Output Logs
        </summary>
        <div style={{ marginTop: 10, display: "grid", gap: 10 }}>
          {report.baseline_sandbox && (
            <div>
              <label>Before Fix (exit code {report.baseline_sandbox.exit_code})</label>
              <pre className="code-block">
                {(report.baseline_sandbox.stdout + "\n" + report.baseline_sandbox.stderr).trim() ||
                  "(empty)"}
              </pre>
            </div>
          )}
          {report.verified_sandbox && (
            <div>
              <label>After Fix (exit code {report.verified_sandbox.exit_code})</label>
              <pre className="code-block">
                {(report.verified_sandbox.stdout + "\n" + report.verified_sandbox.stderr).trim() ||
                  "(empty)"}
              </pre>
            </div>
          )}
        </div>
      </details>

      {report.status === "awaiting_approval" && onDecision && (
        <div style={{ paddingTop: 12, borderTop: "1px solid var(--border)" }}>
          {githubConnected && (
            <label style={{ display: "flex", alignItems: "center", gap: 8, marginBottom: 10, cursor: "pointer" }}>
              <input
                type="checkbox"
                style={{ width: "auto" }}
                checked={postToGithub}
                onChange={(e) => setPostToGithub(e.target.checked)}
              />
              Post this review comment directly to GitHub PR #{report.pr_number}
            </label>
          )}
          <div style={{ display: "flex", gap: 10 }}>
            <button
              className="btn btn-approve"
              disabled={deciding}
              onClick={() => onDecision(report.run_id, true, postToGithub)}
            >
              <CheckCircle2 size={16} /> Approve Fix
            </button>
            <button
              className="btn btn-reject"
              disabled={deciding}
              onClick={() => onDecision(report.run_id, false, false)}
            >
              <XCircle size={16} /> Reject
            </button>
          </div>
        </div>
      )}
    </div>
  );
}
