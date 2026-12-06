// One place where the app talks to the EyeGuard FastAPI backend (same API as the website).
import { Platform } from "react-native";

// Default server address. On a phone this must be the laptop's Wi-Fi address, e.g. http://192.168.1.5:8000
export const DEFAULT_SERVER = Platform.OS === "web" ? "http://localhost:8000" : "http://192.168.1.100:8000";

let server = DEFAULT_SERVER;
let token = null;
let onUnauthorized = null;

export const setServer = (url) => { server = (url || DEFAULT_SERVER).trim().replace(/\/+$/, ""); };
export const getServer = () => server;
export const setToken = (t) => { token = t; };
export const setUnauthorizedHandler = (fn) => { onUnauthorized = fn; };

export class ApiError extends Error {
  constructor(message, status, data) {
    super(message);
    this.status = status;
    this.data = data;
  }
}

// FastAPI errors: {"detail": "text"} or {"detail": {"message": ...}} or a list of validation errors
function detailText(j) {
  if (!j) return "";
  if (typeof j.detail === "string") return j.detail;
  if (j.detail && typeof j.detail.message === "string") return j.detail.message;
  if (Array.isArray(j.detail)) return j.detail.map((d) => String(d.msg || "").replace(/^Value error, /, "")).join(" ");
  return "";
}

/**
 * api("/api/scans", { method: "POST", json: {...} | form: FormData, timeout: ms })
 * Adds the login token, turns errors into readable messages, and returns parsed JSON.
 */
export async function api(path, opts = {}) {
  const headers = { Accept: "application/json" };
  if (token) headers.Authorization = "Bearer " + token;
  let body;
  if (opts.json !== undefined) { headers["Content-Type"] = "application/json"; body = JSON.stringify(opts.json); }
  if (opts.form) body = opts.form;                      // multipart: fetch sets the boundary itself
  const ctrl = new AbortController();
  const timer = setTimeout(() => ctrl.abort(), opts.timeout || 30000);
  let r;
  try {
    r = await fetch(server + path, { method: opts.method || "GET", headers, body, signal: ctrl.signal });
  } catch (e) {
    throw new ApiError(
      e.name === "AbortError"
        ? "The server took too long to answer."
        : `Cannot reach the server at ${server}. Check the address and that the phone and laptop are on the same Wi-Fi.`,
      0);
  } finally {
    clearTimeout(timer);
  }
  let j = null;
  try { j = await r.json(); } catch { /* not JSON */ }
  if (r.status === 401 && token && onUnauthorized) onUnauthorized(detailText(j) || "Please sign in again.");
  if (!r.ok) throw new ApiError(detailText(j) || `Request failed (${r.status}).`, r.status, j && j.detail);
  return j;
}

// Health check used by the "Server" screen
export async function ping(url) {
  const base = (url || server).trim().replace(/\/+$/, "");
  const ctrl = new AbortController();
  const timer = setTimeout(() => ctrl.abort(), 6000);
  try {
    const r = await fetch(base + "/api/health", { signal: ctrl.signal });
    return r.ok ? await r.json() : null;
  } catch {
    return null;
  } finally {
    clearTimeout(timer);
  }
}

export const imageUri = (b64, type = "png") => (b64 ? `data:image/${type};base64,${b64}` : null);
