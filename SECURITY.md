# Security and network design

EyeGuard-XAI handles retinal photographs, patient records and doctors' notes, so it is built to
keep that data private and the service available. This page lists every protection, how it was
tested, and the risks that remain.

## Threats considered

| Threat | Main protections |
|---|---|
| Eavesdropping on the network | HTTPS/TLS through the Cloudflare tunnel, HSTS, mobile app refuses `http://` on the internet |
| Password guessing, credential stuffing | Account lock after 5 failures, 30 attempts per IP per 10 min, strong password hashing |
| Stolen or leaked session | 12-hour signed tokens, token revocation (password change, deactivation, "sign out everywhere") |
| One user reading another's data | Role checks and ownership checks on every record (tested for each endpoint) |
| Malicious uploads | Real format check, size and pixel limits, safe file names, files never served back raw |
| Cross-site scripting, clickjacking | Content Security Policy, no HTML from data, `X-Frame-Options: DENY` |
| Other websites calling the API | Strict CORS (same origin only) |
| Abuse and denial of service | Request size limits, rate limits per IP and per account, limited connections |
| Email bombing through sign-up | Per-IP limits on sign-up and code resend, 60 s between codes per account |
| Tampered model files | Models loaded with `weights_only=True`, so a file cannot run code |
| Secrets leaking | `.env`, database, keys and logs are git-ignored; API keys never returned or logged |

## Network

- **Public access through an encrypted tunnel.** `start_public.bat` runs the server on
  `127.0.0.1` only, so nothing on the Wi-Fi network can connect to it directly. Internet traffic
  arrives through a Cloudflare Quick Tunnel, which provides HTTPS (TLS) and hides the laptop's
  IP address. No router ports are opened.
- **Public mode** (`EYEGUARD_PUBLIC=1`, set by the launcher):
  - API documentation (`/docs`, `/openapi.json`) is hidden.
  - Browsers receive `Strict-Transport-Security`, so they always use HTTPS.
  - Local development origins are no longer allowed by CORS.
- **Real visitor IP behind the tunnel.** The `CF-Connecting-IP` header is used for rate limits and the
  security log only when the request comes from the local tunnel. The same header sent from
  anywhere else is ignored, so it cannot be spoofed.
- **Server limits:**
  - uvicorn accepts proxy headers only from `127.0.0.1`;
  - at most 100 concurrent connections;
  - 15-second keep-alive;
  - no `Server` header.
- **Wi-Fi (LAN) mode.** `--host 0.0.0.0` is for testing on a trusted home or college network
  only. It uses plain HTTP, so use it only on networks you trust. When Windows Firewall asks,
  allow Python on **Private networks** only.

## Application

**Accounts and sessions**
- Passwords are hashed with PBKDF2-SHA256 (600,000 iterations, random salt). They must have at
  least 8 characters, including a letter and a number.
- The email address is confirmed with a one-time code:
  - only an HMAC of the code is stored;
  - the code expires;
  - 5 wrong tries require a new code;
  - a new code can be sent at most every 60 s.
- Doctor accounts need administrator approval of the medical licence before they can sign in.
- Sessions are HS256-signed JWTs valid for 12 hours.
  - Each token carries a version number. Changing the password, being deactivated or rejected,
    or using **Sign out on all devices** ends every older session at once.
  - The device that changed the password stays signed in.
- Report download links are separate 5-minute tokens. They work for one scan only and can't be
  used as a sign-in.
- Unknown emails take as long to check as real ones, so timing does not reveal who has an account.
- The secret key and the first admin password are created at random. The key files are
  owner-only on Linux and macOS.

**Access control**
- Patients see only their own scans.
- Doctors see only their own patients and scans.
- Administrators see everything.
- Records outside a user's access return "not found", so their existence is not revealed.

**Rate limits** (sliding window, per IP for sign-in pages, per account after sign-in)

| Action | Limit |
|---|---|
| Sign in | 5 failures per account, then 10 min lock; 30 attempts per IP / 10 min |
| Create account | 10 per IP / hour |
| Enter email code | 30 per IP / 10 min |
| Resend email code | 10 per IP / 10 min, and 60 s between codes |
| Change password | 10 per account / 10 min |
| Analyse a photo | 30 per account / 10 min |
| Explanations | 60 per account / 10 min |
| Chat messages | 40 per account / 10 min |
| PDF reports | 30 per account / 10 min |

**Uploads**
- The request is refused before it is read if it is over 26 MB (or 1 MB for non-upload requests).
- The file must decode as JPEG, PNG, TIFF or BMP; the browser's stated file type is not trusted.
- Images over 50 megapixels are refused, which stops decompression bombs.
- File names are cut to the base name, and control characters and HTML are removed.
- The original is stored under a fixed name with the detected extension.
- Analyses run one at a time, so Grad-CAM data from two users can never mix.

**Web browser protections (HTTP headers)**
- `Content-Security-Policy`: scripts only from this server; no plugins; no framing.
- `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy: no-referrer`.
- `Permissions-Policy` (no camera, microphone or location for the website).
- Cross-origin opener and resource policies.
- `Cache-Control: no-store` on all API responses, so medical data is not cached.
- The web app builds every page with DOM text nodes, never HTML from data.

**AI assistant**
- Answers are grounded in the scan result and pass through safety guardrails (`safety.py`).
- The API address must use `https://` so the API key is sent encrypted.
- The key is never returned by the API or written to the security log.
- Errors shown to users are generic; details stay on the server.

**Data**
- The database, scans, keys, `.env` and logs live in `backend/data/` and `backend/.env`. These are
  excluded from git.
- No dataset images or per-image lists are published.

## Mobile app

- The login token is stored in the phone's encrypted storage (Expo SecureStore).
- Plain `http://` is accepted only for private network addresses (192.168.x.x, 10.x.x.x,
  172.16–31.x.x, localhost). Internet addresses must use `https://`.
  - An address typed without a scheme gets `https://` automatically, unless it is a private address.
- Changing the server address signs the user out, so a token is never sent to a different server.
- "Test connection" accepts only a real EyeGuard server.
- Sign out on all devices is available on the Account screen.

## Security log

`backend/data/security.log` gets one JSON line per event, rotated at 1 MB with 5 old files kept.
- **Recorded:** sign-ins and failures, account locks, rate-limit hits, sign-ups, email
  confirmation, wrong codes, password changes, sign-out-everywhere, administrator actions, AI
  settings changes, and deleted patients and scans.
- **Never recorded:** passwords, codes or API keys.

## Testing

| Check | Result |
|---|---|
| `tests/security_test.py` (needs a fundus photo) | 69/69 passed |
| `tests/security_test_public.py` | 8/8 passed |
| Bandit static analysis of `backend/` | 0 issues (reviewed exceptions are marked `# nosec` with a reason) |
| pip-audit of `backend/requirements.txt` | no known vulnerabilities |
| npm audit of `mobile/` (runtime) | 3 moderate issues in Expo's build tool (`minimatch`), not in the app; fix needs an Expo downgrade |
| Full web and mobile walkthrough after the changes | all flows work, no console errors, 0 CSP violations |

The test scripts cover:
- security headers;
- CORS;
- oversized and chunked requests;
- fake, disguised and bomb images;
- path and HTML in file names;
- access between patients, between doctors, and by role;
- forged, unsigned and expired tokens, and download-link misuse;
- session revocation;
- account lock and IP rate limits;
- SQL-style and wildcard search input;
- unsafe AI addresses;
- parallel analyses;
- the content of the security log.

## Known limitations

- Rate limits are kept in memory. They reset when the server restarts, and they assume one
  server process, which matches the laptop deployment.
- Sign-up says when an email is already registered (usability over hiding account existence).
  Sign-up is rate-limited per IP.
- The website keeps its token in browser storage. The Content Security Policy blocks injected
  scripts, which is the main way such a token could be stolen.
- The SQLite database is not encrypted at rest. It relies on the laptop's Windows account and
  disk encryption (BitLocker), if enabled.
- The Quick Tunnel address changes on every start and has no uptime guarantee. A named
  Cloudflare Tunnel with a domain would give a fixed address.
- This is a research prototype, not a certified medical device. It has not had an external
  penetration test.
