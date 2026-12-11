"""
EyeGuard-XAI — database (Phase 8).

SQLite file backend/data/eyeguard.db by default; set DATABASE_URL for PostgreSQL, e.g.
    postgresql+psycopg://user:password@host:5432/eyeguard
Tables: users, patients, scans, chat_messages.
"""
from __future__ import annotations

import os
from datetime import datetime, timezone
from pathlib import Path

from sqlalchemy import (JSON, Boolean, DateTime, Float, ForeignKey, Integer, String, Text, create_engine,
                        event, inspect, select, text)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship, sessionmaker

HERE = Path(__file__).resolve().parent
DATA_DIR = Path(os.environ.get("EYEGUARD_DATA", HERE / "data"))
DATA_DIR.mkdir(parents=True, exist_ok=True)
SCAN_DIR = DATA_DIR / "scans"
SCAN_DIR.mkdir(exist_ok=True)

DATABASE_URL = os.environ.get("DATABASE_URL") or f"sqlite:///{(DATA_DIR / 'eyeguard.db').as_posix()}"
if DATABASE_URL.startswith("postgres://"):               # Heroku/Render style URLs
    DATABASE_URL = "postgresql+psycopg://" + DATABASE_URL[len("postgres://"):]
elif DATABASE_URL.startswith("postgresql://"):
    DATABASE_URL = "postgresql+psycopg://" + DATABASE_URL[len("postgresql://"):]

_sqlite = DATABASE_URL.startswith("sqlite")
engine = create_engine(DATABASE_URL, pool_pre_ping=True,
                       connect_args={"check_same_thread": False} if _sqlite else {})
if _sqlite:
    @event.listens_for(engine, "connect")
    def _fk_on(conn, _):
        conn.execute("PRAGMA foreign_keys=ON")

SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


def now() -> datetime:
    return datetime.now(timezone.utc)


class Base(DeclarativeBase):
    pass


class User(Base):
    __tablename__ = "users"
    id: Mapped[int] = mapped_column(primary_key=True)
    email: Mapped[str] = mapped_column(String(254), unique=True, index=True)
    name: Mapped[str] = mapped_column(String(120))
    password_hash: Mapped[str] = mapped_column(String(255))
    role: Mapped[str] = mapped_column(String(16), index=True)          # admin | doctor | user
    active: Mapped[bool] = mapped_column(Boolean, default=True)
    language: Mapped[str] = mapped_column(String(4), default="en")
    # doctor sign-up: approved | pending | rejected (patients and admins are always approved)
    status: Mapped[str] = mapped_column(String(12), default="approved", index=True)
    pmdc_number: Mapped[str | None] = mapped_column(String(32), nullable=True, index=True)   # medical licence / registration number
    licence_authority: Mapped[str | None] = mapped_column(String(80), nullable=True)        # issuing body, e.g. PMDC (Pakistan)
    institution: Mapped[str | None] = mapped_column(String(160), nullable=True)
    specialty: Mapped[str | None] = mapped_column(String(80), nullable=True)
    review_note: Mapped[str | None] = mapped_column(String(300), nullable=True)
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    last_login: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    # email ownership check (one-time code). Accounts created before this feature count as verified.
    email_verified: Mapped[bool] = mapped_column(Boolean, default=True)
    otp_hash: Mapped[str | None] = mapped_column(String(64), nullable=True)        # HMAC of the code, never the code
    otp_expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    otp_sent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    otp_attempts: Mapped[int] = mapped_column(Integer, default=0)
    # raised on password change / deactivation / "sign out everywhere": older sessions stop working
    token_version: Mapped[int] = mapped_column(Integer, default=0)


class Patient(Base):
    __tablename__ = "patients"
    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(32), unique=True, index=True)   # EG-000001
    mrn: Mapped[str | None] = mapped_column(String(64), nullable=True)       # hospital record number
    name: Mapped[str] = mapped_column(String(120))
    age: Mapped[int | None] = mapped_column(Integer, nullable=True)
    sex: Mapped[str | None] = mapped_column(String(8), nullable=True)
    diabetes: Mapped[bool] = mapped_column(Boolean, default=False)
    hypertension: Mapped[bool] = mapped_column(Boolean, default=False)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    doctor_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    doctor: Mapped[User] = relationship()
    scans: Mapped[list["Scan"]] = relationship(back_populates="patient", cascade="all, delete-orphan",
                                               order_by="Scan.created_at.desc()")


class Scan(Base):
    __tablename__ = "scans"
    id: Mapped[int] = mapped_column(primary_key=True)
    owner_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    patient_id: Mapped[int | None] = mapped_column(ForeignKey("patients.id", ondelete="CASCADE"),
                                                   nullable=True, index=True)
    eye: Mapped[str] = mapped_column(String(8), default="unknown")             # left | right | unknown
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now, index=True)
    label: Mapped[str] = mapped_column(String(32), index=True)
    top_class: Mapped[str] = mapped_column(String(32))
    confidence: Mapped[float] = mapped_column(Float)
    uncertain: Mapped[bool] = mapped_column(Boolean, default=False)
    result: Mapped[dict] = mapped_column(JSON)                                 # /api/predict output without images
    original_name: Mapped[str | None] = mapped_column(String(255), nullable=True)
    doctor_notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    reviewed_by: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    owner: Mapped[User] = relationship(foreign_keys=[owner_id])
    patient: Mapped[Patient | None] = relationship(back_populates="scans")

    @property
    def folder(self) -> Path:
        return SCAN_DIR / str(self.id)


class ChatMessage(Base):
    __tablename__ = "chat_messages"
    id: Mapped[int] = mapped_column(primary_key=True)
    scan_id: Mapped[int] = mapped_column(ForeignKey("scans.id", ondelete="CASCADE"), index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    audience: Mapped[str] = mapped_column(String(8))
    language: Mapped[str] = mapped_column(String(4))
    role: Mapped[str] = mapped_column(String(10))                              # user | assistant
    content: Mapped[str] = mapped_column(Text)
    provider: Mapped[str | None] = mapped_column(String(80), nullable=True)
    safety: Mapped[str | None] = mapped_column(String(20), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


def init_db():
    Base.metadata.create_all(engine)
    _add_missing_columns()


def _add_missing_columns():
    """Tiny migration: add columns introduced after a database was first created."""
    insp = inspect(engine)
    for table in Base.metadata.sorted_tables:
        if not insp.has_table(table.name):
            continue
        have = {c["name"] for c in insp.get_columns(table.name)}
        for col in table.columns:
            if col.name in have:
                continue
            ddl = col.type.compile(dialect=engine.dialect)
            default = ""
            arg = col.default.arg if col.default is not None else None
            if isinstance(arg, bool):
                default = f" DEFAULT {('TRUE' if arg else 'FALSE') if not _sqlite else int(arg)}"
            elif isinstance(arg, (int, float)):
                default = f" DEFAULT {arg}"
            elif isinstance(arg, str):
                default = f" DEFAULT '{arg}'"
            with engine.begin() as conn:
                conn.execute(text(f'ALTER TABLE {table.name} ADD COLUMN {col.name} {ddl}{default}'))


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def next_patient_code(db) -> str:
    last = db.scalar(select(Patient.id).order_by(Patient.id.desc()).limit(1)) or 0
    return f"EG-{last + 1:06d}"
