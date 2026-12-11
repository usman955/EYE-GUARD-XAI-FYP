"""
EyeGuard-XAI — security and network protections shared by the whole API.

  SecurityHeaders   browser protections on every response (CSP, no framing, no MIME sniffing,
                    no referrer, HSTS when served over https, no caching of API data)
  BodyLimit         rejects oversized requests before they are read (26 MB uploads, 1 MB JSON)
  client_ip()       the real visitor address, also behind the Cloudflare tunnel
  limit()/hit()     sliding-window rate limits per IP address or per account
  audit()           security log in backend/data/security.log (never passwords or codes)

Settings (environment variables)
  EYEGUARD_PUBLIC=1        the server is published on the internet (set by public.py):
                           API docs are hidden and visitor IPs are read from the tunnel
  EYEGUARD_TRUST_PROXY=1   read the visitor IP from a header set by the tunnel or reverse proxy,
                           only for requests that arrive from a trusted proxy address
  EYEGUARD_TRUSTED_PROXIES addresses/networks of that proxy (default 127.0.0.1,::1)
  EYEGUARD_IP_HEADER       header(s) holding the visitor IP, first found wins
                           (default cf-connecting-ip,x-forwarded-for; behind nginx use x-real-ip)
  EYEGUARD_CORS_ORIGINS    extra web origins allowed to call the API, comma separated
  EYEGUARD_DOCS=1          keep /docs available even in public mode
"""
from __future__ import annotations

import ipaddress
import json
import logging
import os
import threading
import time
from collections import defaultdict, deque
from logging.handlers import RotatingFileHandler

from fastapi import HTTPException, Request
from starlette.datastructures import Headers, MutableHeaders

from db import DATA_DIR

PUBLIC = os.environ.get("EYEGUARD_PUBLIC", "0") == "1"
TRUST_PROXY = os.environ.get("EYEGUARD_TRUST_PROXY", "1" if PUBLIC else "0") == "1"
SHOW_DOCS = os.environ.get("EYEGUARD_DOCS", "0" if PUBLIC else "1") == "1"
CORS_ORIGINS = [o.strip().rstrip("/") for o in os.environ.get("EYEGUARD_CORS_ORIGINS", "").split(",") if o.strip()]
# Local development pages (for example the Expo web preview on :8081) may call a local server.
CORS_LOCAL_REGEX = None if PUBLIC else r"^https?://(localhost|127\.0\.0\.1)(:\d+)?$"

MAX_UPLOAD = 25 * 1024 * 1024                  # one fundus photo
MAX_MULTIPART = MAX_UPLOAD + 1024 * 1024       # photo + form fields
MAX_JSON = 1024 * 1024                         # every other request
MAX_JSON_UPLOAD = (MAX_UPLOAD * 4) // 3 + 4096  # a photo sent as base64 JSON (mobile app)
JSON_UPLOAD_PATHS = ("/api/scans/json",)

def _networks(spec: str) -> list:
    out = []
    for part in spec.split(","):
        part = part.strip()
        if part:
            try:
                out.append(ipaddress.ip_network(part, strict=False))
            except ValueError:
                print(f"EYEGUARD_TRUSTED_PROXIES: ignoring '{part}'", flush=True)
    return out


TRUSTED_PROXIES = _networks(os.environ.get("EYEGUARD_TRUSTED_PROXIES", "127.0.0.1,::1"))
IP_HEADERS = [h.strip().lower() for h in os.environ.get("EYEGUARD_IP_HEADER", "cf-connecting-ip,x-forwarded-for").split(",")
              if h.strip()]

# --------------------------------------------------------------------------- audit log
log = logging.getLogger("eyeguard.security")
if not log.handlers:
    _h = RotatingFileHandler(DATA_DIR / "security.log", maxBytes=1_000_000, backupCount=5, encoding="utf-8")
    _h.setFormatter(logging.Formatter("%(asctime)s %(message)s"))
    log.addHandler(_h)
    log.setLevel(logging.INFO)
    log.propagate = False


def audit(event: str, request: Request | None = None, **fields) -> None:
    """One JSON line per security event. Callers pass ids and emails, never passwords or codes."""
    rec = {"event": event}
    if request is not None:
        rec["ip"] = client_ip(request)
    rec.update({k: v for k, v in fields.items() if v is not None})
    log.info(json.dumps(rec, ensure_ascii=False, default=str))


# --------------------------------------------------------------------------- client address
def _trusted(peer: str) -> bool:
    if peer == "localhost":
        return True
    try:
        ip = ipaddress.ip_address(peer)
    except ValueError:
        return False
    return any(ip in n for n in TRUSTED_PROXIES)


def client_ip(request: Request) -> str:
    peer = request.client.host if request.client else "unknown"
    if TRUST_PROXY and _trusted(peer):          # only our own tunnel/proxy may tell us who the visitor is
        for name in IP_HEADERS:
            v = request.headers.get(name)
            if v:
                # X-Forwarded-For: the right-most entry was added by our proxy; earlier ones come from the client
                return v.split(",")[-1].strip()[:64]
    return peer


# --------------------------------------------------------------------------- rate limits
class RateLimiter:
    """In-memory sliding window. Enough for one server process (the laptop deployment)."""

    def __init__(self):
        self._hits: dict[str, deque] = defaultdict(deque)
        self._lock = threading.Lock()

    def hit(self, key: str, limit: int, window: float) -> float:
        """Record one request. Returns 0 if allowed, otherwise the seconds to wait."""
        t = time.monotonic()
        with self._lock:
            q = self._hits[key]
            while q and q[0] <= t - window:
                q.popleft()
            if len(q) >= limit:
                return max(1.0, q[0] + window - t)
            q.append(t)
            if len(self._hits) > 50_000:            # forget idle keys so memory stays small
                for k in [k for k, v in self._hits.items() if not v][:10_000]:
                    del self._hits[k]
            return 0.0

    def reset(self):
        with self._lock:
            self._hits.clear()


LIMITER = RateLimiter()


def check(name: str, key: str, limit: int, window: float, request: Request | None = None) -> None:
    wait = LIMITER.hit(f"{name}:{key}", limit, window)
    if wait:
        audit("rate_limited", request, rule=name, key=key)
        mins = int(wait // 60)
        msg = f"Too many requests. Try again in {mins + 1} minute{'s' if mins else ''}." if wait > 60 \
            else f"Too many requests. Try again in {int(wait) + 1} seconds."
        raise HTTPException(429, msg, headers={"Retry-After": str(int(wait) + 1)})


def limit(name: str, n: int, window: float):
    """FastAPI dependency: at most n requests per window seconds from one IP address."""
    def dep(request: Request):
        check(name, client_ip(request), n, window, request)
    return dep


# --------------------------------------------------------------------------- middleware
CSP = ("default-src 'self'; script-src 'self'; "
       "style-src 'self' 'unsafe-inline' https://fonts.googleapis.com; font-src 'self' https://fonts.gstatic.com; "
       "img-src 'self' data: blob:; connect-src 'self'; object-src 'none'; base-uri 'none'; "
       "frame-ancestors 'none'; form-action 'self'")
BASE_HEADERS = {
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "no-referrer",
    "Permissions-Policy": "camera=(), microphone=(), geolocation=(), payment=()",
    "Cross-Origin-Opener-Policy": "same-origin",
    "Cross-Origin-Resource-Policy": "same-origin",
}


class SecurityHeaders:
    """Pure ASGI middleware, so streamed chat answers are not buffered."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        path = scope.get("path", "")
        https = scope.get("scheme") == "https"

        async def send_with_headers(msg):
            if msg["type"] == "http.response.start":
                h = MutableHeaders(scope=msg)
                for k, v in BASE_HEADERS.items():
                    if k not in h:
                        h[k] = v
                if not path.startswith(("/docs", "/redoc")) and "content-security-policy" not in h:
                    h["Content-Security-Policy"] = CSP      # the docs page needs its own scripts
                if path.startswith("/api/") and "cache-control" not in h:
                    h["Cache-Control"] = "no-store"          # medical data must not stay in caches
                if https:
                    h["Strict-Transport-Security"] = "max-age=31536000"
            await send(msg)

        await self.app(scope, receive, send_with_headers)


class BodyLimit:
    """Refuse request bodies above the limit, by Content-Length and while reading chunked bodies."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        headers = Headers(scope=scope)
        if headers.get("content-type", "").startswith("multipart/"):
            cap = MAX_MULTIPART
        elif scope.get("path", "") in JSON_UPLOAD_PATHS:
            cap = MAX_JSON_UPLOAD + 4096
        else:
            cap = MAX_JSON
        try:
            declared = int(headers.get("content-length", "0") or 0)
        except ValueError:
            declared = 0
        if declared > cap:
            return await _reject(send, cap)
        seen = 0

        async def counted_receive():
            nonlocal seen
            msg = await receive()
            if msg["type"] == "http.request":
                seen += len(msg.get("body", b""))
                if seen > cap:
                    raise HTTPException(413, _too_big(cap))
            return msg

        await self.app(scope, counted_receive, send)


def _too_big(cap: int) -> str:
    return f"The request is too large (limit {cap // (1024 * 1024)} MB)."


async def _reject(send, cap: int):
    body = json.dumps({"detail": _too_big(cap)}).encode()
    await send({"type": "http.response.start", "status": 413,
                "headers": [(b"content-type", b"application/json"), (b"content-length", str(len(body)).encode()),
                            (b"connection", b"close")]})
    await send({"type": "http.response.body", "body": body})
