const API_BASE = import.meta.env.VITE_API_BASE || "/api";

async function request(path, options = {}) {
  const res = await fetch(`${API_BASE}${path}`, {
    credentials: "include",
    headers: { "Content-Type": "application/json", ...(options.headers || {}) },
    ...options,
  });
  if (!res.ok) {
    const text = await res.text();
    throw new Error(`${res.status} ${res.statusText}: ${text}`);
  }
  return res.json();
}

export const api = {
  health: () => request("/health"),
  authMe: () => request("/auth/me"),
  logout: () => request("/auth/logout", { method: "POST" }),
  getGithubLoginUrl: () => `${API_BASE}/auth/github/login`,

  listRepos: () => request("/github/repos"),
  listPulls: (owner, repo) => request(`/github/repos/${owner}/${repo}/pulls`),
  triageGithubPr: (payload) =>
    request("/github/triage-pr", { method: "POST", body: JSON.stringify(payload) }),

  runTriage: (payload) =>
    request("/triage", { method: "POST", body: JSON.stringify(payload) }),
  listRuns: (limit = 50) => request(`/runs?limit=${limit}`),
  getRun: (runId) => request(`/runs/${runId}`),
  approveRun: (runId, postToGithub = false) =>
    request(`/runs/${runId}/approve`, {
      method: "POST",
      body: JSON.stringify({ post_to_github: postToGithub }),
    }),
  rejectRun: (runId) => request(`/runs/${runId}/reject`, { method: "POST" }),
  runEvals: () => request("/evals/run", { method: "POST" }),
};
