import React, { Suspense, lazy, useEffect, useState } from "react";
import { Activity, FlaskConical, History, Loader2 } from "lucide-react";
import { api } from "./api";
import TopBar from "./components/TopBar";

const ReviewPage = lazy(() => import("./pages/ReviewPage"));
const HistoryPage = lazy(() => import("./pages/HistoryPage"));
const EvalsPage = lazy(() => import("./pages/EvalsPage"));

export default function App() {
  const [tab, setTab] = useState("review");
  const [online, setOnline] = useState(false);
  const [auth, setAuth] = useState({ connected: false });
  const [error, setError] = useState("");
  const [activeReport, setActiveReport] = useState(null);
  const [deciding, setDeciding] = useState(false);

  useEffect(() => {
    api.health().then(() => setOnline(true)).catch(() => setOnline(false));
    api.authMe().then(setAuth).catch(() => setAuth({ connected: false }));
  }, []);

  async function handleLogout() {
    await api.logout();
    setAuth({ connected: false });
  }

  async function handleDecision(runId, approve, postToGithub = false) {
    setDeciding(true);
    setError("");
    try {
      const updated = approve
        ? await api.approveRun(runId, postToGithub)
        : await api.rejectRun(runId);
      if (activeReport?.run_id === runId) setActiveReport(updated);
      return updated;
    } catch (err) {
      setError(err.message);
      return null;
    } finally {
      setDeciding(false);
    }
  }

  return (
    <div className="app-shell">
      <TopBar online={online} auth={auth} onLogout={handleLogout} />

      <nav className="nav-tabs">
        <button
          className={`tab-btn ${tab === "review" ? "active" : ""}`}
          onClick={() => setTab("review")}
        >
          <Activity size={16} /> Review PR
        </button>
        <button
          className={`tab-btn ${tab === "history" ? "active" : ""}`}
          onClick={() => setTab("history")}
        >
          <History size={16} /> Past Reviews
        </button>
        <button
          className={`tab-btn ${tab === "evals" ? "active" : ""}`}
          onClick={() => setTab("evals")}
        >
          <FlaskConical size={16} /> Accuracy Checks
        </button>
      </nav>

      <main className="main-content">
        {error && <div className="alert-err">{error}</div>}

        <Suspense
          fallback={
            <div className="card" style={{ padding: 32, textAlign: "center", color: "var(--muted)" }}>
              <Loader2 size={20} /> Loading...
            </div>
          }
        >
          {tab === "review" && (
            <ReviewPage
              auth={auth}
              activeReport={activeReport}
              setActiveReport={setActiveReport}
              onDecision={handleDecision}
              deciding={deciding}
              setError={setError}
            />
          )}
          {tab === "history" && (
            <HistoryPage
              auth={auth}
              onDecision={handleDecision}
              deciding={deciding}
              setError={setError}
            />
          )}
          {tab === "evals" && <EvalsPage setError={setError} />}
        </Suspense>
      </main>
    </div>
  );
}
