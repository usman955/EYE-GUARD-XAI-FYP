"""
EyeGuard-XAI — FastAPI backend.

    cd EyeGuard-XAI/backend
    pip install -r requirements.txt
    python -m uvicorn app:app --host 127.0.0.1 --port 8000
    -> http://127.0.0.1:8000       web app
       http://127.0.0.1:8000/docs  interactive API documentation

Accounts and data (Phase 8, api_clinic.py)
    POST /api/auth/register | /api/auth/login        GET/PATCH /api/auth/me
    GET/POST /api/admin/users   PATCH /api/admin/users/{id}              (admin)
    GET /api/dashboard
    GET/POST /api/patients   GET/PATCH/DELETE /api/patients/{id}          (doctor, admin)
    POST /api/scans (multipart file, eye, patient_id)   GET /api/scans   GET/PATCH/DELETE /api/scans/{id}
    GET /api/scans/{id}/explain   POST /api/scans/{id}/prepare
    GET/DELETE /api/scans/{id}/chat   POST /api/scans/{id}/chat   POST /api/scans/{id}/chat/stream
    GET /api/scans/{id}/report.pdf   GET /api/knowledge
Model and language model
    GET /api/health   POST /api/predict (not saved)   POST /api/explain   POST /api/chat[/stream]
    GET /api/llm/status   POST /api/llm/config (admin)
"""
from __future__ import annotations

import envfile  # noqa: F401  (first: reads backend/.env before any setting is used)

import json
import os
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import Depends, FastAPI, File, HTTPException, Request, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

import api_clinic
import auth
import llm
import security
from db import SessionLocal, User, init_db
from model_service import EyeGuardModel, Settings

HERE = Path(__file__).resolve().parent
FRONTEND = HERE.parent / "frontend"

_model: EyeGuardModel | None = None
_load_error: str | None = None


def get_model() -> EyeGuardModel:
    global _model, _load_error
    if _model is None and _load_error is None:
        try:
            s = Settings()
            if os.environ.get("EYEGUARD_MODEL"):
                s.model_path = Path(os.environ["EYEGUARD_MODEL"])
            _model = EyeGuardModel(s)
        except Exception as e:  # noqa: BLE001
            _load_error = f"{type(e).__name__}: {e}"
            print(f"Model could not be loaded: {_load_error}", flush=True)   # details stay in the server window
    if _model is None:
        raise HTTPException(503, "The screening model is not available on this server.")
    return _model


api_clinic.MODEL_GETTER = get_model


@asynccontextmanager
async def lifespan(_app):
    init_db()
    with SessionLocal() as db:
        msg = auth.ensure_admin(db)
    if msg:
        print("\n" + "=" * 70 + f"\n{msg}\n" + "=" * 70 + "\n", flush=True)
    llm.warmup()
    yield


_docs = security.SHOW_DOCS                       # hidden when the server is public (EYEGUARD_PUBLIC=1)
app = FastAPI(title="EyeGuard-XAI API", version="2.1", lifespan=lifespan,
              description="Research prototype for retinal disease screening. Not a medical device.",
              docs_url="/docs" if _docs else None, redoc_url=None, openapi_url="/openapi.json" if _docs else None)
# The website is served from this same server, and the mobile app is not a browser, so neither needs CORS.
# Only origins listed in EYEGUARD_CORS_ORIGINS (and local development pages when not public) may call the API.
app.add_middleware(CORSMiddleware, allow_origins=security.CORS_ORIGINS, allow_origin_regex=security.CORS_LOCAL_REGEX,
                   allow_credentials=False, allow_methods=["GET", "POST", "PATCH", "DELETE"],
                   allow_headers=["Authorization", "Content-Type", "Accept"], max_age=600)
app.add_middleware(security.BodyLimit)
app.add_middleware(security.SecurityHeaders)      # added last = outermost, so every response gets the headers
app.include_router(api_clinic.router)


@app.get("/api/health")
def health():
    """Public check used by the app's "Test connection". Model details are not exposed."""
    try:
        m = get_model()
        return {"status": "ok", "service": "eyeguard", "classes": m.classes}
    except HTTPException as e:
        return {"status": "model_missing", "service": "eyeguard", "detail": e.detail}


@app.post("/api/predict")
async def predict(request: Request, file: UploadFile = File(...), u: User = Depends(auth.current_user)):
    """Analyse an image without saving it."""
    security.check("analyse", str(u.id), 30, 600, request)
    data, _ext = await api_clinic.read_upload(file)
    from starlette.concurrency import run_in_threadpool
    p = await run_in_threadpool(api_clinic.run_model, data)
    return api_clinic.prediction_to_api(p)


class ExplainIn(BaseModel):
    result: dict = Field(..., description="the JSON returned by /api/predict (images may be left out)")
    audience: str = Field("patient", pattern="^(doctor|patient)$")
    language: str = Field("en", pattern="^(en|ur)$")


class ChatMsg(BaseModel):
    role: str = Field(..., pattern="^(user|assistant)$")
    content: str = Field(..., max_length=4000)


class ChatIn(ExplainIn):
    messages: list[ChatMsg] = Field(..., min_length=1, max_length=40)


class LLMConfigIn(BaseModel):
    provider: str | None = Field(None, pattern="^(ollama|api|rules)$")
    fallback: bool | None = None
    ollama_url: str | None = None
    ollama_model: str | None = None
    api_base: str | None = None
    api_model: str | None = None
    api_key: str | None = None
    temperature: float | None = Field(None, ge=0, le=1)
    max_tokens: int | None = Field(None, ge=64, le=2000)


def _strip_images(r: dict) -> dict:
    return {k: v for k, v in r.items() if k not in ("gradcam", "preprocessed")}


@app.post("/api/explain")
def explain(body: ExplainIn, request: Request, u: User = Depends(auth.current_user)):
    security.check("explain", str(u.id), 60, 600, request)
    return llm.explain(_strip_images(body.result), api_clinic.audience_for(u, body.audience), body.language)


@app.post("/api/chat/stream")
def chat_stream(body: ChatIn, request: Request, u: User = Depends(auth.current_user)):
    security.check("chat", str(u.id), 40, 600, request)
    msgs = [m.model_dump() for m in body.messages]
    if not msgs or msgs[-1]["role"] != "user":
        raise HTTPException(422, "The last message must come from the user.")
    aud = api_clinic.audience_for(u, body.audience)

    def events():
        try:
            for ev in llm.chat_stream(msgs, _strip_images(body.result), aud, body.language):
                yield json.dumps(ev, ensure_ascii=False) + "\n"
        except Exception as e:  # noqa: BLE001
            security.log.exception("chat failed: %s", type(e).__name__)
            yield json.dumps({"type": "error", "detail": "The assistant could not answer. Try again."}) + "\n"
    return StreamingResponse(events(), media_type="application/x-ndjson",
                             headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


@app.post("/api/chat")
def chat(body: ChatIn, request: Request, u: User = Depends(auth.current_user)):
    security.check("chat", str(u.id), 40, 600, request)
    try:
        return llm.chat([m.model_dump() for m in body.messages], _strip_images(body.result),
                        api_clinic.audience_for(u, body.audience), body.language)
    except ValueError as e:
        raise HTTPException(422, str(e))


@app.get("/api/llm/status")
def llm_status(_: User = Depends(auth.current_user)):
    return llm.status()


@app.post("/api/llm/config")
def llm_config(body: LLMConfigIn, request: Request, admin: User = Depends(auth.require("admin"))):
    changes = body.model_dump(exclude_none=True)
    try:
        c = llm.update_config(changes)
    except ValueError as e:
        raise HTTPException(422, str(e))
    security.audit("admin_llm_config", request, admin=admin.id, fields=sorted(changes))   # names only, never the key
    return c.public()


if FRONTEND.exists():
    app.mount("/static", StaticFiles(directory=FRONTEND), name="static")

    @app.get("/")
    def index():
        return FileResponse(FRONTEND / "index.html", headers={"Cache-Control": "no-cache"})
