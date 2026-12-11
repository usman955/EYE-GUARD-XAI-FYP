// One place where the app talks to the EyeGuard FastAPI backend (same API as the website).
import { Platform } from "react-native";
import Constants from "expo-constants";

// Default server address. A build for the university server sets EXPO_PUBLIC_EYEGUARD_SERVER (in eas.json),
// so users never type it. Otherwise: the laptop's Wi-Fi address, e.g. http://192.168.1.5:8000
const BUILT_IN_SERVER = (process.env.EXPO_PUBLIC_EYEGUARD_SERVER || "").trim().replace(/\/+$/, "");

// In Expo Go the laptop that serves the app (Metro, port 8081) also runs the EyeGuard server
// (port 8000), so its Wi-Fi address is known: use it automatically.
function laptopServer() {
  const uri = Constants.expoConfig?.hostUri || Constants.expoGoConfig?.debuggerHost
    || Constants.manifest2?.extra?.expoGo?.debuggerHost || "";
  const host = String(uri).split("/")[0].split(":")[0];
  return host && isPrivateHost("http://" + host) ? `http://${host}:8000` : null;
}
export const DEV_SERVER = Platform.OS === "web" ? null : laptopServer();

export const DEFAULT_SERVER = BUILT_IN_SERVER || DEV_SERVER
  || (Platform.OS === "web" ? "http://localhost:8000" : "http://192.168.1.100:8000");

let server = DEFAULT_SERVER;
let token = null;
let onUnauthorized = null;

export const setServer = (url) => { server = (url || DEFAULT_SERVER).trim().replace(/\/+$/, ""); };

// Plain http:// is only allowed inside a home/college network (or this device). Anything on the internet
// must use https://, so passwords, tokens and medical images always travel encrypted.
export function isPrivateHost(url) {
  const m = /^[a-z]+:\/\/([^/:?#]+|\[[^\]]+\])/i.exec(String(url || "").trim());
  if (!m) return false;
  const host = m[1].toLowerCase().replace(/^\[|\]$/g, "");
  if (host === "localhost" || host === "::1" || host.endsWith(".local")) return true;
  const p = host.split(".").map(Number);
  if (p.length !== 4 || p.some((n) => !Number.isInteger(n) || n < 0 || n > 255)) return false;
  return p[0] === 10 || p[0] === 127 || (p[0] === 192 && p[1] === 168) || (p[0] === 172 && p[1] >= 16 && p[1] <= 31);
}
export const isSecureAddress = (url) => /^https:\/\//i.test(String(url || "").trim()) || isPrivateHost(url);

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
  if (!isSecureAddress(server)) {
    throw new ApiError("This server address is on the internet but does not use https://. Change it on the Server screen.", 0);
  }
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
  if (j === null) {                                     // answered, but not with EyeGuard data (e.g. Expo on :8081)
    throw new ApiError(`${server} answered, but it is not the EyeGuard server. Tap Change below and use the laptop address with port 8000 (8081 is Expo).`, r.status);
  }
  return j;
}

// 8081 is Expo's port, not the EyeGuard server: correct it to 8000.
export const fixPort = (url) => String(url || "").replace(/:8081(\/|$)/, ":8000$1");

// Health check used by the "Server" screen
export async function ping(url) {
  const base = (url || server).trim().replace(/\/+$/, "");
  if (!isSecureAddress(base)) return null;
  const ctrl = new AbortController();
  const timer = setTimeout(() => ctrl.abort(), 6000);
  try {
    const r = await fetch(base + "/api/health", { signal: ctrl.signal });
    if (!r.ok) return null;
    const j = await r.json();
    return j && typeof j.status === "string" ? j : null;     // must really be an EyeGuard server
  } catch {
    return null;
  } finally {
    clearTimeout(timer);
  }
}

export const imageUri = (b64, type = "png") => (b64 ? `data:image/${type};base64,${b64}` : null);
