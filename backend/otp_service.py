"""Email one-time codes (OTP) for EyeGuard-XAI account verification.

Every new account must prove that it owns its email address before it can sign in: the server
emails a 6-character code that expires after a few minutes.

Settings (environment variables, or a file backend/.env with KEY=value lines):
    SMTP_SERVER          default smtp.gmail.com
    SMTP_PORT            default 587 (STARTTLS)
    SMTP_USERNAME        the sending mailbox, e.g. eyeguard.fyp@gmail.com
    SMTP_PASSWORD        for Gmail: a 16-character *app password* (not the normal password)
    FROM_EMAIL           default = SMTP_USERNAME
    OTP_EXPIRY_MINUTES   default 5
    EYEGUARD_OTP_DEV     1 = when SMTP is not configured, print the code in the server window
                         instead of failing (default 1, convenient for the prototype; set 0 when deployed)

Adapted from the team's OTP service (secrets-based code, UTC expiry, constant-time compare).
Codes are never stored in plain text: the database keeps an HMAC of the code.
"""

from __future__ import annotations

import hashlib
import hmac
import html
import logging
import os
import secrets
import smtplib
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from pathlib import Path

logger = logging.getLogger(__name__)


def _load_env_file(path: Path = Path(__file__).with_name(".env")) -> None:
    """Read KEY=value lines from backend/.env without overriding real environment variables."""
    if not path.exists():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


_load_env_file()


@dataclass(frozen=True)
class OTPChallenge:
    """An OTP and the time at which it stops being valid."""

    code: str
    expires_at: datetime


class OTPService:
    """Generate short-lived email OTPs and send verification messages."""

    def __init__(self) -> None:
        self.app_name = os.getenv("APP_NAME", "EyeGuard-XAI")
        self.smtp_server = os.getenv("SMTP_SERVER", "smtp.gmail.com")
        self.smtp_port = int(os.getenv("SMTP_PORT", "587"))
        self.smtp_username = os.getenv("SMTP_USERNAME", "")
        self.smtp_password = os.getenv("SMTP_PASSWORD", "").replace(" ", "")   # Gmail shows app passwords in 4 groups
        self.from_email = os.getenv("FROM_EMAIL", self.smtp_username)
        self.expiry_minutes = int(os.getenv("OTP_EXPIRY_MINUTES", "5"))
        self.dev_mode = os.getenv("EYEGUARD_OTP_DEV", "1") == "1"

    @property
    def configured(self) -> bool:
        return bool(self.smtp_username and self.smtp_password and self.from_email)

    @staticmethod
    def generate_otp() -> str:
        """Six hexadecimal characters (about 16.7 million possibilities)."""
        return secrets.token_hex(3)

    def create_challenge(self) -> OTPChallenge:
        return OTPChallenge(code=self.generate_otp(),
                            expires_at=datetime.now(timezone.utc) + timedelta(minutes=self.expiry_minutes))

    @staticmethod
    def is_otp_expired(expires_at: datetime) -> bool:
        """Check expiry using timezone-aware UTC timestamps (SQLite returns naive datetimes)."""
        if expires_at.tzinfo is None:
            expires_at = expires_at.replace(tzinfo=timezone.utc)
        return datetime.now(timezone.utc) >= expires_at

    @staticmethod
    def normalize_code(code: str) -> str:
        return (code or "").strip().lower()

    @staticmethod
    def hash_code(code: str, email: str, secret: str) -> str:
        """HMAC of the code, bound to the email, so the database never holds a usable code."""
        msg = f"{email.lower()}:{OTPService.normalize_code(code)}".encode()
        return hmac.new(secret.encode(), msg, hashlib.sha256).hexdigest()

    def verify_hash(self, stored_hash: str | None, expires_at: datetime | None, submitted: str, email: str,
                    secret: str) -> bool:
        """Constant-time check of a submitted code against the stored HMAC."""
        code = self.normalize_code(submitted)
        if not stored_hash or expires_at is None or len(code) != 6 or self.is_otp_expired(expires_at):
            return False
        return secrets.compare_digest(stored_hash, self.hash_code(code, email, secret))

    def send_email(self, to_email: str, subject: str, html_content: str) -> bool:
        """Send an HTML email, returning False only for configuration / transport / auth failures."""
        if not self.configured:
            logger.error("SMTP credentials are not configured; cannot send OTP email")
            return False
        message = MIMEMultipart("alternative")
        message["Subject"] = subject
        message["From"] = f"{self.app_name} <{self.from_email}>"
        message["To"] = to_email
        message.attach(MIMEText(html_content, "html"))
        try:
            with smtplib.SMTP(self.smtp_server, self.smtp_port, timeout=20) as server:
                server.starttls()
                server.login(self.smtp_username, self.smtp_password)
                server.sendmail(self.from_email, [to_email], message.as_string())
        except (OSError, smtplib.SMTPException):
            logger.exception("Unable to send OTP email to %s", to_email)
            return False
        return True

    def _body(self, name: str, code: str, intro: str) -> str:
        return (f"<div style='font-family:Arial,sans-serif;max-width:480px'>"
                f"<h2 style='color:#1e3a5f'>Hello {html.escape(name)}</h2><p>{intro}</p>"
                f"<p style='font-size:30px;letter-spacing:6px;font-weight:bold;color:#0f766e'>{html.escape(code.upper())}</p>"
                f"<p>This code expires in {self.expiry_minutes} minutes. If you did not create an "
                f"{html.escape(self.app_name)} account, ignore this email.</p></div>")

    def deliver(self, recipient_name: str, email: str, code: str, resend: bool = False) -> str:
        """Send the code. Returns 'email' when sent, 'console' in dev mode without SMTP, '' when it failed."""
        subject = (f"New verification code - {self.app_name}" if resend else f"Verify your {self.app_name} account")
        intro = "Your new verification code is:" if resend else "Your verification code is:"
        if self.configured and self.send_email(email, subject, self._body(recipient_name, code, intro)):
            return "email"
        if self.dev_mode and not self.configured:
            # prototype fallback: no mailbox configured, so show the code to whoever runs the server
            print(f"\n[EyeGuard OTP] verification code for {email}: {code.upper()} "
                  f"(valid {self.expiry_minutes} min; set SMTP_USERNAME / SMTP_PASSWORD to send real emails)\n", flush=True)
            return "console"
        return ""


otp_service = OTPService()
