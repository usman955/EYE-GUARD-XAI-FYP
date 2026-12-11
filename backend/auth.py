"""
EyeGuard-XAI — accounts and role-based access (Phase 8).

Roles
  admin   created on first start; adds doctors, manages users and AI settings
  doctor  added by the admin; manages patients, scans for patients, doctor + patient explanations
  user    signs up from the app; own scans only, patient explanations only

Passwords: PBKDF2-SHA256 (600k iterations, random salt). Sessions: signed JWT (HS256), 12 h, carrying a
token version so a password change, deactivation or "sign out everywhere" ends all older sessions.
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import os
import re
import secrets
import time
from collections import defaultdict, deque
from datetime import datetime, timedelta, timezone

import jwt
from fastapi import Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.orm import Session

from db import DATA_DIR, User, get_db, now

ROLES = ("admin", "doctor", "user")
TOKEN_HOURS = 12
_ITER = 600_000


def _secret() -> str:
    if os.environ.get("EYEGUARD_SECRET"):
        return os.environ["EYEGUARD_SECRET"]
    f = DATA_DIR / "secret.key"
    if not f.exists():
        f.write_text(secrets.token_urlsafe(48))
        _private(f)
    return f.read_text().strip()


def _private(f) -> None:
    """Owner-only file permissions (effective on Linux/macOS; Windows keeps the folder's permissions)."""
    try:
        os.chmod(f, 0o600)
    except OSError:
        pass


SECRET = _secret()


def hash_password(pw: str) -> str:
    salt = secrets.token_bytes(16)
    dk = hashlib.pbkdf2_hmac("sha256", pw.encode(), salt, _ITER)
    return f"pbkdf2_sha256${_ITER}${base64.b64encode(salt).decode()}${base64.b64encode(dk).decode()}"


def verify_password(pw: str, stored: str) -> bool:
    try:
        _, it, salt, dk = stored.split("$")
        new = hashlib.pbkdf2_hmac("sha256", pw.encode(), base64.b64decode(salt), int(it))
        return hmac.compare_digest(new, base64.b64decode(dk))
    except (ValueError, TypeError):
        return False


EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
# PMDC registration numbers look like 12345-P or 6789-D; accept letters, digits and hyphens.
PMDC_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9 ./-]{2,31}$")   # licence number: letters, digits, - / . (3-32 chars)
# New doctor accounts wait for an administrator to verify the licence (set EYEGUARD_DOCTOR_APPROVAL=0 to skip in a demo).
DOCTOR_APPROVAL = os.environ.get("EYEGUARD_DOCTOR_APPROVAL", "1") == "1"


def check_password_rules(pw: str):
    if len(pw) < 8 or not re.search(r"[A-Za-z]", pw) or not re.search(r"\d", pw):
        raise HTTPException(422, "Password must be at least 8 characters and contain a letter and a number.")


def make_token(user: User) -> str:
    t = datetime.now(timezone.utc)
    return jwt.encode({"sub": str(user.id), "role": user.role, "tv": user.token_version or 0,
                       "iat": t, "exp": t + timedelta(hours=TOKEN_HOURS)}, SECRET, algorithm="HS256")


def revoke_sessions(user: User) -> None:
    """Every token issued before this call stops working (caller commits)."""
    user.token_version = (user.token_version or 0) + 1


# A password check for unknown emails too, so response time does not reveal which emails have accounts.
_DUMMY_HASH = hash_password(secrets.token_urlsafe(16))


def burn_time(pw: str) -> None:
    verify_password(pw, _DUMMY_HASH)


# simple in-memory brute-force protection: 5 failed logins per email per 10 minutes
_failed: dict[str, deque] = defaultdict(deque)


def login_allowed(email: str) -> bool:
    q = _failed[email]
    while q and q[0] < time.time() - 600:
        q.popleft()
    return len(q) < 5


def login_failed(email: str):
    _failed[email].append(time.time())


def login_succeeded(email: str):
    _failed.pop(email, None)


def _usable(user: User | None, data: dict) -> bool:
    return (user is not None and user.active and user.status == "approved" and user.email_verified is not False
            and int(data.get("tv", 0)) == (user.token_version or 0))


_bearer = HTTPBearer(auto_error=False)


def current_user(cred: HTTPAuthorizationCredentials | None = Depends(_bearer),
                 db: Session = Depends(get_db)) -> User:
    if cred is None:
        raise HTTPException(401, "Sign in to continue.")
    try:
        data = jwt.decode(cred.credentials, SECRET, algorithms=["HS256"])
    except jwt.ExpiredSignatureError:
        raise HTTPException(401, "Your session has expired. Sign in again.")
    except jwt.PyJWTError:
        raise HTTPException(401, "Invalid session. Sign in again.")
    if data.get("purpose"):                      # a one-file download link is never a login session
        raise HTTPException(401, "Invalid session. Sign in again.")
    user = db.get(User, int(data["sub"]))
    if not _usable(user, data):
        raise HTTPException(401, "Your session has ended. Sign in again.")
    return user


DOWNLOAD_MINUTES = 5


def make_download_token(user: User, scan_id: int) -> str:
    """Short-lived token for one PDF download, so a phone can open the report in its browser
    (a browser link cannot carry the Authorization header)."""
    exp = datetime.now(timezone.utc) + timedelta(minutes=DOWNLOAD_MINUTES)
    return jwt.encode({"sub": str(user.id), "scan": scan_id, "purpose": "report", "tv": user.token_version or 0,
                       "exp": exp}, SECRET, algorithm="HS256")


def user_from_download_token(token: str, scan_id: int, db: Session) -> User:
    try:
        data = jwt.decode(token, SECRET, algorithms=["HS256"])
    except jwt.ExpiredSignatureError:
        raise HTTPException(401, "This download link has expired. Open the report again from the app.")
    except jwt.PyJWTError:
        raise HTTPException(401, "Invalid download link.")
    if data.get("purpose") != "report" or data.get("scan") != scan_id:
        raise HTTPException(401, "Invalid download link.")
    user = db.get(User, int(data["sub"]))
    if not _usable(user, data):
        raise HTTPException(401, "Invalid download link.")
    return user


def require(*roles: str):
    def dep(user: User = Depends(current_user)) -> User:
        if user.role not in roles:
            raise HTTPException(403, "Your account does not have access to this.")
        return user
    return dep


def ensure_admin(db: Session) -> str | None:
    """Create the first admin account if none exists. Returns a message for the console."""
    if db.scalar(select(User.id).where(User.role == "admin").limit(1)):
        return None
    email = os.environ.get("EYEGUARD_ADMIN_EMAIL", "admin@eyeguard.local").lower()
    pw = os.environ.get("EYEGUARD_ADMIN_PASSWORD") or (secrets.token_urlsafe(9) + "7a")
    db.add(User(email=email, name="Administrator", password_hash=hash_password(pw), role="admin", created_at=now()))
    db.commit()
    f = DATA_DIR / "admin_credentials.txt"
    f.write_text(f"EyeGuard admin account\nemail: {email}\npassword: {pw}\n"
                 f"Change this password after the first sign-in (Account page), then delete this file.\n")
    _private(f)
    return f"Admin account created: {email} / {pw}  (also saved in {f})"
