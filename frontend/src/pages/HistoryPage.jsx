import React, { useEffect, useState } from "react";
import { History } from "lucide-react";
import { api } from "../api";
import ReportPanel, { statusBadgeClass, statusLabel } from "../components/ReportPanel";

export default function HistoryPage({ auth, onDecision, deciding, setError }) {
  const [runs, setRuns] = useState([]);
  const [selected, setSelected] = useState(null);

  function loadRuns() {
    api.listRuns().then(setRuns).catch((e) => setError(e.message));
  }

  useEffect(() => {
    loadRuns();
  }, []);

  async function handleLocalDecision(runId, approve, postToGithub) {
    const updated = await onDecision(runId, approve, postToGithub);
    if (updated) {
      setSelected(updated);
      setRuns((prev) => prev.map((r) => (r.run_id === runId ? updated : r)));
    }
  }

  return (
    <div className="grid-2">
      <div className="card">
        <div className="card-header">
          <h2 className="card-title">
            <History size={18} /> Past Reviews ({runs.length})
          </h2>
          <button className="btn" onClick={loadRuns}>
            Refresh
          </button>
        </div>
        {runs.length === 0 ? (
          <div style={{ color: "var(--muted)", fontSize: "0.88rem" }}>No reviews yet.</div>
        ) : (
          runs.map((r) => (
            <div key={r.run_id} className="run-row" onClick={() => setSelected(r)}>
              <div>
                <div style={{ fontWeight: 600, fontSize: "0.9rem" }}>
                  {r.repo} #{r.pr_number}
                </div>
                <div style={{ fontSize: "0.76rem", color: "var(--muted)" }}>
                  ID: <code>{r.run_id}</code> · {r.attempts} attempt(s)
                </div>
              </div>
              <div style={{ display: "flex", gap: 8, alignItems: "center" }}>
                {r.patch_verified && <span className="badge green">Tests Passed</span>}
                <span className={`badge ${statusBadgeClass(r.status)}`}>{statusLabel(r.status)}</span>
              </div>
            </div>
          ))
        )}
      </div>
      <ReportPanel
        report={selected}
        onDecision={handleLocalDecision}
        deciding={deciding}
        githubConnected={Boolean(auth?.connected)}
      />
    </div>
  );
}
