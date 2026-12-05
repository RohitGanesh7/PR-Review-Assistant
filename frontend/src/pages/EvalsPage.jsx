import React, { useState } from "react";
import { FlaskConical, Loader2, Play } from "lucide-react";
import { api } from "../api";

export default function EvalsPage({ setError }) {
  const [loading, setLoading] = useState(false);
  const [summary, setSummary] = useState(null);

  async function handleRun() {
    setLoading(true);
    setError("");
    try {
      const data = await api.runEvals();
      setSummary(data);
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="card">
      <div className="card-header">
        <div>
          <h2 className="card-title">
            <FlaskConical size={18} /> Accuracy Checks
          </h2>
          <div style={{ fontSize: "0.82rem", color: "var(--muted)", marginTop: 4 }}>
            Tests the AI on sample buggy and clean PRs to measure fix accuracy.
          </div>
        </div>
        <button className="btn btn-primary" disabled={loading} onClick={handleRun}>
          {loading ? (
            <>
              <Loader2 size={16} /> Running Checks...
            </>
          ) : (
            <>
              <Play size={16} /> Run Accuracy Checks
            </>
          )}
        </button>
      </div>

      {summary && (
        <>
          <div className="kpi-grid">
            <div className="kpi">
              <div className="kpi-label">Fixes Passed Tests</div>
              <div className="kpi-value">{Math.round(summary.patch_pass_rate * 100)}%</div>
            </div>
            <div className="kpi">
              <div className="kpi-label">Root-Cause Accuracy</div>
              <div className="kpi-value">{Math.round(summary.root_cause_accuracy * 100)}%</div>
            </div>
            <div className="kpi">
              <div className="kpi-label">False Alarms</div>
              <div className="kpi-value">{Math.round(summary.false_positive_rate * 100)}%</div>
            </div>
            <div className="kpi">
              <div className="kpi-label">Average Speed</div>
              <div className="kpi-value">{(summary.avg_latency_ms / 1000).toFixed(1)}s</div>
            </div>
          </div>

          <table className="table">
            <thead>
              <tr>
                <th>Test Case</th>
                <th>Has Bug</th>
                <th>Fix Passed Tests</th>
                <th>Found Root Cause</th>
                <th>False Alarm</th>
                <th>Speed</th>
              </tr>
            </thead>
            <tbody>
              {summary.results.map((row) => (
                <tr key={row.case_id}>
                  <td>
                    <code>{row.case_id}</code>
                  </td>
                  <td>{row.expect_bug ? "Yes" : "No"}</td>
                  <td>
                    <span className={`badge ${row.patch_verified ? "green" : "amber"}`}>
                      {row.patch_verified ? "Yes" : "No"}
                    </span>
                  </td>
                  <td>{row.root_cause_match ? "Yes" : "No"}</td>
                  <td>
                    <span className={`badge ${row.false_positive ? "red" : "green"}`}>
                      {row.false_positive ? "Yes" : "No"}
                    </span>
                  </td>
                  <td>{(row.latency_ms / 1000).toFixed(1)}s</td>
                </tr>
              ))}
            </tbody>
          </table>
        </>
      )}
    </div>
  );
}
