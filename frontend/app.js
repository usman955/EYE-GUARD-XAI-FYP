/* EyeGuard-XAI web app: sign-in, role-based pages, scans, explanations, chat. No build step. */
"use strict";

// ------------------------------------------------------------------ helpers
const $app = document.getElementById("app");
const store = {
  get(k) { try { return localStorage.getItem(k); } catch { return null; } },
  set(k, v) { try { v == null ? localStorage.removeItem(k) : localStorage.setItem(k, v); } catch { /* private mode */ } },
};
let TOKEN = store.get("eg_token");
// Light colours by default; the viewer can switch to dark (remembered in this browser).
let THEME = store.get("eg_theme") === "dark" ? "dark" : "light";
document.documentElement.setAttribute("data-theme", THEME);
function toggleTheme(btn) {
  THEME = THEME === "dark" ? "light" : "dark";
  document.documentElement.setAttribute("data-theme", THEME); store.set("eg_theme", THEME);
  if (btn) btn.textContent = THEME === "dark" ? "Light mode" : "Dark mode";
}
let ME = null;

function h(tag, attrs, ...kids) {
  const el = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs || {})) {
    if (v == null || v === false) continue;
    if (k === "class") el.className = v;
    else if (k === "style") el.setAttribute("style", v);
    else if (k.startsWith("on")) el.addEventListener(k.slice(2), v);
    else if (k === "html") el.innerHTML = v;            // only used with static strings
    else el.setAttribute(k, v === true ? "" : v);
  }
  for (const c of kids.flat(Infinity)) if (c != null && c !== false) el.append(c.nodeType ? c : String(c));
  return el;
}
const svg = (markup, cls) => { const s = h("span", { class: cls || "", html: markup, "aria-hidden": "true" }); return s.firstChild; };
function toast(msg) {
  const t = document.getElementById("toast"); t.textContent = msg; t.classList.add("show");
  clearTimeout(toast._t); toast._t = setTimeout(() => t.classList.remove("show"), 2600);
}
const pct = (p, d = 1) => (100 * (+p || 0)).toFixed(d) + "%";
const fmtDate = (s) => s ? new Date(s).toLocaleDateString(undefined, { day: "numeric", month: "short", year: "numeric" }) : "";
const fmtTime = (s) => s ? new Date(s).toLocaleString(undefined, { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" }) : "";
const NAMES = {
  diabetic_retinopathy: "Diabetic retinopathy", amd: "Age-related macular degeneration", glaucoma: "Glaucoma",
  hypertensive_retinopathy: "Hypertensive retinopathy", normal: "Normal", other_disease: "Other eye condition", uncertain: "Uncertain",
};
const EYE = { left: "Left eye", right: "Right eye", unknown: "Eye not recorded" };
const isClinician = () => ME && (ME.role === "doctor" || ME.role === "admin");

class ApiError extends Error { constructor(msg, status, data) { super(msg); this.status = status; this.data = data; } }
async function api(path, opts = {}) {
  const o = { method: opts.method || "GET", headers: { ...(opts.headers || {}) } };
  if (TOKEN) o.headers.Authorization = "Bearer " + TOKEN;
  if (opts.json !== undefined) { o.headers["Content-Type"] = "application/json"; o.body = JSON.stringify(opts.json); }
  if (opts.form) o.body = opts.form;
  const r = await fetch(path, o);
  if (opts.raw) { if (!r.ok) throw new ApiError(await errText(r), r.status); return r; }
  let j = null; try { j = await r.json(); } catch { /* non-JSON */ }
  if (r.status === 401 && path !== "/api/auth/login") { signOut((j && j.detail) || "Sign in to continue."); throw new ApiError("signed out", 401); }
  if (!r.ok) throw new ApiError(detail(j) || `Request failed (${r.status}).`, r.status, j && j.detail);
  return j;
}
async function errText(r) { try { return detail(await r.json()); } catch { return `Request failed (${r.status}).`; } }
function detail(j) {
  if (!j) return "";
  if (typeof j.detail === "string") return j.detail;
  if (j.detail && typeof j.detail.message === "string") return j.detail.message;
  if (Array.isArray(j.detail)) return j.detail.map(d => d.msg.replace(/^Value error, /, "")).join(" ");
  return "";
}

// ------------------------------------------------------------------ icons
const I = {
  logo: `<svg viewBox="0 0 32 32"><circle cx="16" cy="16" r="15" fill="none" stroke="currentColor" stroke-width="2"/><circle cx="16" cy="16" r="9" fill="#e8892e"/><circle cx="19.5" cy="13.5" r="3.2" fill="#ffe3b8"/><path d="M9 19c3 2.5 6 3 9.5 1.6" stroke="#7a1f12" stroke-width="1.3" fill="none" stroke-linecap="round"/></svg>`,
  home: `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M3 11l9-7 9 7"/><path d="M5 10v10h14V10"/></svg>`,
  scan: `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><circle cx="12" cy="12" r="4"/><path d="M3 8V5a2 2 0 0 1 2-2h3M16 3h3a2 2 0 0 1 2 2v3M21 16v3a2 2 0 0 1-2 2h-3M8 21H5a2 2 0 0 1-2-2v-3"/></svg>`,
  people: `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><circle cx="9" cy="8" r="3.5"/><path d="M2.5 20c.8-3.6 3.4-5.5 6.5-5.5s5.7 1.9 6.5 5.5"/><path d="M16 4.6a3.5 3.5 0 0 1 0 6.8M18 14.8c1.9.7 3.1 2.4 3.5 5.2"/></svg>`,
  history: `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><path d="M3 12a9 9 0 1 0 3-6.7L3 8"/><path d="M3 3v5h5M12 7v5l3 2"/></svg>`,
  book: `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linejoin="round"><path d="M4 5a2 2 0 0 1 2-2h13v16H6a2 2 0 0 0-2 2z"/><path d="M4 21V5M8 7h7"/></svg>`,
  shield: `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linejoin="round"><path d="M12 3l8 3v6c0 4.5-3.4 8-8 9-4.6-1-8-4.5-8-9V6z"/></svg>`,
  sliders: `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><path d="M4 6h10M18 6h2M4 12h4M12 12h8M4 18h12M20 18h0"/><circle cx="16" cy="6" r="2"/><circle cx="10" cy="12" r="2"/><circle cx="18" cy="18" r="2"/></svg>`,
  user: `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><circle cx="12" cy="8" r="4"/><path d="M4 21c1-4.5 4.2-6.5 8-6.5s7 2 8 6.5"/></svg>`,
};

function retinaArt() {
  return svg(`<svg class="retina" viewBox="0 0 400 400" role="img" aria-label="Illustration of a retina">
  <defs>
    <radialGradient id="fg" cx="45%" cy="48%" r="60%"><stop offset="0" stop-color="#f6a75a"/><stop offset=".55" stop-color="#e07a2a"/><stop offset=".86" stop-color="#9e3d12"/><stop offset="1" stop-color="#3b1406"/></radialGradient>
    <radialGradient id="disc" cx="50%" cy="50%" r="50%"><stop offset="0" stop-color="#fff6d8"/><stop offset=".6" stop-color="#ffd68a"/><stop offset="1" stop-color="#f2a64e" stop-opacity="0"/></radialGradient>
    <radialGradient id="mac" cx="50%" cy="50%" r="50%"><stop offset="0" stop-color="#7a2a0c" stop-opacity=".75"/><stop offset="1" stop-color="#b54b16" stop-opacity="0"/></radialGradient>
    <linearGradient id="sw" x1="0" x2="1"><stop offset="0" stop-color="#ffe3b8" stop-opacity="0"/><stop offset="1" stop-color="#ffe3b8" stop-opacity=".55"/></linearGradient>
    <clipPath id="cl"><circle cx="200" cy="200" r="182"/></clipPath>
  </defs>
  <circle cx="200" cy="200" r="196" fill="none" stroke="#e8892e" stroke-opacity=".35" stroke-width="2"/>
  <circle cx="200" cy="200" r="182" fill="url(#fg)"/>
  <g clip-path="url(#cl)">
    <circle cx="150" cy="208" r="46" fill="url(#mac)"/>
    <circle cx="276" cy="190" r="40" fill="url(#disc)"/>
    <circle cx="276" cy="190" r="12" fill="#fffaf0" opacity=".85"/>
    <g stroke-width="5">
      <path class="vessel" d="M268 180 C238 122 168 98 92 138"/>
      <path class="vessel" d="M268 200 C238 262 168 292 92 252"/>
      <path class="vessel" d="M284 178 C312 140 334 108 352 90"/>
      <path class="vessel" d="M284 202 C316 242 334 274 350 304"/>
    </g>
    <g stroke-width="2.6">
      <path class="vessel thin" d="M205 116 C186 92 156 74 124 66"/>
      <path class="vessel thin" d="M150 112 C122 124 98 166 88 200"/>
      <path class="vessel thin" d="M205 276 C186 302 156 322 124 332"/>
      <path class="vessel thin" d="M150 288 C122 276 98 236 88 206"/>
      <path class="vessel thin" d="M290 190 C322 190 352 186 380 180"/>
      <path class="vessel thin" d="M184 140 C170 166 164 184 162 196"/>
      <path class="vessel thin" d="M184 262 C170 238 164 222 162 214"/>
    </g>
    <path class="sweep" d="M200 200 L382 200 A182 182 0 0 0 330 72 Z" fill="url(#sw)"/>
  </g></svg>`);
}

// ------------------------------------------------------------------ session
function signOut(msg) {
  TOKEN = null; ME = null; store.set("eg_token", null);
  location.hash = "#/login"; render(msg);
}
async function loadMe() {
  if (!TOKEN) return null;
  try { ME = await api("/api/auth/me"); } catch { ME = null; }
  return ME;
}

// ------------------------------------------------------------------ router
const routes = [
  [/^#\/login$/, viewLogin, false],
  [/^#\/home$/, viewHome, true],
  [/^#\/new(?:\?patient=(\d+))?$/, viewNewScan, true],
  [/^#\/scans$/, viewScans, true],
  [/^#\/scans\/(\d+)$/, viewScan, true],
  [/^#\/patients$/, viewPatients, true, ["doctor", "admin"]],
  [/^#\/patients\/(\d+)$/, viewPatient, true, ["doctor", "admin"]],
  [/^#\/learn$/, viewLearn, true],
  [/^#\/users$/, viewUsers, true, ["admin"]],
  [/^#\/settings$/, viewSettings, true, ["admin"]],
  [/^#\/account$/, viewAccount, true],
];
window.addEventListener("hashchange", () => render());

async function render(flash) {
  const hash = location.hash || (TOKEN ? "#/home" : "#/login");
  if (!TOKEN && hash !== "#/login") { location.hash = "#/login"; return; }
  if (TOKEN && !ME) await loadMe();
  if (TOKEN && !ME) { TOKEN = null; store.set("eg_token", null); location.hash = "#/login"; return; }
  if (ME && hash === "#/login") { location.hash = "#/home"; return; }
  for (const [rx, view, needsAuth, roles] of routes) {
    const m = hash.match(rx);
    if (!m) continue;
    if (roles && !roles.includes(ME.role)) { location.hash = "#/home"; return; }
    if (!needsAuth) { $app.replaceChildren(view(flash)); return; }
    const main = h("main", { class: "page", id: "main", tabindex: "-1" }, h("p", { class: "loading" }, "Loading…"));
    $app.replaceChildren(shell(main, hash));
    try { await view(main, ...m.slice(1)); } catch (e) { if (e.status !== 401) main.replaceChildren(errorBox(e)); }
    window.scrollTo(0, 0);
    return;
  }
  location.hash = TOKEN ? "#/home" : "#/login";
}
const errorBox = (e) => h("div", { class: "panel" }, h("h2", {}, "This page could not be loaded"), h("p", { class: "muted" }, e.message));

function shell(main, hash) {
  const items = {
    user: [["#/home", "Home", I.home], ["#/new", "New scan", I.scan], ["#/scans", "My scans", I.history], ["#/learn", "Eye health", I.book]],
    doctor: [["#/home", "Dashboard", I.home], ["#/patients", "Patients", I.people], ["#/new", "New scan", I.scan], ["#/scans", "All scans", I.history], ["#/learn", "Disease guide", I.book]],
    admin: [["#/home", "Overview", I.home], ["#/users", "Users", I.shield], ["#/patients", "Patients", I.people], ["#/scans", "Scans", I.history], ["#/settings", "AI assistant", I.sliders]],
  }[ME.role];
  const active = (href) => hash === href || (href !== "#/home" && hash.startsWith(href + "/")) || (href === "#/new" && hash.startsWith("#/new"));
  const roleName = { user: "Personal account", doctor: "Doctor", admin: "Administrator" }[ME.role];
  return h("div", { class: "shell" },
    h("aside", { class: "rail" },
      h("a", { class: "brand", href: "#/home" }, svg(I.logo), h("span", {}, "EyeGuard")),
      h("nav", { "aria-label": "Main" }, items.map(([href, label, icon]) =>
        h("a", { href, "aria-current": active(href) ? "page" : null, title: label }, svg(icon), h("span", {}, label)))),
      h("div", { class: "who" },
        h("a", { href: "#/account", style: "color:inherit;text-decoration:none" }, h("b", {}, ME.name)),
        h("span", {}, roleName),
        h("div", { class: "who-actions" },
          h("button", { onclick: (e) => toggleTheme(e.currentTarget) }, THEME === "dark" ? "Light mode" : "Dark mode"),
          h("button", { onclick: () => signOut("You have signed out.") }, "Sign out")))),
    main);
}
function pageHead(title, sub, ...actions) {
  return h("div", { class: "page-head" }, h("div", {}, h("h1", {}, title), sub ? h("p", {}, sub) : null),
    actions.length ? h("div", { class: "actions" }, actions) : null);
}

// ------------------------------------------------------------------ sign in
const SPECIALTIES = ["Ophthalmology", "General practice / family medicine", "Internal medicine", "Endocrinology", "Cardiology", "Other"];
function viewLogin(flash) {
  let mode = "signin", kind = "patient";
  const err = h("p", { class: "err", role: "alert" }, flash || "");
  const name = h("input", { type: "text", autocomplete: "name" });
  const email = h("input", { type: "email", autocomplete: "email", required: true });
  const pw = h("input", { type: "password", autocomplete: "current-password", required: true, minlength: 8 });
  const pmdc = h("input", { type: "text", placeholder: "e.g. 12345-P", autocomplete: "off" });
  const auth = h("input", { type: "text", value: "PMDC (Pakistan)", list: "licence-authorities", autocomplete: "off" });
  const authList = h("datalist", { id: "licence-authorities" },
    ["PMDC (Pakistan)", "GMC (United Kingdom)", "Saudi Commission for Health Specialties", "Other"].map(v => h("option", { value: v })));
  const inst = h("input", { type: "text", placeholder: "e.g. PIMS Islamabad", autocomplete: "organization" });
  const spec = h("select", {}, SPECIALTIES.map(s => h("option", { value: s }, s)));
  const nameField = h("label", { class: "field" }, "Full name", name);
  const kindSeg = h("div", { class: "seg kind", role: "group", "aria-label": "Account type" },
    [["patient", "I'm a patient"], ["doctor", "I'm a doctor"]].map(([v, l]) =>
      h("button", { type: "button", "aria-pressed": String(v === kind), onclick: () => setKind(v) }, l)));
  const doctorFields = h("div", { class: "doctor-fields" },
    h("label", { class: "field" }, "Medical licence / registration number", pmdc),
    h("label", { class: "field" }, "Issuing authority", auth, authList),
    h("label", { class: "field" }, "Hospital or clinic", inst),
    h("label", { class: "field" }, "Specialty", spec));
  const signupOnly = h("div", { class: "signup-only" }, kindSeg, nameField, doctorFields);
  const title = h("h2", {});
  const sub = h("p", { class: "muted" });
  const submit = h("button", { class: "btn", type: "submit" });
  const sw = h("button", { type: "button", class: "btn quiet", onclick: () => setMode(mode === "signin" ? "signup" : "signin") });
  const card = h("div", { class: "auth-card" });
  function setKind(k) {
    kind = k; [...kindSeg.children].forEach(b => b.setAttribute("aria-pressed", String(b.textContent.includes(k))));
    doctorFields.classList.toggle("hidden", k !== "doctor");
    pmdc.required = auth.required = inst.required = mode === "signup" && k === "doctor";
    sub.textContent = mode === "signin" ? "" : k === "doctor"
      ? "Enter your licence number and where you work. An administrator verifies it before you can sign in."
      : "Check your eye photos and learn what the results mean.";
    submit.textContent = mode === "signin" ? "Sign in" : k === "doctor" ? "Create doctor account" : "Create account";
  }
  function setMode(m) {
    mode = m; err.textContent = "";
    signupOnly.classList.toggle("hidden", m === "signin");
    name.required = m === "signup";
    title.textContent = m === "signin" ? "Sign in" : "Create an account";
    sw.textContent = m === "signin" ? "Create an account" : "I already have an account";
    pw.autocomplete = m === "signin" ? "current-password" : "new-password";
    setKind(kind);
    if (m === "signin") sub.textContent = "Doctors and patients sign in here.";
  }
  function requestSent(msg) {
    card.replaceChildren(
      h("div", { class: "sent-mark", "aria-hidden": "true" }),
      h("h2", {}, "Request sent"),
      h("p", { class: "muted" }, msg),
      h("ol", { class: "steps" },
        h("li", {}, "The administrator checks your licence number with the issuing authority."),
        h("li", {}, "Once approved, sign in with the email and password you just chose."),
        h("li", {}, "If something does not match, the administrator will tell you why.")),
      h("button", { class: "btn", onclick: () => $app.replaceChildren(viewLogin()) }, "Back to sign in"));
  }
  function signedIn(j) {
    if (j.pending) { requestSent(j.message); return; }
    TOKEN = j.token; ME = j.user; store.set("eg_token", TOKEN); location.hash = "#/home";
  }
  // email one-time code: shown after sign-up, or when an unconfirmed account tries to sign in
  function verifyEmail(addr, message) {
    const code = h("input", { type: "text", inputmode: "text", autocomplete: "one-time-code", maxlength: 6, required: true,
      class: "otp-input", placeholder: "• • • • • •", "aria-label": "6-character code", spellcheck: "false" });
    const vErr = h("p", { class: "err", role: "alert" });
    const info = h("p", { class: "muted" }, message || `Enter the 6-character code sent to ${addr}.`);
    const go = h("button", { class: "btn", type: "submit" }, "Confirm email");
    let wait = 0, timer = null;
    const resend = h("button", { type: "button", class: "btn quiet", onclick: async () => {
      vErr.textContent = ""; resend.disabled = true;
      try { const j = await api("/api/auth/resend-code", { method: "POST", json: { email: addr } }); info.textContent = j.message; startWait(60); }
      catch (ex) { vErr.textContent = ex.message; const m = /(\d+) seconds/.exec(ex.message); startWait(m ? +m[1] : 0); }
    } }, "Send a new code");
    function startWait(s) {
      wait = s; clearInterval(timer);
      const tick = () => { resend.disabled = wait > 0; resend.textContent = wait > 0 ? `Send a new code (${wait}s)` : "Send a new code"; if (wait-- <= 0) clearInterval(timer); };
      tick(); timer = setInterval(tick, 1000);
    }
    const vForm = h("form", { onsubmit: async (e) => {
        e.preventDefault(); vErr.textContent = ""; go.disabled = true;
        try { const j = await api("/api/auth/verify-email", { method: "POST", json: { email: addr, code: code.value } }); clearInterval(timer); signedIn(j); }
        catch (ex) { vErr.textContent = ex.message; code.select(); } finally { go.disabled = false; }
      } }, h("label", { class: "field" }, "Verification code", code), vErr, go);
    card.replaceChildren(h("div", { class: "sent-mark", "aria-hidden": "true" }), h("h2", {}, "Check your email"), info, vForm,
      h("div", { class: "who-actions" }, resend,
        h("button", { type: "button", class: "btn quiet", onclick: () => { clearInterval(timer); $app.replaceChildren(viewLogin()); } }, "Back to sign in")),
      h("p", { class: "auth-foot" }, "The code expires after a few minutes. Check your spam folder if it does not arrive."));
    startWait(60); setTimeout(() => code.focus(), 50);
  }
  const form = h("form", { onsubmit: async (e) => {
      e.preventDefault(); err.textContent = ""; submit.disabled = true;
      try {
        if (mode === "signin") {
          signedIn(await api("/api/auth/login", { method: "POST", json: { email: email.value, password: pw.value } }));
        } else {
          const body = { name: name.value, email: email.value, password: pw.value, account_type: kind };
          if (kind === "doctor") Object.assign(body, { pmdc_number: pmdc.value, licence_authority: auth.value, institution: inst.value, specialty: spec.value });
          const j = await api("/api/auth/register", { method: "POST", json: body });
          if (j.verify) { verifyEmail(j.email, j.message); return; }
          signedIn(j);
        }
      } catch (ex) {
        if (ex.data && ex.data.code === "email_unverified") { verifyEmail(ex.data.email, ex.data.message); return; }
        err.textContent = ex.message;
      } finally { submit.disabled = false; }
    } },
    signupOnly, h("label", { class: "field" }, "Email", email),
    h("label", { class: "field" }, "Password", h("span", { class: "hint" }, "At least 8 characters, with a letter and a number"), pw),
    err, submit);
  card.append(h("div", {}, title, sub), form, sw,
    h("p", { class: "auth-foot" }, "Final-year research prototype. Not a medical device; results must be confirmed by an eye specialist."));
  setMode("signin");
  return h("div", { class: "auth" },
    h("section", { class: "auth-art" },
      h("div", { class: "brand" }, svg(I.logo), "EyeGuard"),
      retinaArt(),
      h("div", {}, h("h1", {}, "Early signs of eye disease, clearly explained."),
        h("p", {}, "Screen a retinal photo for diabetic retinopathy, glaucoma, macular degeneration and hypertensive retinopathy. Every result shows where to look and what it means, for doctors and patients, in English or Urdu."))),
    h("section", { class: "auth-form" }, card));
}

// ------------------------------------------------------------------ shared bits
function riskChip(risk) { return h("span", { class: "chip risk-" + (risk ? risk.level : "medium") }, risk ? risk.label : ""); }
function thumb(s) { return s.thumb ? h("img", { class: "thumb", src: "data:image/jpeg;base64," + s.thumb, alt: "" }) : h("span", { class: "thumb ph" }); }
function scanRow(s, showPatient = true) {
  const who = s.patient ? `${s.patient.name}, ${s.patient.code}` : (isClinician() && s.owner ? s.owner.name : null);
  return h("a", { class: "row-link", href: "#/scans/" + s.id }, thumb(s),
    h("div", {}, h("div", { class: "row-title" }, s.display_name.split(" — ")[0].split(" (")[0]),
      h("div", { class: "row-sub" }, [showPatient && who ? who + ", " : "", EYE[s.eye].toLowerCase(), ", ", fmtTime(s.created_at)].join(""))),
    h("div", { class: "row-end" }, riskChip(s.risk), isClinician() && s.label !== "normal" ? h("span", { class: "small muted" }, s.reviewed ? "Reviewed" : "Not reviewed") : null));
}
function emptyState(text, href, label) {
  return h("div", { class: "empty" }, h("p", {}, text), href ? h("a", { class: "btn", href }, label) : null);
}
function greeting() { const hr = new Date().getHours(); return hr < 12 ? "Good morning" : hr < 17 ? "Good afternoon" : "Good evening"; }

// ------------------------------------------------------------------ home / dashboard
async function viewHome(main) {
  const d = await api("/api/dashboard");
  const first = ME.name.replace(/^dr\.?\s+/i, "").split(" ")[0];   // "Dr. Sara Ahmed" -> "Sara"
  if (ME.role === "user") {
    main.replaceChildren(
      pageHead(`${greeting()}, ${first}`, "Check an eye photo or look back at earlier results.", h("a", { class: "btn", href: "#/new" }, "New scan")),
      h("section", { class: "panel" }, h("div", { class: "panel-head" }, h("h2", {}, "Recent results"), d.scans_total > 8 ? h("a", { href: "#/scans" }, "See all") : null),
        d.recent.length ? h("div", { class: "rows" }, d.recent.map(s => scanRow(s, false)))
                        : emptyState("You have no scans yet. Upload a fundus photo to get your first result.", "#/new", "New scan")),
      h("section", { class: "panel" }, h("h2", {}, "Look after your eyes"),
        h("p", { class: "muted" }, "Most eye diseases have no symptoms at first. Regular check-ups, and keeping blood sugar and blood pressure under control, protect your sight."),
        h("a", { href: "#/learn" }, "Read about the four diseases")));
    return;
  }
  const figs = [[d.patients_total, "patients"], [d.scans_week, "scans this week"], [d.scans_total, "scans in total"]];
  if (d.needs_review != null) figs.push([d.needs_review, "waiting for review", d.needs_review > 0]);
  if (ME.role === "admin" && d.users) figs.push([d.users.doctor || 0, "doctors"], [d.doctors_pending || 0, "doctors waiting for approval", d.doctors_pending > 0]);
  main.replaceChildren(
    pageHead(ME.role === "doctor" ? `${greeting()}, Dr ${first}` : "Overview", ME.role === "doctor" ? "Scans that need your review come first." : "Activity across all accounts.",
      ME.role === "doctor" ? h("a", { class: "btn", href: "#/new" }, "New scan") : h("a", { class: "btn", href: "#/users" }, "Manage users")),
    h("div", { class: "figures" }, figs.map(([n, l, alert]) => h("div", { class: "figure" + (alert ? " alert" : "") }, h("b", {}, n ?? 0), h("span", {}, l)))),
    h("div", { class: "grid-2" },
      h("section", { class: "panel" }, h("h2", {}, "Waiting for review"),
        h("p", { class: "small muted" }, "Results other than normal that no doctor has reviewed yet."),
        d.attention.length ? h("div", { class: "rows" }, d.attention.map(s => scanRow(s))) : emptyState("Nothing is waiting for review.")),
      h("section", { class: "panel" }, h("div", { class: "panel-head" }, h("h2", {}, "Recent scans"), h("a", { href: "#/scans" }, "See all")),
        d.recent.length ? h("div", { class: "rows" }, d.recent.map(s => scanRow(s)))
                        : emptyState("No scans yet. Add a patient, then upload their fundus photo.", "#/patients", "Go to patients"))));
}

async function viewScans(main) {
  let label = "";
  const list = h("div", { class: "rows" });
  const filter = h("select", { "aria-label": "Filter by result", onchange: () => { label = filter.value; load(); } },
    h("option", { value: "" }, "All results"), Object.entries(NAMES).map(([k, v]) => h("option", { value: k }, v)));
  async function load() {
    const rows = await api("/api/scans?limit=200" + (label ? "&label=" + label : ""));
    list.replaceChildren(...(rows.length ? rows.map(s => scanRow(s)) : [emptyState(label ? "No scans with this result." : "No scans yet.", label ? null : "#/new", "New scan")]));
  }
  main.replaceChildren(pageHead(ME.role === "user" ? "My scans" : "Scans", null, filter, ME.role !== "admin" ? h("a", { class: "btn", href: "#/new" }, "New scan") : null),
    h("section", { class: "panel" }, list));
  await load();
}

// ------------------------------------------------------------------ patients
function patientDialog(p, onSaved) {
  const f = (name, el) => { el.name = name; return el; };
  const v = p || {};
  const name = f("name", h("input", { type: "text", required: true, value: v.name || "" }));
  const mrn = f("mrn", h("input", { type: "text", value: v.mrn || "" }));
  const age = f("age", h("input", { type: "number", min: 0, max: 120, value: v.age ?? "" }));
  const sex = f("sex", h("select", {}, h("option", { value: "" }, "Not recorded"), ["female", "male", "other"].map(s => h("option", { value: s, selected: v.sex === s }, s[0].toUpperCase() + s.slice(1)))));
  const dia = h("input", { type: "checkbox", checked: !!v.diabetes });
  const hyp = h("input", { type: "checkbox", checked: !!v.hypertension });
  const notes = h("textarea", {}, v.notes || "");
  const err = h("p", { class: "err" });
  const dlg = h("dialog", { "aria-label": p ? "Edit patient" : "Add patient" });
  const save = h("button", { class: "btn", type: "submit" }, p ? "Save changes" : "Add patient");
  dlg.append(h("form", { onsubmit: async (e) => {
      e.preventDefault(); err.textContent = ""; save.disabled = true;
      const body = { name: name.value.trim(), mrn: mrn.value.trim() || null, age: age.value === "" ? null : +age.value,
                     sex: sex.value || null, diabetes: dia.checked, hypertension: hyp.checked, notes: notes.value.trim() || null };
      try {
        const r = await api(p ? `/api/patients/${p.id}` : "/api/patients", { method: p ? "PATCH" : "POST", json: body });
        dlg.close(); dlg.remove(); toast(p ? "Patient updated" : "Patient added"); onSaved(r);
      } catch (ex) { err.textContent = ex.message; } finally { save.disabled = false; }
    } },
    h("h2", {}, p ? "Edit patient" : "Add patient"),
    h("label", { class: "field" }, "Full name", name),
    h("div", { class: "form-grid" },
      h("label", { class: "field" }, "Hospital record number", h("span", { class: "hint" }, "Optional"), mrn),
      h("div", { class: "form-grid" }, h("label", { class: "field" }, "Age", age), h("label", { class: "field" }, "Sex", sex))),
    h("div", { style: "display:flex;gap:22px;flex-wrap:wrap" }, h("label", { class: "check" }, dia, "Has diabetes"), h("label", { class: "check" }, hyp, "Has high blood pressure")),
    h("label", { class: "field" }, "Notes", notes), err,
    h("div", { class: "actions" }, h("button", { class: "btn quiet", type: "button", onclick: () => { dlg.close(); dlg.remove(); } }, "Cancel"), save)));
  document.body.append(dlg); dlg.showModal(); name.focus();
}
const historyChips = (p) => [p.diabetes ? h("span", { class: "chip" }, "Diabetes") : null, p.hypertension ? h("span", { class: "chip" }, "High BP") : null];

async function viewPatients(main) {
  const q = h("input", { type: "search", placeholder: "Search by name, EyeGuard ID or record number", "aria-label": "Search patients" });
  const body = h("tbody");
  const table = h("div", { class: "table-wrap" }, h("table", { class: "data" },
    h("thead", {}, h("tr", {}, ["Patient", "Age, sex", "History", "Scans", "Latest result"].map(t => h("th", {}, t)))), body));
  const holder = h("div");
  async function load() {
    const rows = await api("/api/patients?q=" + encodeURIComponent(q.value));
    if (!rows.length) { holder.replaceChildren(emptyState(q.value ? "No patients match this search." : "No patients yet. Add your first patient to start screening.")); return; }
    body.replaceChildren(...rows.map(p => h("tr", { class: "click", tabindex: 0, onclick: () => location.hash = "#/patients/" + p.id,
        onkeydown: (e) => { if (e.key === "Enter") location.hash = "#/patients/" + p.id; } },
      h("td", {}, h("b", {}, p.name), h("div", { class: "small muted" }, p.code + (p.mrn ? `, record ${p.mrn}` : ""))),
      h("td", {}, [p.age ?? "", p.sex || ""].filter(Boolean).join(", ") || h("span", { class: "muted" }, "Not recorded")),
      h("td", {}, historyChips(p)),
      h("td", {}, p.scan_count),
      h("td", {}, p.last_scan ? h("span", {}, riskChip(p.last_scan.risk), " ", h("span", { class: "small muted" }, fmtDate(p.last_scan.created_at))) : h("span", { class: "muted small" }, "No scans")))));
    holder.replaceChildren(table);
  }
  let t; q.addEventListener("input", () => { clearTimeout(t); t = setTimeout(load, 250); });
  main.replaceChildren(pageHead("Patients", null, h("button", { class: "btn", onclick: () => patientDialog(null, p => location.hash = "#/patients/" + p.id) }, "Add patient")),
    h("section", { class: "panel" }, h("div", { style: "margin-bottom:12px" }, q), holder));
  await load();
}

async function viewPatient(main, id) {
  const p = await api("/api/patients/" + id);
  const del = async () => {
    if (!confirm(`Delete ${p.name} and all ${p.scans.length} scans? This cannot be undone.`)) return;
    await api("/api/patients/" + id, { method: "DELETE" }); toast("Patient deleted"); location.hash = "#/patients";
  };
  main.replaceChildren(
    pageHead(p.name, [p.code, p.mrn ? "record " + p.mrn : null, p.age != null ? p.age + " years" : null, p.sex].filter(Boolean).join(", "),
      h("button", { class: "btn quiet", onclick: () => patientDialog(p, () => render()) }, "Edit"),
      h("a", { class: "btn", href: "#/new?patient=" + p.id }, "New scan")),
    h("div", { class: "grid-2" },
      h("section", { class: "panel" }, h("div", { class: "panel-head" }, h("h2", {}, "Scan history")),
        p.scans.length ? h("div", { class: "rows" }, p.scans.map(s => scanRow(s, false))) : emptyState("No scans for this patient yet.", "#/new?patient=" + p.id, "New scan")),
      h("section", { class: "panel" }, h("h2", {}, "Medical history"),
        h("div", { class: "chips", style: "margin:10px 0" }, historyChips(p).filter(Boolean).length ? historyChips(p) : h("span", { class: "muted" }, "No diabetes or high blood pressure recorded")),
        h("h3", { style: "margin-top:14px" }, "Notes"), h("p", { class: p.notes ? "" : "muted", style: "white-space:pre-wrap" }, p.notes || "No notes."),
        h("div", { class: "actions", style: "justify-content:flex-start;margin-top:18px" }, h("button", { class: "btn danger small", onclick: del }, "Delete patient")))));
}

// ------------------------------------------------------------------ new scan
async function viewNewScan(main, presetPatient) {
  let file = null, eye = "unknown";
  const input = h("input", { type: "file", accept: "image/*", class: "sr", "aria-label": "Choose a fundus photo" });
  const prompt = h("div", {}, h("p", { style: "font-weight:700;margin:0" }, "Drop a fundus photo here"), h("p", { class: "small muted" }, "or click to choose a JPEG or PNG"));
  const drop = h("div", { class: "drop", tabindex: 0, role: "button", "aria-label": "Choose a fundus photo",
    onclick: () => input.click(), onkeydown: (e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); input.click(); } } }, prompt);
  const err = h("p", { class: "err", role: "alert" });
  const go = h("button", { class: "btn", disabled: true }, "Analyse photo");
  function pick(f) {
    if (!f) return; file = f; err.textContent = "";
    drop.replaceChildren(h("img", { src: URL.createObjectURL(f), alt: "Selected photo" }));
    go.disabled = false;
  }
  input.onchange = () => pick(input.files[0]);
  ["dragenter", "dragover"].forEach(t => drop.addEventListener(t, e => { e.preventDefault(); drop.classList.add("over"); }));
  ["dragleave", "drop"].forEach(t => drop.addEventListener(t, e => { e.preventDefault(); drop.classList.remove("over"); }));
  drop.addEventListener("drop", e => pick(e.dataTransfer.files[0]));

  const eyeSeg = h("div", { class: "seg", role: "group", "aria-label": "Which eye" },
    [["left", "Left eye"], ["right", "Right eye"], ["unknown", "Not sure"]].map(([v, l]) =>
      h("button", { type: "button", "aria-pressed": String(v === eye), onclick: (e) => { eye = v; [...eyeSeg.children].forEach(b => b.setAttribute("aria-pressed", String(b === e.currentTarget))); } }, l)));
  let patientSel = null;
  if (ME.role !== "user") {
    const pts = await api("/api/patients");
    patientSel = h("select", {}, h("option", { value: "" }, "No patient (quick check)"),
      pts.map(p => h("option", { value: p.id, selected: String(p.id) === presetPatient }, `${p.name} (${p.code})`)));
  }
  go.onclick = async () => {
    if (!file) return;
    go.disabled = true; go.textContent = "Analysing…"; err.textContent = "";
    drop.append(h("div", { class: "scanning", "aria-hidden": "true" }));
    const fd = new FormData(); fd.append("file", file); fd.append("eye", eye);
    if (patientSel && patientSel.value) fd.append("patient_id", patientSel.value);
    try { const s = await api("/api/scans", { method: "POST", form: fd }); location.hash = "#/scans/" + s.id; }
    catch (ex) { if (ex.status !== 401) { err.textContent = ex.message; drop.querySelector(".scanning")?.remove(); go.disabled = false; go.textContent = "Analyse photo"; } }
  };
  main.replaceChildren(
    pageHead("New scan", ME.role === "user" ? "Use a colour photo of the back of the eye (fundus photo), taken by an eye clinic or retinal camera."
                                             : "Analysis runs on this computer and usually takes 5 to 15 seconds."),
    h("section", { class: "panel" }, h("div", { class: "newscan" }, h("div", {}, drop, input),
      h("div", { class: "opts" },
        patientSel ? h("label", { class: "field" }, "Patient", patientSel) : null,
        h("div", { class: "field" }, h("span", { style: "font-weight:700;font-size:14px" }, "Which eye is this?"), eyeSeg),
        h("p", { class: "small muted" }, "The photo should show the whole round retina, in focus and evenly lit. Phone photos of a screen or of the outside of the eye will not work."),
        err, h("div", {}, go)))));
}

// ------------------------------------------------------------------ scan result
async function viewScan(main, id) {
  const s = await api("/api/scans/" + id);
  const r = s.result || {};
  const clin = isClinician();
  let audience = clin ? "doctor" : "patient";
  let lang = ME.language === "ur" && !clin ? "ur" : "en";

  // viewer
  const cam = h("img", { class: "cam", src: "data:image/png;base64," + (s.images.gradcam || s.images.preprocessed), alt: "Heatmap of the areas that influenced the result" });
  const slider = h("input", { type: "range", min: 0, max: 100, value: 70, "aria-label": "Heatmap strength",
    oninput: () => { cam.style.opacity = slider.value / 100; sliderVal.textContent = slider.value + "%"; } });
  const sliderVal = h("span", {}, "70%"); cam.style.opacity = .7;
  const ticks = Array.from({ length: 72 }, (_, i) => { const a = i * 5 * Math.PI / 180, r1 = 49.2, r2 = i % 6 ? 47.6 : 46.2;
    return `<line x1="${50 + r1 * Math.cos(a)}" y1="${50 + r1 * Math.sin(a)}" x2="${50 + r2 * Math.cos(a)}" y2="${50 + r2 * Math.sin(a)}"/>`; }).join("");
  const viewer = h("section", { class: "viewer", "aria-label": "Fundus photo and heatmap" },
    h("div", { class: "lens" },
      svg(`<svg class="ring" viewBox="0 0 100 100"><g stroke="#8fa6bc" stroke-opacity=".55" stroke-width=".35">${ticks}</g></svg>`),
      h("div", { class: "aperture" }, h("img", { src: "data:image/png;base64," + s.images.preprocessed, alt: "Fundus photo as analysed" }), cam)),
    h("div", { class: "viewer-controls" }, h("label", {}, h("span", {}, "Heatmap strength"), sliderVal), slider),
    h("div", { class: "viewer-legend" }, h("span", {}, "Less attention"), h("span", { class: "grad" }), h("span", {}, "More attention")),
    h("p", { class: "small", style: "color:var(--on-navy-muted);margin:0;text-align:center;max-width:44ch" },
      "Circles mark the optic disc and the macula. Warm colours show the areas that influenced the result most; they are not a map of damage."));

  // verdict
  const probs = Object.entries(r.probabilities || {}).sort((a, b) => b[1] - a[1]);
  const bars = h("div", { class: "bars" }, probs.map(([k, v]) => {
    const fill = h("div", { class: "fill" });
    requestAnimationFrame(() => requestAnimationFrame(() => fill.style.width = (v * 100) + "%"));
    return h("div", { class: "bar" + (k === r.top_class ? " top" : "") }, h("span", {}, NAMES[k] || k), h("span", { class: "v" }, pct(v)), h("div", { class: "track" }, fill));
  }));
  const who = s.patient ? h("a", { href: "#/patients/" + s.patient.id }, `${s.patient.name}, ${s.patient.code}`) : null;
  const verdict = h("section", { class: "panel verdict" },
    h("div", { class: "meta" }, riskChip(s.risk), h("span", {}, EYE[s.eye]), h("span", {}, fmtTime(s.created_at)), who),
    h("div", { class: "name" }, r.uncertain ? "Uncertain result" : (NAMES[r.top_class] || r.display_name)),
    h("p", { class: "muted", style: "margin:0" }, r.uncertain
      ? ((r.warnings || []).some(w => w.startsWith("Monte Carlo")) ? `Closest match ${NAMES[r.top_class]} at ${pct(r.confidence)}, but the repeated passes disagreed too much to give an answer.`
        : `Closest match ${NAMES[r.top_class]} at ${pct(r.confidence)}, below the 60% confidence needed for an answer.`)
      : `Confidence ${pct(r.confidence)}. ${s.risk.advice}`),
    r.uncertain ? h("div", { class: "notice mid" }, "The result is not certain enough to rely on. This photo should be reviewed by an eye specialist.") : null,
    r.mc_dropout ? h("p", { class: "small muted mc-line", style: "margin:0" },
      `Consistency check (Monte Carlo Dropout): ${pct(r.mc_dropout.top_agreement, 0)} of ${r.mc_dropout.samples} repeated passes gave ${NAMES[r.mc_dropout.top_class] || r.mc_dropout.top_class}` +
      (ME.role === "user" ? "." : `; model uncertainty (mutual information) ${Number(r.mc_dropout.mutual_information).toFixed(3)}.`)) : null,
    (r.warnings || []).map(w => h("div", { class: "notice mid" }, w)),
    h("h3", { style: "margin-top:6px" }, "Scores for each condition"), bars,
    h("div", { class: "actions", style: "justify-content:flex-start;margin-top:6px" },
      h("button", { class: "btn quiet small", onclick: () => downloadReport(s.id, audience) }, "Download PDF report"),
      (ME.role === "admin" || s.owner.id === ME.id) ? h("button", { class: "btn danger small", onclick: async () => {
        if (!confirm("Delete this scan and its chat? This cannot be undone.")) return;
        await api("/api/scans/" + s.id, { method: "DELETE" }); toast("Scan deleted"); history.back(); } }, "Delete scan") : null));

  // explanation + chat
  const expl = h("div", { class: "expl" });
  const audSeg = clin ? h("div", { class: "seg", role: "group", "aria-label": "Explanation for" },
    [["doctor", "For doctors"], ["patient", "For patients"]].map(([v, l]) => h("button", { type: "button", "aria-pressed": String(v === audience),
      onclick: (e) => { audience = v; [...audSeg.children].forEach(b => b.setAttribute("aria-pressed", String(b === e.currentTarget))); langSel.disabled = v === "doctor"; if (v === "doctor") lang = "en", langSel.value = "en"; refresh(); } }, l))) : null;
  const langSel = h("select", { "aria-label": "Language", disabled: audience === "doctor",
    onchange: () => { lang = langSel.value; refresh(); } }, h("option", { value: "en", selected: lang === "en" }, "English"), h("option", { value: "ur", selected: lang === "ur" }, "اردو"));
  const chat = chatPanel(s.id, () => ({ audience, lang }));
  async function refresh() {
    expl.classList.toggle("ur", lang === "ur"); expl.dir = lang === "ur" ? "rtl" : "ltr";
    const j = await api(`/api/scans/${s.id}/explain?audience=${audience}&language=${lang}`);
    expl.replaceChildren(...j.sections.flatMap(sec => [h("h3", {}, sec.title),
      sec.items ? h("ul", {}, sec.items.map(i => h("li", {}, i))) : h("p", {}, sec.text)]), h("p", { class: "disc" }, j.disclaimer));
    chat.reload();
    api(`/api/scans/${s.id}/prepare`, { method: "POST", json: { audience, language: lang } }).catch(() => {});
  }
  const notes = clin ? notesPanel(s) : null;
  main.replaceChildren(
    h("div", { class: "page-head", style: "margin-bottom:16px" }, h("div", {}, h("a", { href: s.patient ? "#/patients/" + s.patient.id : "#/scans", class: "small" }, s.patient ? "Back to patient" : "Back to scans"))),
    h("div", { class: "scan-top" }, viewer, verdict),
    h("div", { class: "scan-bottom" },
      h("div", {}, h("section", { class: "panel" }, h("div", { class: "panel-head" }, h("h2", {}, "What this result means"), h("div", { class: "actions" }, audSeg, langSel)), expl), notes),
      chat.el));
  await refresh();
}

async function downloadReport(id, audience) {
  try {
    const r = await api(`/api/scans/${id}/report.pdf?audience=${audience}`, { raw: true });
    const url = URL.createObjectURL(await r.blob());
    const a = h("a", { href: url, download: `eyeguard-report-${id}.pdf` }); document.body.append(a); a.click(); a.remove();
    setTimeout(() => URL.revokeObjectURL(url), 4000);
  } catch (e) { toast(e.message); }
}

function notesPanel(s) {
  const ta = h("textarea", { "aria-label": "Doctor's notes", placeholder: "Clinical findings, decisions, follow-up" }, s.doctor_notes || "");
  const rev = h("input", { type: "checkbox", checked: s.reviewed });
  const save = h("button", { class: "btn small", onclick: async () => {
    save.disabled = true;
    try { await api("/api/scans/" + s.id, { method: "PATCH", json: { doctor_notes: ta.value, reviewed: rev.checked } }); toast("Notes saved"); }
    catch (e) { toast(e.message); } finally { save.disabled = false; } } }, "Save notes");
  return h("section", { class: "panel notes" }, h("h2", {}, "Doctor's notes"),
    h("p", { class: "small muted" }, "Saved with the scan and printed on the PDF report."), ta,
    h("div", { class: "actions", style: "justify-content:space-between;margin-top:12px" }, h("label", { class: "check" }, rev, "Mark as reviewed"), save));
}

const CHIPS = {
  doctor: { en: ["Clinical summary", "Differential diagnosis", "Recommended work-up", "Management options", "How reliable is this result?"] },
  patient: { en: ["Explain my result", "What are the symptoms?", "How can I prevent it?", "What should I do next?"],
             ur: ["میرا نتیجہ سمجھائیں", "اس کی علامات کیا ہیں؟", "اس سے بچاؤ کیسے کریں؟", "اب مجھے کیا کرنا چاہیے؟"] },
};
function chatPanel(scanId, ctx) {
  const log = h("div", { class: "log", "aria-live": "polite" });
  const chips = h("div", { class: "chips" });
  const input = h("input", { type: "text", maxlength: 1000, "aria-label": "Your question" });
  const send = h("button", { class: "btn", type: "submit" }, "Send");
  const title = h("h2", {});
  const sub = h("p", { class: "small muted", style: "margin:0" });
  let busy = false;
  const srcLine = () => "";
  function bubble(text, who, meta) {
    const { lang } = ctx();
    const b = h("div", { class: "msg " + who + (lang === "ur" ? " ur" : "") + (meta && meta.safety ? " alert" : ""), dir: lang === "ur" ? "rtl" : "ltr" }, h("div", {}, text));
    if (meta && srcLine(meta)) b.append(h("div", { class: "src" }, srcLine(meta)));
    log.append(b); log.scrollTop = 1e9; return b;
  }
  async function ask(q) {
    q = (q || "").trim(); if (!q || busy) return;
    busy = true; send.disabled = true; chips.querySelectorAll("button").forEach(b => b.disabled = true);
    const { audience, lang } = ctx();
    bubble(q, "user");
    const b = bubble("…", "bot"), txt = b.firstChild; let got = "";
    const t0 = Date.now(), tick = setInterval(() => { if (!got) txt.textContent = `Thinking ${Math.round((Date.now() - t0) / 1000)}s`; }, 1000);
    try {
      const r = await api(`/api/scans/${scanId}/chat/stream`, { method: "POST", json: { audience, language: lang, message: q }, raw: true });
      const reader = r.body.getReader(), dec = new TextDecoder(); let buf = "";
      for (;;) {
        const { value, done } = await reader.read(); if (done) break;
        buf += dec.decode(value, { stream: true });
        let i; while ((i = buf.indexOf("\n")) >= 0) {
          const line = buf.slice(0, i); buf = buf.slice(i + 1); if (!line.trim()) continue;
          const ev = JSON.parse(line);
          if (ev.type === "delta") { got += ev.text; txt.textContent = got; log.scrollTop = 1e9; }
          else if (ev.type === "done") { txt.textContent = ev.reply; if (ev.safety) b.classList.add("alert"); const sl = srcLine(ev); if (sl) b.append(h("div", { class: "src" }, sl)); }
          else if (ev.type === "error") throw new Error(ev.detail);
        }
      }
    } catch (e) {
      // Some tunnels and proxies hold streamed replies back; ask once more without streaming.
      if (got || (e instanceof ApiError && e.status < 500)) txt.textContent = "The assistant could not answer: " + e.message;
      else {
        try {
          const ev = await api(`/api/scans/${scanId}/chat`, { method: "POST", json: { audience, language: lang, message: q } });
          txt.textContent = ev.reply; if (ev.safety) b.classList.add("alert");
        } catch (e2) { txt.textContent = "The assistant could not answer: " + e2.message; }
      }
    }
    clearInterval(tick); busy = false; send.disabled = false; chips.querySelectorAll("button").forEach(x => x.disabled = false); log.scrollTop = 1e9;
  }
  async function reload() {
    const { audience, lang } = ctx();
    title.textContent = audience === "doctor" ? "Clinical assistant" : (lang === "ur" ? "سوال پوچھیں" : "Ask about this result");
    sub.textContent = audience === "doctor" ? "Answers use this result and a curated clinical reference." : (lang === "ur" ? "یہ اسسٹنٹ نتیجہ سمجھاتا ہے، تشخیص یا دوا تجویز نہیں کرتا۔" : "The assistant explains this result. It does not diagnose or prescribe.");
    title.className = lang === "ur" && audience === "patient" ? "ur" : ""; sub.className = "small muted" + (lang === "ur" && audience === "patient" ? " ur" : "");
    input.placeholder = lang === "ur" ? "اپنا سوال لکھیں" : "Type a question"; input.dir = lang === "ur" ? "rtl" : "ltr";
    chips.replaceChildren(...(CHIPS[audience][lang] || CHIPS[audience].en).map(t => h("button", { type: "button", class: "qchip" + (lang === "ur" ? " ur" : ""), onclick: () => ask(t) }, t)));
    log.replaceChildren();
    const hist = await api(`/api/scans/${scanId}/chat?audience=${audience}&language=${lang}`);
    hist.forEach(m => bubble(m.content, m.role === "user" ? "user" : "bot", m));
  }
  const el = h("section", { class: "panel chat" }, h("div", {}, title, sub), chips, log,
    h("form", { class: "composer", onsubmit: (e) => { e.preventDefault(); const q = input.value; input.value = ""; ask(q); } }, input, send));
  return { el, reload };
}

// ------------------------------------------------------------------ learn
async function viewLearn(main) {
  let lang = ME.language || "en";
  const list = h("div", { class: "learn" });
  const seg = h("div", { class: "seg", role: "group", "aria-label": "Language" }, [["en", "English"], ["ur", "اردو"]].map(([v, l]) =>
    h("button", { type: "button", "aria-pressed": String(v === lang), onclick: (e) => { lang = v; [...seg.children].forEach(b => b.setAttribute("aria-pressed", String(b === e.currentTarget))); load(); } }, l)));
  async function load() {
    const items = await api("/api/knowledge?lang=" + lang);
    const L = lang === "ur" ? { s: "عام علامات", p: "بچاؤ کے طریقے", n: "کب ڈاکٹر کو دکھائیں" } : { s: "Common symptoms", p: "Prevention", n: "When to see a doctor" };
    list.dir = lang === "ur" ? "rtl" : "ltr"; list.classList.toggle("ur", lang === "ur");
    list.replaceChildren(...items.map(k => h("article", { class: "panel" },
      h("div", {}, h("h2", { class: lang === "ur" ? "ur" : "" }, k.name)),
      h("div", {}, h("p", {}, k.what), h("div", { class: "cols" },
        h("div", {}, h("h3", { class: lang === "ur" ? "ur" : "" }, L.s), h("ul", {}, k.symptoms.map(x => h("li", {}, x)))),
        h("div", {}, h("h3", { class: lang === "ur" ? "ur" : "" }, L.p), h("ul", {}, k.prevention.map(x => h("li", {}, x))))),
        h("h3", { style: "margin-top:12px", class: lang === "ur" ? "ur" : "" }, L.n), h("p", {}, k.next)))));
  }
  main.replaceChildren(pageHead(ME.role === "doctor" ? "Disease guide" : "Eye health", "What each condition is, how it shows, and how to protect your sight.", seg), list);
  await load();
}

// ------------------------------------------------------------------ admin
const STATUS = { approved: ["Active", "risk-low"], pending: ["Waiting for approval", "risk-medium"], rejected: ["Not approved", "risk-high"] };
function reviewDialog(u, onDone) {
  const note = h("textarea", { placeholder: "For example: PMDC number does not match this name" });
  const err = h("p", { class: "err" }), dlg = h("dialog", { "aria-label": "Reject doctor" });
  dlg.append(h("form", { onsubmit: async (e) => { e.preventDefault(); err.textContent = "";
      try { await api(`/api/admin/users/${u.id}/reject`, { method: "POST", json: { note: note.value } }); dlg.close(); dlg.remove(); toast("Request rejected"); onDone(); }
      catch (ex) { err.textContent = ex.message; } } },
    h("h2", {}, `Reject ${u.name}?`),
    h("p", { class: "muted" }, "They will see this reason when they try to sign in."),
    h("label", { class: "field" }, "Reason", h("span", { class: "hint" }, "Optional"), note), err,
    h("div", { class: "actions" }, h("button", { class: "btn quiet", type: "button", onclick: () => { dlg.close(); dlg.remove(); } }, "Cancel"),
      h("button", { class: "btn danger" }, "Reject request"))));
  document.body.append(dlg); dlg.showModal(); note.focus();
}
async function viewUsers(main) {
  const pendingBox = h("div");
  const body = h("tbody");
  async function load() {
    const users = await api("/api/admin/users");
    const pending = users.filter(u => u.status === "pending");
    pendingBox.replaceChildren(pending.length ? h("section", { class: "panel pending" },
      h("div", { class: "panel-head" }, h("div", {}, h("h2", {}, `Doctors waiting for approval (${pending.length})`),
        h("p", { class: "small muted", style: "margin:4px 0 0" }, "Look up each licence with its issuing authority (PMDC for Pakistan) and check that the name matches before approving.")),
        h("a", { class: "btn quiet small", href: "https://pmdc.pk/", target: "_blank", rel: "noopener" }, "Open PMDC website")),
      h("div", { class: "rows" }, pending.map(u => h("div", { class: "review-row" },
        h("div", {}, h("div", { class: "row-title" }, u.name), h("div", { class: "row-sub" }, u.email)),
        h("div", {}, h("div", { class: "pmdc" }, u.pmdc_number), h("div", { class: "row-sub" }, u.licence_authority || "Licence number")),
        h("div", {}, h("div", {}, u.institution || "—"), h("div", { class: "row-sub" }, [u.specialty, "requested " + fmtDate(u.created_at)].filter(Boolean).join(", "))),
        h("div", { class: "actions" },
          h("button", { class: "btn quiet small", onclick: () => reviewDialog(u, load) }, "Reject"),
          h("button", { class: "btn small", onclick: async () => {
            await api(`/api/admin/users/${u.id}/approve`, { method: "POST", json: {} }); toast(`${u.name} can now sign in`); load(); } }, "Approve")))))) : null);
    body.replaceChildren(...users.filter(u => u.status !== "pending").map(u => {
      const [label, cls] = !u.active ? ["Deactivated", ""] : STATUS[u.status] || STATUS.approved;
      return h("tr", {},
        h("td", {}, h("b", {}, u.name), h("div", { class: "small muted" }, u.email)),
        h("td", {}, { admin: "Administrator", doctor: "Doctor", user: "Patient" }[u.role],
          u.role === "doctor" && (u.pmdc_number || u.institution) ? h("div", { class: "small muted" }, [u.pmdc_number && (u.licence_authority || "Licence") + " " + u.pmdc_number, u.institution].filter(Boolean).join(", ")) : null),
        h("td", {}, u.role === "doctor" ? `${u.patients} patients, ${u.scans} scans` : `${u.scans} scans`),
        h("td", {}, u.last_login ? fmtDate(u.last_login) : h("span", { class: "muted" }, "Never")),
        h("td", {}, h("span", { class: "chip " + cls, title: u.review_note || "" }, label)),
        h("td", {}, u.id === ME.id ? null : u.status === "rejected"
          ? h("button", { class: "btn quiet small", onclick: async () => { await api(`/api/admin/users/${u.id}/approve`, { method: "POST", json: {} }); toast("Account approved"); load(); } }, "Approve")
          : h("button", { class: "btn quiet small", onclick: async () => {
              await api("/api/admin/users/" + u.id, { method: "PATCH", json: { active: !u.active } }); toast(u.active ? "Account deactivated" : "Account activated"); load(); } }, u.active ? "Deactivate" : "Activate")));
    }));
  }
  function addDialog() {
    const name = h("input", { type: "text", required: true }), email = h("input", { type: "email", required: true });
    const pw = h("input", { type: "text", required: true, minlength: 8, value: "Eye" + Math.random().toString(36).slice(2, 8) + "7" });
    const role = h("select", {}, h("option", { value: "doctor" }, "Doctor"), h("option", { value: "admin" }, "Administrator"));
    const pmdc = h("input", { type: "text", placeholder: "e.g. 12345-P" }), inst = h("input", { type: "text" });
    const err = h("p", { class: "err" }), dlg = h("dialog", { "aria-label": "Add account" });
    dlg.append(h("form", { onsubmit: async (e) => { e.preventDefault(); err.textContent = "";
        try { await api("/api/admin/users", { method: "POST", json: { name: name.value, email: email.value, password: pw.value, role: role.value,
                pmdc_number: pmdc.value || null, institution: inst.value || null } });
              dlg.close(); dlg.remove(); toast("Account created. Share the password with them."); load(); } catch (ex) { err.textContent = ex.message; } } },
      h("h2", {}, "Add an account"), h("p", { class: "muted", style: "margin-top:-6px" }, "Accounts you add here are active straight away."),
      h("label", { class: "field" }, "Full name", name), h("label", { class: "field" }, "Email", email),
      h("div", { class: "form-grid" }, h("label", { class: "field" }, "PMDC number", h("span", { class: "hint" }, "Doctors only"), pmdc), h("label", { class: "field" }, "Hospital or clinic", h("span", { class: "hint" }, "Doctors only"), inst)),
      h("div", { class: "form-grid" }, h("label", { class: "field" }, "First password", h("span", { class: "hint" }, "They can change it on their Account page"), pw), h("label", { class: "field" }, "Role", role)),
      err, h("div", { class: "actions" }, h("button", { class: "btn quiet", type: "button", onclick: () => { dlg.close(); dlg.remove(); } }, "Cancel"), h("button", { class: "btn" }, "Create account"))));
    document.body.append(dlg); dlg.showModal(); name.focus();
  }
  main.replaceChildren(pageHead("Users", "Everyone who has signed up. You can deactivate an account at any time.",
      h("button", { class: "btn quiet", onclick: addDialog }, "Add an account")),
    pendingBox,
    h("section", { class: "panel" }, h("h2", { style: "margin-bottom:10px" }, "All accounts"), h("div", { class: "table-wrap" }, h("table", { class: "data" },
      h("thead", {}, h("tr", {}, ["Name", "Role", "Activity", "Last sign-in", "Status", ""].map(t => h("th", {}, t)))), body))));
  await load();
}

async function viewSettings(main) {
  const st = await api("/api/llm/status"); const c = st.config;
  const prov = h("div", { class: "seg", role: "group", "aria-label": "Language model" });
  let provider = c.provider;
  [["ollama", "Local (Ollama)"], ["api", "Online API"], ["rules", "Prepared answers only"]].forEach(([v, l]) => prov.append(
    h("button", { type: "button", "aria-pressed": String(v === provider), onclick: (e) => { provider = v; [...prov.children].forEach(b => b.setAttribute("aria-pressed", String(b === e.currentTarget))); } }, l)));
  const om = h("input", { type: "text", value: c.ollama_model }), ou = h("input", { type: "text", value: c.ollama_url });
  const ab = h("input", { type: "text", value: c.api_base }), am = h("input", { type: "text", value: c.api_model });
  const ak = h("input", { type: "password", placeholder: c.api_key ? "A key is saved. Type a new one to replace it." : "Paste your API key", autocomplete: "off" });
  const fb = h("input", { type: "checkbox", checked: c.fallback });
  const err = h("p", { class: "err" });
  const statusLine = (s) => [s.ollama.reachable ? (s.ollama.model_installed ? `Ollama is running and ${s.config.ollama_model} is installed.` : `Ollama is running, but ${s.config.ollama_model} is not downloaded.`) : "Ollama is not running on this computer.",
    s.api.configured ? "An online API key is saved." : "No online API key is saved.", `Urdu chat uses ${s.urdu_chat === "api" ? "the online API" : "prepared Urdu answers"}.`].join(" ");
  const stat = h("p", { class: "muted" }, statusLine(st));
  const save = h("button", { class: "btn" }, "Save settings");
  main.replaceChildren(pageHead("AI assistant", "Choose which language model writes the chat answers. Explanations and safety checks work with every option."),
    h("section", { class: "panel" }, h("form", { style: "display:grid;gap:18px", onsubmit: async (e) => {
        e.preventDefault(); err.textContent = ""; save.disabled = true;
        const body = { provider, ollama_model: om.value.trim(), ollama_url: ou.value.trim(), api_base: ab.value.trim(), api_model: am.value.trim(), fallback: fb.checked };
        if (ak.value.trim()) body.api_key = ak.value.trim();
        try { await api("/api/llm/config", { method: "POST", json: body }); ak.value = ""; stat.textContent = statusLine(await api("/api/llm/status")); toast("Settings saved"); }
        catch (ex) { err.textContent = ex.message; } finally { save.disabled = false; } } },
      h("div", { class: "field" }, h("span", { style: "font-weight:700;font-size:14px" }, "Answers written by"), prov), stat,
      h("h2", {}, "Local model"), h("div", { class: "form-grid" }, h("label", { class: "field" }, "Ollama model", om), h("label", { class: "field" }, "Ollama address", ou)),
      h("h2", {}, "Online API"), h("p", { class: "small muted", style: "margin-top:-10px" }, "Any OpenAI-compatible service, for example Groq or Google Gemini."),
      h("div", { class: "form-grid" }, h("label", { class: "field" }, "API address", ab), h("label", { class: "field" }, "Model name", am)),
      h("label", { class: "field" }, "API key", ak),
      h("label", { class: "check" }, fb, "If the chosen option fails, try the other one before using prepared answers"),
      err, h("div", {}, save))));
}

// ------------------------------------------------------------------ account
async function viewAccount(main) {
  const name = h("input", { type: "text", value: ME.name, required: true });
  const lang = h("select", {}, h("option", { value: "en", selected: ME.language === "en" }, "English"), h("option", { value: "ur", selected: ME.language === "ur" }, "اردو"));
  const cur = h("input", { type: "password", autocomplete: "current-password" }), nw = h("input", { type: "password", autocomplete: "new-password" });
  const err1 = h("p", { class: "err" }), err2 = h("p", { class: "err" });
  const docInfo = ME.role === "doctor" ? h("p", { class: "muted", style: "margin-top:-14px;margin-bottom:18px" },
    [ME.pmdc_number && (ME.licence_authority || "Licence") + " " + ME.pmdc_number, ME.institution, ME.specialty].filter(Boolean).join(", ")) : null;
  main.replaceChildren(pageHead("Account", ME.email), docInfo || "",
    h("div", { class: "grid-2" },
      h("section", { class: "panel" }, h("form", { style: "display:grid;gap:14px", onsubmit: async (e) => { e.preventDefault(); err1.textContent = "";
          try { ME = await api("/api/auth/me", { method: "PATCH", json: { name: name.value, language: lang.value } }); toast("Profile saved"); render(); } catch (ex) { err1.textContent = ex.message; } } },
        h("h2", {}, "Profile"), h("label", { class: "field" }, "Name", name),
        h("label", { class: "field" }, "Language for explanations", lang), err1, h("div", {}, h("button", { class: "btn" }, "Save profile")))),
      h("section", { class: "panel" }, h("form", { style: "display:grid;gap:14px", onsubmit: async (e) => { e.preventDefault(); err2.textContent = "";
          try {
            const r = await api("/api/auth/me", { method: "PATCH", json: { current_password: cur.value, new_password: nw.value } });
            if (r.token) { TOKEN = r.token; store.set("eg_token", r.token); }   // other devices are signed out, this one stays in
            cur.value = nw.value = ""; toast("Password changed. Other devices have been signed out.");
          } catch (ex) { err2.textContent = ex.message; } } },
        h("h2", {}, "Change password"), h("label", { class: "field" }, "Current password", cur),
        h("label", { class: "field" }, "New password", h("span", { class: "hint" }, "At least 8 characters, with a letter and a number"), nw), err2,
        h("div", {}, h("button", { class: "btn" }, "Change password"))))),
    h("section", { class: "panel", style: "margin-top:18px" }, h("h2", {}, "Sessions"),
      h("p", { class: "muted" }, "Lost a phone or signed in on a shared computer? Sign out of EyeGuard on every device, including this one."),
      h("div", {}, h("button", { class: "btn quiet", onclick: async () => {
        try { await api("/api/auth/logout-all", { method: "POST" }); signOut("You have been signed out on all devices."); } catch (ex) { toast(ex.message); } } },
        "Sign out on all devices"))));
}

render();
