const BASE = import.meta.env.VITE_API_URL || "";

export const session = {
  token: () => localStorage.getItem("token"),
  user: () => {
    try { return JSON.parse(localStorage.getItem("user")); } catch { return null; }
  },
  save: (token, user) => { localStorage.setItem("token", token); localStorage.setItem("user", JSON.stringify(user)); },
  setUser: (u) => localStorage.setItem("user", JSON.stringify(u)),
  clear: () => { localStorage.removeItem("token"); localStorage.removeItem("user"); },
};

async function request(path, { method = "GET", body } = {}) {
  const token = session.token();
  const res = await fetch(`${BASE}/api${path}`, {
    method,
    headers: { "Content-Type": "application/json", ...(token ? { Authorization: `Bearer ${token}` } : {}) },
    body: body !== undefined ? JSON.stringify(body) : undefined,
  });
  if (res.status === 401 && !path.startsWith("/auth/login")) {
    session.clear();
    window.location.href = "/login";
    throw new Error("Your session has expired. Please sign in again.");
  }
  const data = await res.json().catch(() => null);
  if (!res.ok) {
    const d = data && data.detail;
    throw new Error(typeof d === "string" ? d : d ? JSON.stringify(d) : `Request failed (${res.status})`);
  }
  return data;
}

export const api = {
  get: (p) => request(p),
  post: (p, body = {}) => request(p, { method: "POST", body }),
  patch: (p, body = {}) => request(p, { method: "PATCH", body }),
  put: (p, body = {}) => request(p, { method: "PUT", body }),
  del: (p, body) => request(p, body === undefined ? { method: "DELETE" } : { method: "DELETE", body }),
};

export const qs = (obj) => {
  const p = new URLSearchParams();
  Object.entries(obj).forEach(([k, v]) => { if (v !== "" && v !== null && v !== undefined) p.set(k, v); });
  const s = p.toString();
  return s ? `?${s}` : "";
};
