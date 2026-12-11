"""
EyeGuard-XAI security tests (69 checks): headers, CORS, request size, uploads, access control,
sessions and tokens, brute-force and rate limits, injection, parallel analyses, security log.

    python tests/security_test.py path/to/fundus_photo.jpg

Runs the real app in-process with a temporary data folder (your database and email settings are not touched).
Needs the model files in backend/models and:  pip install httpx
"""
import os
import sys
import tempfile
from pathlib import Path

BACKEND = Path(__file__).resolve().parent.parent / "backend"
_IMG_ARG = str(Path(sys.argv[1]).resolve()) if len(sys.argv) > 1 else None
_tmp = tempfile.mkdtemp(prefix="eyeguard-sectest-")
(Path(_tmp) / "llm.json").write_text('{"provider": "rules", "fallback": false}')
os.environ.update({"EYEGUARD_DATA": _tmp, "EYEGUARD_LLM_CONFIG": str(Path(_tmp) / "llm.json"), "EYEGUARD_OTP_DEV": "1",
                   "EYEGUARD_ADMIN_PASSWORD": "TestAdmin12345", "SMTP_USERNAME": "", "SMTP_PASSWORD": "",
                   "EYEGUARD_PUBLIC": "0"})
os.chdir(BACKEND)
sys.path.insert(0, str(BACKEND))
import contextlib
import io
import json
import re
import threading

from PIL import Image
from fastapi.testclient import TestClient  # noqa: E402

import app as appmod  # noqa: E402
import security  # noqa: E402
from db import SessionLocal, User  # noqa: E402

if len(sys.argv) < 2:
    sys.exit("Usage: python tests/security_test.py path/to/fundus_photo.jpg")
IMG = _IMG_ARG
RESULTS = []


def check(name, cond, info=""):
    RESULTS.append((name, bool(cond)))
    print(("PASS " if cond else "FAIL ") + name + (f"  [{info}]" if info and not cond else ""), flush=True)


def jpg_bytes():
    return open(IMG, "rb").read()


with TestClient(appmod.app) as c:
    ADMIN = {"email": "admin@eyeguard.local", "password": os.environ["EYEGUARD_ADMIN_PASSWORD"]}

    def login(email, pw):
        return c.post("/api/auth/login", json={"email": email, "password": pw})

    def hdr(t):
        return {"Authorization": "Bearer " + t}

    # ---------------------------------------------------------------- headers / health / docs
    r = c.get("/")
    check("CSP on web page", "script-src 'self'" in r.headers.get("content-security-policy", ""))
    check("X-Frame-Options DENY", r.headers.get("x-frame-options") == "DENY")
    check("nosniff", r.headers.get("x-content-type-options") == "nosniff")
    check("Referrer-Policy no-referrer", r.headers.get("referrer-policy") == "no-referrer")
    check("no HSTS over plain http", "strict-transport-security" not in r.headers)
    r = c.get("/api/health")
    j = r.json()
    check("health works", j["status"] == "ok", j)
    check("health hides model details", set(j) == {"status", "service", "classes"}, j)
    check("API responses not cached", r.headers.get("cache-control") == "no-store")
    check("docs available locally", c.get("/docs").status_code == 200)

    # ---------------------------------------------------------------- CORS
    r = c.options("/api/auth/login", headers={"Origin": "https://evil.example", "Access-Control-Request-Method": "POST"})
    check("CORS refuses other websites", "access-control-allow-origin" not in r.headers, dict(r.headers))
    r = c.get("/api/health", headers={"Origin": "https://evil.example"})
    check("CORS no ACAO for other website on GET", "access-control-allow-origin" not in r.headers)
    r = c.options("/api/auth/login", headers={"Origin": "http://localhost:8081", "Access-Control-Request-Method": "POST"})
    check("CORS allows local dev page when not public", r.headers.get("access-control-allow-origin") == "http://localhost:8081")

    # ---------------------------------------------------------------- body size
    r = c.post("/api/auth/login", content=b"x" * (2 * 1024 * 1024), headers={"Content-Type": "application/json"})
    check("JSON over 1 MB refused (413)", r.status_code == 413, r.status_code)
    big = b"--b\r\nContent-Disposition: form-data; name=\"file\"; filename=\"a.jpg\"\r\nContent-Type: image/jpeg\r\n\r\n" \
          + b"0" * (27 * 1024 * 1024) + b"\r\n--b--\r\n"
    r = c.post("/api/scans", content=big, headers={"Content-Type": "multipart/form-data; boundary=b"})
    check("upload over 26 MB refused before reading (413)", r.status_code == 413, r.status_code)

    def chunks():
        yield b'{"email":"'
        for _ in range(40):
            yield b"a" * 50_000
        yield b'"}'
    r = c.post("/api/auth/login", content=chunks(), headers={"Content-Type": "application/json"})
    check("chunked JSON without length refused (413)", r.status_code == 413, r.status_code)

    # ---------------------------------------------------------------- registration + email code
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        r = c.post("/api/auth/register", json={"name": "Pat One", "email": "p1@test.pk", "password": "secret123"})
    check("register patient", r.status_code == 200 and r.json()["verify"], r.text)
    code = re.search(r"code for p1@test.pk: (\w+)", buf.getvalue()).group(1)
    check("weak password refused", c.post("/api/auth/register", json={"name": "W", "email": "w@test.pk",
                                                                      "password": "password"}).status_code == 422)
    r = login("p1@test.pk", "secret123")
    check("unverified email cannot sign in", r.status_code == 403)
    r = c.post("/api/auth/verify-email", json={"email": "p1@test.pk", "code": code})
    check("correct email code signs in", r.status_code == 200 and "token" in r.json(), r.text)

    def make_user(email, role, pw="secret123", status="approved"):
        import auth
        with SessionLocal() as db:
            u = User(email=email, name=email.split("@")[0].title(), password_hash=auth.hash_password(pw), role=role,
                     status=status, email_verified=True)
            db.add(u)
            db.commit()
            return u.id

    make_user("p2@test.pk", "user")
    make_user("d1@test.pk", "doctor")
    make_user("d2@test.pk", "doctor")
    make_user("dpend@test.pk", "doctor", status="pending")
    T = {e: login(e + "@test.pk", "secret123").json().get("token") for e in ("p1", "p2", "d1", "d2")}
    check("all test users signed in", all(T.values()), T)
    check("pending doctor cannot sign in", login("dpend@test.pk", "secret123").status_code == 403)
    TA = login(ADMIN["email"], ADMIN["password"]).json()["token"]

    # ---------------------------------------------------------------- uploads
    r = c.post("/api/scans", headers=hdr(T["p1"]), files={"file": ("x.jpg", b"<html>not an image</html>", "image/jpeg")})
    check("fake image refused (415)", r.status_code == 415, r.status_code)
    r = c.post("/api/scans", headers=hdr(T["p1"]), files={"file": ("x.html", b"<script>", "text/html")})
    check("HTML upload refused (415)", r.status_code == 415, r.status_code)
    gif = io.BytesIO()
    Image.new("RGB", (300, 300)).save(gif, "GIF")
    r = c.post("/api/scans", headers=hdr(T["p1"]), files={"file": ("x.jpg", gif.getvalue(), "image/jpeg")})
    check("GIF disguised as JPEG refused (415)", r.status_code == 415, r.status_code)
    bomb = io.BytesIO()
    Image.new("1", (9000, 9000)).save(bomb, "PNG")
    r = c.post("/api/scans", headers=hdr(T["p1"]), files={"file": ("bomb.png", bomb.getvalue(), "image/png")})
    check(f"decompression bomb ({len(bomb.getvalue())//1024} KB, 81 MP) refused (413)", r.status_code == 413, r.status_code)
    r = c.post("/api/scans", headers=hdr(T["p1"]),
               files={"file": ('..\\..\\evil<img src=x onerror=alert(1)>.jpg', jpg_bytes(), "image/jpeg")},
               data={"eye": "left"})
    check("real fundus photo accepted", r.status_code == 200, r.text[:200])
    scan_p1 = r.json()["id"]
    check("file name stripped of path and HTML", r.json()["original_name"] == "evilimg src=x onerror=alert(1).jpg",
          r.json()["original_name"])
    files = sorted(os.listdir(os.path.join(os.environ["EYEGUARD_DATA"], "scans", str(scan_p1))))
    check("original stored with detected extension", "original.jpg" in files, files)
    check("no scan without sign-in", c.post("/api/scans", files={"file": ("a.jpg", jpg_bytes(), "image/jpeg")}).status_code == 401)

    # ---------------------------------------------------------------- access control (IDOR)
    check("other patient cannot open scan", c.get(f"/api/scans/{scan_p1}", headers=hdr(T["p2"])).status_code == 404)
    check("other patient cannot delete scan", c.delete(f"/api/scans/{scan_p1}", headers=hdr(T["p2"])).status_code == 404)
    check("other patient cannot read chat", c.get(f"/api/scans/{scan_p1}/chat", headers=hdr(T["p2"])).status_code == 404)
    check("unrelated doctor cannot open scan", c.get(f"/api/scans/{scan_p1}", headers=hdr(T["d1"])).status_code == 404)
    check("admin can open scan", c.get(f"/api/scans/{scan_p1}", headers=hdr(TA)).status_code == 200)
    check("other patient's PDF refused", c.get(f"/api/scans/{scan_p1}/report.pdf", headers=hdr(T["p2"])).status_code == 404)
    pt = c.post("/api/patients", headers=hdr(T["d1"]), json={"name": "Ali Khan", "age": 50}).json()
    check("doctor B cannot open doctor A's patient", c.get(f"/api/patients/{pt['id']}", headers=hdr(T["d2"])).status_code == 404)
    check("doctor B cannot edit doctor A's patient",
          c.patch(f"/api/patients/{pt['id']}", headers=hdr(T["d2"]), json={"name": "x"}).status_code == 404)
    r = c.post("/api/scans", headers=hdr(T["d2"]), files={"file": ("a.jpg", jpg_bytes(), "image/jpeg")}, data={"patient_id": pt["id"]})
    check("doctor B cannot add scan to doctor A's patient", r.status_code == 404, r.status_code)
    check("patient cannot list patients", c.get("/api/patients", headers=hdr(T["p1"])).status_code == 403)
    check("patient cannot open admin pages", c.get("/api/admin/users", headers=hdr(T["p1"])).status_code == 403)
    check("doctor cannot open admin pages", c.get("/api/admin/users", headers=hdr(T["d1"])).status_code == 403)
    check("doctor cannot change AI settings",
          c.post("/api/llm/config", headers=hdr(T["d1"]), json={"provider": "rules"}).status_code == 403)
    check("patient cannot write doctor notes",
          c.patch(f"/api/scans/{scan_p1}", headers=hdr(T["p1"]), json={"doctor_notes": "x"}).status_code == 403)

    # ---------------------------------------------------------------- tokens
    import jwt as pyjwt
    forged = pyjwt.encode({"sub": "1", "role": "admin"}, "wrong-secret", algorithm="HS256")
    check("forged token refused", c.get("/api/auth/me", headers=hdr(forged)).status_code == 401)
    none_tok = pyjwt.encode({"sub": "1", "role": "admin"}, None, algorithm="none") if hasattr(pyjwt, "encode") else ""
    check("unsigned ('none') token refused", c.get("/api/auth/me", headers=hdr(none_tok)).status_code == 401)
    import auth
    import datetime as dt
    old = pyjwt.encode({"sub": "1", "exp": dt.datetime.now(dt.timezone.utc) - dt.timedelta(minutes=1)}, auth.SECRET, algorithm="HS256")
    check("expired token refused", c.get("/api/auth/me", headers=hdr(old)).status_code == 401)
    link = c.post(f"/api/scans/{scan_p1}/report-link", headers=hdr(T["p1"])).json()["url"]
    dl = re.search(r"t=([^&]+)", link).group(1)
    check("download link is not a login", c.get("/api/auth/me", headers=hdr(dl)).status_code == 401)
    check("download link works for its own scan", c.get(link).status_code == 200)
    check("download link refused for another scan",
          c.get(f"/api/scans/{scan_p1 + 999}/report.pdf?t={dl}").status_code == 401)

    t_phone = login("p1@test.pk", "secret123").json()["token"]
    r = c.patch("/api/auth/me", headers=hdr(T["p1"]), json={"current_password": "secret123", "new_password": "newpass456"})
    check("password change returns fresh token", r.status_code == 200 and r.json().get("token"), r.text)
    t_new = r.json()["token"]
    check("old session on other device ended", c.get("/api/auth/me", headers=hdr(t_phone)).status_code == 401)
    check("old download link ended", c.get(link).status_code == 401)
    check("fresh token works", c.get("/api/auth/me", headers=hdr(t_new)).status_code == 200)
    r = c.post("/api/auth/logout-all", headers=hdr(t_new))
    check("sign out everywhere", r.status_code == 200 and c.get("/api/auth/me", headers=hdr(t_new)).status_code == 401)
    d2_id = c.get("/api/auth/me", headers=hdr(T["d2"])).json()["id"]
    c.patch(f"/api/admin/users/{d2_id}", headers=hdr(TA), json={"active": False})
    check("deactivated account's session ends", c.get("/api/auth/me", headers=hdr(T["d2"])).status_code == 401)

    # ---------------------------------------------------------------- brute force / rate limits
    codes = [login("p2@test.pk", f"wrong{i}").status_code for i in range(6)]
    check("5 wrong passwords lock the account (429)", codes[:5] == [401] * 5 and codes[5] == 429, codes)
    check("locked even with right password", login("p2@test.pk", "secret123").status_code == 429)
    security.LIMITER.reset()
    codes = [login(f"nobody{i}@test.pk", "x1234567").status_code for i in range(31)]
    check("one IP limited to 30 login attempts / 10 min", codes[-1] == 429 and codes[-2] == 401, codes[-3:])
    check("Retry-After header sent", "retry-after" in login("x@test.pk", "x").headers)
    security.LIMITER.reset()
    codes = [c.post("/api/auth/resend-code", json={"email": f"z{i}@test.pk"}).status_code for i in range(11)]
    check("resend-code limited per IP (email bombing)", codes[-1] == 429, codes)
    security.LIMITER.reset()
    t1 = login("p1@test.pk", "newpass456").json()["token"]
    codes = [c.post(f"/api/scans/{scan_p1}/chat", headers=hdr(t1), json={"message": "What does this mean?"}).status_code
             for _ in range(41)]
    check("chat limited to 40 messages / 10 min per account", codes[-1] == 429 and codes[0] == 200, codes[:2] + codes[-2:])
    security.LIMITER.reset()

    # ---------------------------------------------------------------- injection / misc
    r = c.get("/api/patients", headers=hdr(T["d1"]), params={"q": "%' OR 1=1 --"})
    check("SQL-like search is harmless", r.status_code == 200 and r.json() == [], r.text[:100])
    r = c.get("/api/patients", headers=hdr(T["d1"]), params={"q": "%"})
    check("'%' is searched literally", r.status_code == 200 and r.json() == [], len(r.json()))
    r = c.get("/api/patients", headers=hdr(T["d1"]), params={"q": "Ali"})
    check("normal search still works", r.status_code == 200 and len(r.json()) == 1)
    r = c.post("/api/llm/config", headers=hdr(TA), json={"api_base": "http://evil.example/v1"})
    check("API key never sent over plain http (422)", r.status_code == 422, r.status_code)
    r = c.post("/api/llm/config", headers=hdr(TA), json={"ollama_url": "file:///etc/passwd"})
    check("non-http model address refused", r.status_code == 422, r.status_code)

    # ---------------------------------------------------------------- concurrent analyses stay separate
    out = {}

    def run(i):
        out[i] = c.post("/api/predict", headers=hdr(TA), files={"file": ("a.jpg", jpg_bytes(), "image/jpeg")}).json()
    th = [threading.Thread(target=run, args=(i,)) for i in range(3)]
    [t.start() for t in th]
    [t.join() for t in th]
    labels = {out[i]["top_class"] for i in out}
    check("3 parallel analyses all succeed with the same answer", len(out) == 3 and len(labels) == 1, labels)

    # ---------------------------------------------------------------- audit log
    logtxt = open(os.path.join(os.environ["EYEGUARD_DATA"], "security.log"), encoding="utf-8").read()
    events = {json.loads(line.split(" ", 2)[2])["event"] for line in logtxt.splitlines()}
    need = {"register", "email_verified", "login", "login_failed", "login_locked", "rate_limited",
            "password_changed", "logout_all", "admin_update_user"}
    check("security log records events", need <= events, need - events)
    check("security log holds no passwords", "secret123" not in logtxt and "newpass456" not in logtxt
          and os.environ["EYEGUARD_ADMIN_PASSWORD"] not in logtxt)

print(f"\n{sum(ok for _, ok in RESULTS)}/{len(RESULTS)} passed")
sys.exit(0 if all(ok for _, ok in RESULTS) else 1)
