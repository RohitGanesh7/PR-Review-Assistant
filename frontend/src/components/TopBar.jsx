import React from "react";
import { Github, LogOut, ShieldCheck } from "lucide-react";
import { api } from "../api";

export default function TopBar({ online, auth, onLogout }) {
  return (
    <header className="topbar">
      <div className="brand">
        <div className="brand-icon">
          <ShieldCheck size={20} />
        </div>
        <div>
          <h1>PR Review &amp; CI Fix Assistant</h1>
          <p>Automatically find bugs, test fixes, and review pull requests</p>
        </div>
      </div>

      <div style={{ display: "flex", alignItems: "center", gap: 10 }}>
        {auth?.connected ? (
          <div className="health-pill">
            {auth.avatar_url && (
              <img
                src={auth.avatar_url}
                alt={auth.username}
                style={{ width: 20, height: 20, borderRadius: "50%" }}
              />
            )}
            <span>@{auth.username}</span>
            <button
              className="btn"
              style={{ padding: "2px 8px", fontSize: "0.75rem" }}
              onClick={onLogout}
              title="Disconnect GitHub"
            >
              <LogOut size={13} /> Disconnect
            </button>
          </div>
        ) : (
          <a
            href={api.getGithubLoginUrl()}
            className="btn btn-primary"
            style={{ textDecoration: "none" }}
          >
            <Github size={16} /> Connect GitHub
          </a>
        )}

        <div className="health-pill">
          <span className={`dot ${online ? "ok" : "err"}`} />
          <span>{online ? "Connected" : "Backend Offline"}</span>
        </div>
      </div>
    </header>
  );
}
