"""
EyeGuard-XAI — accounts, patients, scans, chat history and reports (Phase 8).
"""
from __future__ import annotations

import base64
import binascii
import io
import json
import re
import shutil
import threading
from datetime import timedelta
from pathlib import Path
from typing import Callable

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, Request, UploadFile
from fastapi.responses import Response, StreamingResponse
from PIL import Image
from pydantic import BaseModel, Field
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

import auth
import llm
import security
from security import audit, limit
from db import ChatMessage, Patient, Scan, SessionLocal, User, get_db, next_patient_code, now
from knowledge import DOCTOR, PATIENT, RELIABILITY
from otp_service import otp_service

router = APIRouter(prefix="/api")
MODEL_GETTER: Callable | None = None          # set by app.py
MAX_BYTES = security.MAX_UPLOAD
ALLOWED = {"image/jpeg", "image/png", "image/tiff", "image/bmp", "application/octet-stream"}
# The file itself must really be one of these image formats (the browser's content type is not trusted).
IMAGE_FORMATS = {"JPEG": ".jpg", "MPO": ".jpg", "PNG": ".png", "TIFF": ".tif", "BMP": ".bmp"}
MAX_PIXELS = 50_000_000                       # about 7000 x 7000; larger files are refused (decompression bombs)
Image.MAX_IMAGE_PIXELS = MAX_PIXELS
_MODEL_LOCK = threading.Lock()                # one analysis at a time: the model keeps per-image state (Grad-CAM)


def prediction_to_api(p, with_images: bool = True) -> dict:
    b64 = lambda b: base64.b64encode(b).decode() if b else None  # noqa: E731
    out = {
        "label": p.label, "display_name": p.display_name, "top_class": p.top_class,
        "confidence": round(p.confidence, 4), "uncertain": p.uncertain,
        "probabilities": {k: round(v, 4) for k, v in p.probabilities.items()},
        "warnings": p.warnings, "cam_on_retina": None if p.cam_on_retina is None else round(p.cam_on_retina, 3),
        "explanation": p.explanation, "checks": getattr(p, "checks", {}),
        "mc_dropout": getattr(p, "mc_dropout", None),
        "disclaimer": "Research prototype — not a medical diagnosis. Consult an eye specialist.",
    }
    if with_images:
        out["gradcam"], out["preprocessed"] = b64(p.gradcam_png), b64(p.preprocessed_png)
    return out


def run_model(data: bytes):
    if MODEL_GETTER is None:
        raise HTTPException(503, "Model service not configured.")
    m = MODEL_GETTER()
    try:
        with _MODEL_LOCK:
            return m.predict(data)
    except Exception:  # noqa: BLE001 — unreadable / corrupt image
        raise HTTPException(422, "This file could not be read as an image. Upload a JPEG or PNG fundus photo.")


async def read_upload(file: UploadFile) -> tuple[bytes, str]:
    """Read an uploaded photo safely: size limit, real image format, pixel limit. Returns (bytes, extension)."""
    if file.content_type not in ALLOWED:
        raise HTTPException(415, "This type of file is not supported. Upload a JPEG or PNG fundus photo.")
    data = await file.read(MAX_BYTES + 1)
    return data, check_image(data)


def check_image(data: bytes) -> str:
    """Size limit, real image format, pixel limit. Returns the file extension for storage."""
    if not data:
        raise HTTPException(400, "The file is empty.")
    if len(data) > MAX_BYTES:
        raise HTTPException(413, "The file is larger than 25 MB.")
    try:
        with Image.open(io.BytesIO(data)) as im:
            fmt, (w, h) = im.format, im.size
            im.verify()                           # structure check without decoding the whole image
    except Image.DecompressionBombError:
        raise HTTPException(413, "The image has too many pixels.")
    except Exception:  # noqa: BLE001
        raise HTTPException(415, "This file is not a readable image. Upload a JPEG or PNG fundus photo.")
    if fmt not in IMAGE_FORMATS:
        raise HTTPException(415, "This image format is not supported. Upload a JPEG or PNG fundus photo.")
    if w * h > MAX_PIXELS or min(w, h) < 32:
        raise HTTPException(413 if w * h > MAX_PIXELS else 422, "The image size is not usable for screening.")
    return IMAGE_FORMATS[fmt]


def safe_filename(name: str | None) -> str:
    """Keep only the base name, without folders or control characters (it is shown back to users)."""
    name = re.split(r"[\\/]", name or "")[-1]
    return re.sub(r"[\x00-\x1f\x7f<>\"]", "", name).strip()[:255]


# --------------------------------------------------------------------------- serializers
def user_out(u: User) -> dict:
    return {"id": u.id, "email": u.email, "name": u.name, "role": u.role, "active": u.active,
            "status": u.status, "pmdc_number": u.pmdc_number, "licence_authority": u.licence_authority, "institution": u.institution, "specialty": u.specialty,
            "review_note": u.review_note, "reviewed_at": u.reviewed_at.isoformat() if u.reviewed_at else None,
            "language": u.language, "created_at": u.created_at.isoformat() if u.created_at else None,
            "last_login": u.last_login.isoformat() if u.last_login else None}


def patient_out(p: Patient, with_stats: bool = False, db: Session | None = None) -> dict:
    d = {"id": p.id, "code": p.code, "mrn": p.mrn, "name": p.name, "age": p.age, "sex": p.sex,
         "diabetes": p.diabetes, "hypertension": p.hypertension, "notes": p.notes,
         "created_at": p.created_at.isoformat() if p.created_at else None}
    if with_stats and db is not None:
        last = db.scalars(select(Scan).where(Scan.patient_id == p.id).order_by(Scan.created_at.desc()).limit(1)).first()
        d["scan_count"] = db.scalar(select(func.count(Scan.id)).where(Scan.patient_id == p.id))
        d["last_scan"] = scan_summary(last, thumb=False) if last else None
    return d


def _thumb(scan: Scan) -> str | None:
    f = Path(scan.folder) / "thumb.jpg"
    return base64.b64encode(f.read_bytes()).decode() if f.exists() else None


def scan_summary(s: Scan, thumb: bool = True) -> dict:
    r = s.result or {}
    return {"id": s.id, "created_at": s.created_at.isoformat() if s.created_at else None, "eye": s.eye,
            "label": s.label, "display_name": r.get("display_name", s.label), "top_class": s.top_class,
            "confidence": s.confidence, "uncertain": s.uncertain, "risk": llm.risk_indicator(r),
            "reviewed": s.reviewed_at is not None,
            "patient": {"id": s.patient.id, "name": s.patient.name, "code": s.patient.code} if s.patient else None,
            "owner": {"id": s.owner.id, "name": s.owner.name},
            "thumb": _thumb(s) if thumb else None}


def scan_detail(s: Scan) -> dict:
    d = scan_summary(s, thumb=False)
    imgs = {}
    for k in ("preprocessed", "gradcam"):
        f = Path(s.folder) / f"{k}.png"
        imgs[k] = base64.b64encode(f.read_bytes()).decode() if f.exists() else None
    d.update({"result": s.result, "images": imgs, "doctor_notes": s.doctor_notes,
              "reviewed_at": s.reviewed_at.isoformat() if s.reviewed_at else None,
              "original_name": s.original_name,
              "patient": patient_out(s.patient) if s.patient else None})
    return d


# --------------------------------------------------------------------------- access rules
def can_view_scan(u: User, s: Scan) -> bool:
    return u.role == "admin" or s.owner_id == u.id or (u.role == "doctor" and s.patient is not None
                                                        and s.patient.doctor_id == u.id)


def get_scan(db: Session, u: User, scan_id: int) -> Scan:
    s = db.get(Scan, scan_id)
    if s is None or not can_view_scan(u, s):
        raise HTTPException(404, "Scan not found.")
    return s


def get_patient(db: Session, u: User, pid: int) -> Patient:
    p = db.get(Patient, pid)
    if p is None or (u.role != "admin" and p.doctor_id != u.id):
        raise HTTPException(404, "Patient not found.")
    return p


def audience_for(u: User, requested: str) -> str:
    return requested if u.role in ("doctor", "admin") and requested in ("doctor", "patient") else "patient"


def visible_scans(u: User):
    q = select(Scan)
    if u.role == "user":
        q = q.where(Scan.owner_id == u.id)
    elif u.role == "doctor":
        q = q.outerjoin(Patient, Scan.patient_id == Patient.id).where(
            or_(Scan.owner_id == u.id, Patient.doctor_id == u.id))
    return q


# --------------------------------------------------------------------------- auth
class RegisterIn(BaseModel):
    name: str = Field(..., min_length=2, max_length=120)
    email: str = Field(..., max_length=254)
    password: str = Field(..., max_length=128)
    language: str = Field("en", pattern="^(en|ur)$")
    account_type: str = Field("patient", pattern="^(patient|doctor)$")
    pmdc_number: str | None = Field(None, max_length=32)
    licence_authority: str | None = Field(None, max_length=80)
    institution: str | None = Field(None, max_length=160)
    specialty: str | None = Field(None, max_length=80)


class LoginIn(BaseModel):
    email: str = Field(..., max_length=254)
    password: str = Field(..., max_length=128)


class MeIn(BaseModel):
    name: str | None = Field(None, min_length=2, max_length=120)
    language: str | None = Field(None, pattern="^(en|ur)$")
    current_password: str | None = None
    new_password: str | None = Field(None, max_length=128)


def _session(u: User) -> dict:
    return {"token": auth.make_token(u), "user": user_out(u), "expires_in_hours": auth.TOKEN_HOURS}


@router.post("/auth/register", dependencies=[Depends(limit("register", 10, 3600))])
def register(body: RegisterIn, request: Request, db: Session = Depends(get_db)):
    email = body.email.strip().lower()
    if not auth.EMAIL_RE.match(email):
        raise HTTPException(422, "Enter a valid email address.")
    auth.check_password_rules(body.password)
    if db.scalar(select(User.id).where(User.email == email)):
        raise HTTPException(409, "An account with this email already exists. Sign in instead.")
    if body.account_type == "doctor":
        pmdc = (body.pmdc_number or "").strip().upper()
        if not auth.PMDC_RE.match(pmdc):
            raise HTTPException(422, "Enter your medical licence / registration number.")
        authority = (body.licence_authority or "").strip()
        if len(authority) < 2:
            raise HTTPException(422, "Enter the authority that issued your licence (for example PMDC, Pakistan).")
        if not (body.institution or "").strip():
            raise HTTPException(422, "Enter the hospital or clinic where you work.")
        if db.scalar(select(User.id).where(User.pmdc_number == pmdc, User.status != "rejected")):
            raise HTTPException(409, "An account with this licence number already exists. Contact the administrator.")
        pending = auth.DOCTOR_APPROVAL
        u = User(email=email, name=body.name.strip(), password_hash=auth.hash_password(body.password), role="doctor",
                 status="pending" if pending else "approved", pmdc_number=pmdc, licence_authority=authority,
                 institution=body.institution.strip(),
                 specialty=(body.specialty or "").strip() or None, language=body.language, created_at=now(),
                 email_verified=False)
    else:
        u = User(email=email, name=body.name.strip(), password_hash=auth.hash_password(body.password), role="user",
                 language=body.language, created_at=now(), email_verified=False)
    db.add(u)
    db.flush()
    delivery = _send_code(u)
    if not delivery:
        db.rollback()
        raise HTTPException(503, "We could not send the verification email. Check the address and try again later.")
    db.commit()
    audit("register", request, user=u.id, email=email, role=u.role)
    return _verify_needed(u, delivery)


# --------------------------------------------------------------------------- email verification (OTP)
OTP_MAX_ATTEMPTS = 5          # wrong codes before a new code is required
OTP_RESEND_SECONDS = 60       # minimum gap between two emails


def _send_code(u: User, resend: bool = False) -> str:
    """Create a new one-time code for u, store only its HMAC, and deliver it ('email' | 'console' | '')."""
    ch = otp_service.create_challenge()
    u.otp_hash = otp_service.hash_code(ch.code, u.email, auth.SECRET)
    u.otp_expires_at, u.otp_sent_at, u.otp_attempts = ch.expires_at, now(), 0
    return otp_service.deliver(u.name, u.email, ch.code, resend=resend)


def _verify_needed(u: User, delivery: str) -> dict:
    msg = ("No email account is set up on the server yet, so the 6-character code is shown in the server window. "
           "Enter it to confirm your email." if delivery == "console"
           else f"We sent a 6-character code to {u.email}. Enter it to confirm your email.")
    return {"verify": True, "email": u.email, "delivery": delivery, "expires_minutes": otp_service.expiry_minutes, "message": msg}


def _seconds_since(t) -> float:
    if t is None:
        return 1e9
    if t.tzinfo is None:
        from datetime import timezone as _tz
        t = t.replace(tzinfo=_tz.utc)
    return (now() - t).total_seconds()


class VerifyIn(BaseModel):
    email: str = Field(..., max_length=254)
    code: str = Field(..., max_length=12)


class ResendIn(BaseModel):
    email: str = Field(..., max_length=254)


@router.post("/auth/verify-email", dependencies=[Depends(limit("verify", 30, 600))])
def verify_email(body: VerifyIn, request: Request, db: Session = Depends(get_db)):
    u = db.scalar(select(User).where(User.email == body.email.strip().lower()))
    if u is None:
        raise HTTPException(400, "That code is wrong or has expired.")
    if u.email_verified:
        raise HTTPException(409, "This email is already confirmed. Sign in instead.")
    if (u.otp_attempts or 0) >= OTP_MAX_ATTEMPTS:
        raise HTTPException(429, "Too many wrong codes. Ask for a new code.")
    if not otp_service.verify_hash(u.otp_hash, u.otp_expires_at, body.code, u.email, auth.SECRET):
        u.otp_attempts = (u.otp_attempts or 0) + 1
        db.commit()
        audit("otp_wrong", request, user=u.id, attempts=u.otp_attempts)
        if u.otp_expires_at is not None and otp_service.is_otp_expired(u.otp_expires_at):
            raise HTTPException(400, "This code has expired. Ask for a new code.")
        left = OTP_MAX_ATTEMPTS - u.otp_attempts
        raise HTTPException(400, f"That code is wrong. {left} attempt{'s' if left != 1 else ''} left." if left
                            else "Too many wrong codes. Ask for a new code.")
    u.email_verified, u.otp_hash, u.otp_expires_at, u.otp_attempts = True, None, None, 0
    audit("email_verified", request, user=u.id)
    if u.status == "pending":
        db.commit()
        return {"pending": True, "user": user_out(u),
                "message": "Email confirmed. Your request has been sent; you can sign in once the administrator has verified your licence."}
    u.last_login = now()
    db.commit()
    return _session(u)


@router.post("/auth/resend-code", dependencies=[Depends(limit("resend", 10, 600))])
def resend_code(body: ResendIn, db: Session = Depends(get_db)):
    u = db.scalar(select(User).where(User.email == body.email.strip().lower()))
    generic = {"sent": True, "message": "If this account still needs confirming, a new code has been sent."}
    if u is None or u.email_verified:
        return generic
    wait = OTP_RESEND_SECONDS - _seconds_since(u.otp_sent_at)
    if wait > 0:
        raise HTTPException(429, f"Please wait {int(wait) + 1} seconds before asking for another code.")
    delivery = _send_code(u, resend=True)
    if not delivery:
        db.rollback()
        raise HTTPException(503, "We could not send the email. Try again later.")
    db.commit()
    return _verify_needed(u, delivery)


@router.post("/auth/login", dependencies=[Depends(limit("login", 30, 600))])
def login(body: LoginIn, request: Request, db: Session = Depends(get_db)):
    email = body.email.strip().lower()
    if not auth.login_allowed(email):
        audit("login_locked", request, email=email)
        raise HTTPException(429, "Too many failed attempts. Wait 10 minutes and try again.")
    u = db.scalar(select(User).where(User.email == email))
    if u is None:
        auth.burn_time(body.password)
    if u is None or not auth.verify_password(body.password, u.password_hash):
        auth.login_failed(email)
        audit("login_failed", request, email=email)
        raise HTTPException(401, "Email or password is incorrect.")
    if u.email_verified is False:
        delivery = "previous"
        if _seconds_since(u.otp_sent_at) >= OTP_RESEND_SECONDS or (u.otp_expires_at and otp_service.is_otp_expired(u.otp_expires_at)):
            delivery = _send_code(u, resend=True) or "failed"
            db.commit()
        raise HTTPException(403, {"code": "email_unverified", "email": u.email, "delivery": delivery,
                                  "message": "Confirm your email first. Enter the 6-character code we sent you."})
    if u.status == "pending":
        raise HTTPException(403, "Your doctor account is waiting for approval. You can sign in once the administrator "
                                 "has verified your licence.")
    if u.status == "rejected":
        raise HTTPException(403, "Your doctor account was not approved"
                                 + (f": {u.review_note}" if u.review_note else ".") + " Contact the administrator.")
    if not u.active:
        raise HTTPException(403, "This account has been deactivated. Contact the administrator.")
    u.last_login = now()
    db.commit()
    auth.login_succeeded(email)
    audit("login", request, user=u.id, role=u.role)
    return _session(u)


@router.get("/auth/me")
def me(u: User = Depends(auth.current_user)):
    return user_out(u)


@router.patch("/auth/me")
def update_me(body: MeIn, request: Request, u: User = Depends(auth.current_user), db: Session = Depends(get_db)):
    u = db.merge(u)
    if body.name:
        u.name = body.name.strip()
    if body.language:
        u.language = body.language
    out = None
    if body.new_password:
        security.check("password", str(u.id), 10, 600, request)
        if not body.current_password or not auth.verify_password(body.current_password, u.password_hash):
            audit("password_change_failed", request, user=u.id)
            raise HTTPException(403, "Current password is incorrect.")
        auth.check_password_rules(body.new_password)
        u.password_hash = auth.hash_password(body.new_password)
        auth.revoke_sessions(u)                   # other devices are signed out
        audit("password_changed", request, user=u.id)
    db.commit()
    out = user_out(u)
    if body.new_password:
        out["token"] = auth.make_token(u)          # this device stays signed in
    return out


@router.post("/auth/logout-all")
def logout_all(request: Request, u: User = Depends(auth.current_user), db: Session = Depends(get_db)):
    """Sign out on every device (for example after losing a phone)."""
    u = db.merge(u)
    auth.revoke_sessions(u)
    db.commit()
    audit("logout_all", request, user=u.id)
    return {"signed_out": True}


# --------------------------------------------------------------------------- admin
class NewUserIn(BaseModel):
    name: str = Field(..., min_length=2, max_length=120)
    email: str
    password: str = Field(..., max_length=128)
    role: str = Field("doctor", pattern="^(doctor|admin)$")
    pmdc_number: str | None = Field(None, max_length=32)
    licence_authority: str | None = Field(None, max_length=80)
    institution: str | None = Field(None, max_length=160)
    specialty: str | None = Field(None, max_length=80)


class ReviewIn(BaseModel):
    note: str | None = Field(None, max_length=300)


class UserPatchIn(BaseModel):
    active: bool | None = None
    name: str | None = Field(None, min_length=2, max_length=120)
    password: str | None = Field(None, max_length=128)


@router.get("/admin/users")
def list_users(_: User = Depends(auth.require("admin")), db: Session = Depends(get_db)):
    users = db.scalars(select(User).order_by(User.created_at.desc())).all()
    counts = dict(db.execute(select(Scan.owner_id, func.count(Scan.id)).group_by(Scan.owner_id)).all())
    pcounts = dict(db.execute(select(Patient.doctor_id, func.count(Patient.id)).group_by(Patient.doctor_id)).all())
    return [{**user_out(x), "scans": counts.get(x.id, 0), "patients": pcounts.get(x.id, 0)} for x in users]


@router.post("/admin/users")
def create_user(body: NewUserIn, request: Request, admin: User = Depends(auth.require("admin")),
                db: Session = Depends(get_db)):
    email = body.email.strip().lower()
    if not auth.EMAIL_RE.match(email):
        raise HTTPException(422, "Enter a valid email address.")
    auth.check_password_rules(body.password)
    if db.scalar(select(User.id).where(User.email == email)):
        raise HTTPException(409, "An account with this email already exists.")
    pmdc = (body.pmdc_number or "").strip().upper() or None
    if pmdc and not auth.PMDC_RE.match(pmdc):
        raise HTTPException(422, "Enter a valid licence number.")
    u = User(email=email, name=body.name.strip(), password_hash=auth.hash_password(body.password),
             role=body.role, status="approved", pmdc_number=pmdc,
             licence_authority=(body.licence_authority or "").strip() or None, institution=(body.institution or "").strip() or None,
             specialty=(body.specialty or "").strip() or None, created_at=now(), reviewed_at=now())
    db.add(u)
    db.commit()
    audit("admin_create_user", request, admin=admin.id, user=u.id, role=u.role)
    return user_out(u)


@router.post("/admin/users/{uid}/approve")
def approve_user(uid: int, body: ReviewIn, request: Request, admin: User = Depends(auth.require("admin")),
                 db: Session = Depends(get_db)):
    u = db.get(User, uid)
    if u is None or u.role != "doctor":
        raise HTTPException(404, "Doctor account not found.")
    u.status, u.active, u.reviewed_at, u.review_note = "approved", True, now(), (body.note or "").strip() or None
    db.commit()
    audit("admin_approve_doctor", request, admin=admin.id, user=u.id)
    return user_out(u)


@router.post("/admin/users/{uid}/reject")
def reject_user(uid: int, body: ReviewIn, request: Request, admin: User = Depends(auth.require("admin")),
                db: Session = Depends(get_db)):
    u = db.get(User, uid)
    if u is None or u.role != "doctor":
        raise HTTPException(404, "Doctor account not found.")
    u.status, u.reviewed_at, u.review_note = "rejected", now(), (body.note or "").strip() or None
    auth.revoke_sessions(u)
    db.commit()
    audit("admin_reject_doctor", request, admin=admin.id, user=u.id)
    return user_out(u)


@router.patch("/admin/users/{uid}")
def patch_user(uid: int, body: UserPatchIn, request: Request, admin: User = Depends(auth.require("admin")),
               db: Session = Depends(get_db)):
    u = db.get(User, uid)
    if u is None:
        raise HTTPException(404, "User not found.")
    if body.active is not None:
        if u.id == admin.id and not body.active:
            raise HTTPException(422, "You cannot deactivate your own account.")
        u.active = body.active
        if not body.active:
            auth.revoke_sessions(u)
    if body.name:
        u.name = body.name.strip()
    if body.password:
        auth.check_password_rules(body.password)
        u.password_hash = auth.hash_password(body.password)
        auth.revoke_sessions(u)
    db.commit()
    audit("admin_update_user", request, admin=admin.id, user=u.id, active=body.active,
          password_reset=bool(body.password) or None)
    return user_out(u)


# --------------------------------------------------------------------------- dashboard
@router.get("/dashboard")
def dashboard(u: User = Depends(auth.current_user), db: Session = Depends(get_db)):
    base = visible_scans(u).subquery()
    total = db.scalar(select(func.count()).select_from(base))
    week = db.scalar(select(func.count()).select_from(base).where(base.c.created_at >= now() - timedelta(days=7)))
    by_label = dict(db.execute(select(base.c.label, func.count()).group_by(base.c.label)).all())
    recent = db.scalars(visible_scans(u).order_by(Scan.created_at.desc()).limit(8)).all()
    attention = []
    if u.role in ("doctor", "admin"):
        attention = db.scalars(visible_scans(u).where(Scan.label != "normal", Scan.reviewed_at.is_(None))
                               .order_by(Scan.created_at.desc()).limit(8)).all()
    out = {"scans_total": total, "scans_week": week, "by_label": by_label,
           "needs_review": len(attention) if u.role != "user" else None,
           "recent": [scan_summary(s) for s in recent], "attention": [scan_summary(s) for s in attention]}
    if u.role == "doctor":
        out["patients_total"] = db.scalar(select(func.count(Patient.id)).where(Patient.doctor_id == u.id))
    if u.role == "admin":
        out["patients_total"] = db.scalar(select(func.count(Patient.id)))
        out["users"] = dict(db.execute(select(User.role, func.count(User.id)).where(User.status == "approved")
                                       .group_by(User.role)).all())
        out["doctors_pending"] = db.scalar(select(func.count(User.id)).where(User.status == "pending"))
    return out


# --------------------------------------------------------------------------- patients
class PatientIn(BaseModel):
    name: str = Field(..., min_length=1, max_length=120)
    mrn: str | None = Field(None, max_length=64)
    age: int | None = Field(None, ge=0, le=120)
    sex: str | None = Field(None, pattern="^(male|female|other)$")
    diabetes: bool = False
    hypertension: bool = False
    notes: str | None = Field(None, max_length=4000)


class PatientPatchIn(BaseModel):
    name: str | None = Field(None, min_length=1, max_length=120)
    mrn: str | None = Field(None, max_length=64)
    age: int | None = Field(None, ge=0, le=120)
    sex: str | None = Field(None, pattern="^(male|female|other)$")
    diabetes: bool | None = None
    hypertension: bool | None = None
    notes: str | None = Field(None, max_length=4000)


@router.get("/patients")
def list_patients(q: str = "", u: User = Depends(auth.require("doctor", "admin")), db: Session = Depends(get_db)):
    stmt = select(Patient)
    if u.role == "doctor":
        stmt = stmt.where(Patient.doctor_id == u.id)
    if q.strip():
        term = q.strip()[:100].replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
        like = f"%{term}%"
        stmt = stmt.where(or_(Patient.name.ilike(like, escape="\\"), Patient.code.ilike(like, escape="\\"),
                              Patient.mrn.ilike(like, escape="\\")))
    return [patient_out(p, True, db) for p in db.scalars(stmt.order_by(Patient.created_at.desc()).limit(500)).all()]


@router.post("/patients")
def create_patient(body: PatientIn, u: User = Depends(auth.require("doctor", "admin")), db: Session = Depends(get_db)):
    p = Patient(code=next_patient_code(db), doctor_id=u.id, created_at=now(), **body.model_dump())
    db.add(p)
    db.commit()
    return patient_out(p, True, db)


@router.get("/patients/{pid}")
def read_patient(pid: int, u: User = Depends(auth.require("doctor", "admin")), db: Session = Depends(get_db)):
    p = get_patient(db, u, pid)
    return {**patient_out(p), "scans": [scan_summary(s) for s in p.scans]}


@router.patch("/patients/{pid}")
def update_patient(pid: int, body: PatientPatchIn, u: User = Depends(auth.require("doctor", "admin")),
                   db: Session = Depends(get_db)):
    p = get_patient(db, u, pid)
    for k, v in body.model_dump(exclude_unset=True).items():
        setattr(p, k, v)
    db.commit()
    return patient_out(p, True, db)


@router.delete("/patients/{pid}")
def delete_patient(pid: int, u: User = Depends(auth.require("doctor", "admin")), db: Session = Depends(get_db)):
    p = get_patient(db, u, pid)
    folders = [s.folder for s in p.scans]
    db.delete(p)
    db.commit()
    audit("patient_deleted", None, user=u.id, patient=pid)
    for f in folders:
        shutil.rmtree(f, ignore_errors=True)
    return {"deleted": pid}


# --------------------------------------------------------------------------- scans
@router.post("/scans")
async def create_scan(request: Request, file: UploadFile = File(...), eye: str = Form("unknown"),
                      patient_id: int | None = Form(None),
                      u: User = Depends(auth.current_user), db: Session = Depends(get_db)):
    security.check("analyse", str(u.id), 30, 600, request)
    data, ext = await read_upload(file)
    return await _analyse_and_save(u, db, data, ext, eye, patient_id, file.filename)


class ScanJsonIn(BaseModel):
    image: str = Field(..., max_length=security.MAX_JSON_UPLOAD)   # base64, optionally a data: URL
    filename: str | None = Field(None, max_length=255)
    eye: str = "unknown"
    patient_id: int | None = None


@router.post("/scans/json")
async def create_scan_json(body: ScanJsonIn, request: Request, u: User = Depends(auth.current_user),
                           db: Session = Depends(get_db)):
    """Same as POST /scans, with the photo as base64 in JSON (used by the mobile app: reliable on Android)."""
    security.check("analyse", str(u.id), 30, 600, request)
    b64 = body.image.split(",", 1)[1] if body.image.startswith("data:") else body.image
    try:
        data = base64.b64decode(b64, validate=True)
    except (ValueError, binascii.Error):
        raise HTTPException(400, "The photo data could not be read. Try choosing the photo again.")
    ext = check_image(data)
    return await _analyse_and_save(u, db, data, ext, body.eye, body.patient_id, body.filename)


async def _analyse_and_save(u: User, db: Session, data: bytes, ext: str, eye: str, patient_id: int | None,
                            filename: str | None):
    eye = eye if eye in ("left", "right", "unknown") else "unknown"
    patient = None
    if patient_id:
        if u.role == "user":
            raise HTTPException(403, "Only doctors can add scans to patient records.")
        patient = get_patient(db, u, patient_id)
    from starlette.concurrency import run_in_threadpool
    p = await run_in_threadpool(run_model, data)
    result = prediction_to_api(p, with_images=False)
    s = Scan(owner_id=u.id, patient_id=patient.id if patient else None, eye=eye, created_at=now(), label=p.label,
             top_class=p.top_class, confidence=float(p.confidence), uncertain=bool(p.uncertain), result=result,
             original_name=safe_filename(filename))
    db.add(s)
    db.commit()
    folder = Path(s.folder)
    folder.mkdir(parents=True, exist_ok=True)
    (folder / f"original{ext}").write_bytes(data)
    (folder / "preprocessed.png").write_bytes(p.preprocessed_png)
    if p.gradcam_png:
        (folder / "gradcam.png").write_bytes(p.gradcam_png)
    t = Image.open(io.BytesIO(p.preprocessed_png)).convert("RGB")
    t.thumbnail((160, 160))
    b = io.BytesIO()
    t.save(b, format="JPEG", quality=82)
    (folder / "thumb.jpg").write_bytes(b.getvalue())
    db.refresh(s)
    return scan_detail(s)


@router.get("/scans")
def list_scans(limit: int = Query(50, ge=1, le=200), offset: int = Query(0, ge=0), label: str | None = None,
               u: User = Depends(auth.current_user), db: Session = Depends(get_db)):
    q = visible_scans(u)
    if label:
        q = q.where(Scan.label == label)
    rows = db.scalars(q.order_by(Scan.created_at.desc()).offset(offset).limit(limit)).all()
    return [scan_summary(s) for s in rows]


@router.get("/scans/{sid}")
def read_scan(sid: int, u: User = Depends(auth.current_user), db: Session = Depends(get_db)):
    return scan_detail(get_scan(db, u, sid))


class ScanPatchIn(BaseModel):
    doctor_notes: str | None = Field(None, max_length=8000)
    reviewed: bool | None = None


@router.patch("/scans/{sid}")
def update_scan(sid: int, body: ScanPatchIn, u: User = Depends(auth.require("doctor", "admin")),
                db: Session = Depends(get_db)):
    s = get_scan(db, u, sid)
    if body.doctor_notes is not None:
        s.doctor_notes = body.doctor_notes.strip() or None
    if body.reviewed is not None:
        s.reviewed_at, s.reviewed_by = (now(), u.id) if body.reviewed else (None, None)
    db.commit()
    return scan_detail(s)


@router.delete("/scans/{sid}")
def delete_scan(sid: int, u: User = Depends(auth.current_user), db: Session = Depends(get_db)):
    s = get_scan(db, u, sid)
    if u.role == "user" and s.owner_id != u.id:
        raise HTTPException(403, "You can only delete your own scans.")
    folder = s.folder
    db.delete(s)
    db.commit()
    audit("scan_deleted", None, user=u.id, scan=sid)
    shutil.rmtree(folder, ignore_errors=True)
    return {"deleted": sid}


@router.get("/scans/{sid}/explain")
def scan_explain(sid: int, request: Request, audience: str = "patient", language: str = "en",
                 u: User = Depends(auth.current_user), db: Session = Depends(get_db)):
    s = get_scan(db, u, sid)
    security.check("explain", str(u.id), 60, 600, request)
    return llm.explain(s.result, audience_for(u, audience), language if language in ("en", "ur") else "en")


class PrepareIn(BaseModel):
    audience: str = Field("patient", pattern="^(doctor|patient)$")
    language: str = Field("en", pattern="^(en|ur)$")


class ScanChatIn(PrepareIn):
    message: str = Field(..., min_length=1, max_length=1000)


@router.post("/scans/{sid}/prepare")
def scan_prepare(sid: int, body: PrepareIn, request: Request, u: User = Depends(auth.current_user),
                 db: Session = Depends(get_db)):
    s = get_scan(db, u, sid)
    security.check("explain", str(u.id), 60, 600, request)
    return llm.prepare(s.result, audience_for(u, body.audience), body.language)


def _history(db: Session, sid: int, audience: str, lang: str) -> list[ChatMessage]:
    return db.scalars(select(ChatMessage).where(ChatMessage.scan_id == sid, ChatMessage.audience == audience,
                                                ChatMessage.language == lang).order_by(ChatMessage.id)).all()


def _msg_out(m: ChatMessage) -> dict:
    return {"id": m.id, "role": m.role, "content": m.content, "provider": m.provider, "safety": m.safety,
            "created_at": m.created_at.isoformat() if m.created_at else None}


@router.get("/scans/{sid}/chat")
def scan_chat_history(sid: int, audience: str = "patient", language: str = "en",
                      u: User = Depends(auth.current_user), db: Session = Depends(get_db)):
    get_scan(db, u, sid)
    return [_msg_out(m) for m in _history(db, sid, audience_for(u, audience), language)]


@router.delete("/scans/{sid}/chat")
def scan_chat_clear(sid: int, audience: str = "patient", language: str = "en",
                    u: User = Depends(auth.current_user), db: Session = Depends(get_db)):
    get_scan(db, u, sid)
    for m in _history(db, sid, audience_for(u, audience), language):
        db.delete(m)
    db.commit()
    return {"cleared": True}


def _chat_events(sid: int, uid: int, audience: str, lang: str, message: str):
    db = SessionLocal()                     # own session: the request's session closes before streaming
    try:
        s = db.get(Scan, sid)
        hist = [{"role": m.role, "content": m.content} for m in _history(db, sid, audience, lang)][-7:]
        db.add(ChatMessage(scan_id=sid, user_id=uid, audience=audience, language=lang, role="user",
                           content=message, created_at=now()))
        db.commit()
        final = None
        for ev in llm.chat_stream(hist + [{"role": "user", "content": message}], s.result, audience, lang):
            if ev["type"] == "done":
                final = ev
            yield ev
        if final:
            db.add(ChatMessage(scan_id=sid, user_id=uid, audience=audience, language=lang, role="assistant",
                               content=final["reply"], provider=final.get("provider"), safety=final.get("safety"),
                               created_at=now()))
            db.commit()
    finally:
        db.close()


@router.post("/scans/{sid}/chat/stream")
def scan_chat_stream(sid: int, body: ScanChatIn, request: Request, u: User = Depends(auth.current_user),
                     db: Session = Depends(get_db)):
    get_scan(db, u, sid)
    security.check("chat", str(u.id), 40, 600, request)
    aud = audience_for(u, body.audience)

    def gen():
        try:
            for ev in _chat_events(sid, u.id, aud, body.language, body.message.strip()):
                yield json.dumps(ev, ensure_ascii=False) + "\n"
        except Exception as e:  # noqa: BLE001
            security.log.exception("chat failed: %s", type(e).__name__)
            yield json.dumps({"type": "error", "detail": "The assistant could not answer. Try again."}) + "\n"
    return StreamingResponse(gen(), media_type="application/x-ndjson",
                             headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


@router.post("/scans/{sid}/chat")
def scan_chat(sid: int, body: ScanChatIn, request: Request, u: User = Depends(auth.current_user),
              db: Session = Depends(get_db)):
    get_scan(db, u, sid)
    security.check("chat", str(u.id), 40, 600, request)
    final = None
    for ev in _chat_events(sid, u.id, audience_for(u, body.audience), body.language, body.message.strip()):
        if ev["type"] == "done":
            final = {k: v for k, v in ev.items() if k not in ("type", "tail")}
    return final


@router.post("/scans/{sid}/report-link")
def scan_report_link(sid: int, audience: str = "patient", u: User = Depends(auth.current_user),
                     db: Session = Depends(get_db)):
    """A 5-minute link to the PDF report, for the mobile app (opened in the phone's browser)."""
    get_scan(db, u, sid)
    aud = audience_for(u, audience)
    return {"url": f"/api/scans/{sid}/report.pdf?audience={aud}&t={auth.make_download_token(u, sid)}",
            "expires_minutes": auth.DOWNLOAD_MINUTES}


@router.get("/scans/{sid}/report.pdf")
def scan_report(sid: int, request: Request, audience: str = "patient", t: str | None = None,
                cred=Depends(auth._bearer), db: Session = Depends(get_db)):
    from report import build_pdf
    u = auth.user_from_download_token(t, sid, db) if t else auth.current_user(cred, db)
    s = get_scan(db, u, sid)
    security.check("report", str(u.id), 30, 600, request)
    pdf = build_pdf(s, audience_for(u, audience), u.name)
    return Response(pdf, media_type="application/pdf",
                    headers={"Content-Disposition": f'attachment; filename="eyeguard-report-{sid}.pdf"'})


# --------------------------------------------------------------------------- awareness content
@router.get("/knowledge")
def knowledge(lang: str = "en"):
    lang = lang if lang in PATIENT else "en"
    order = ["diabetic_retinopathy", "glaucoma", "amd", "hypertensive_retinopathy", "other_disease"]
    return [{"key": k, **{f: PATIENT[lang][k][f] for f in ("name", "what", "symptoms", "prevention", "next")},
             "reliability": RELIABILITY.get(k)} for k in order]
