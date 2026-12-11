"""
EyeGuard-XAI security tests for public mode (8 checks): hidden API docs, HSTS, CORS, and visitor IPs
read only from the local tunnel (spoofed headers from outside are ignored).

    python tests/security_test_public.py

Runs the real app in-process with a temporary data folder (your database and email settings are not touched).
Needs:  pip install httpx
"""
import os
import sys
import tempfile
from pathlib import Path

BACKEND = Path(__file__).resolve().parent.parent / "backend"
_tmp = tempfile.mkdtemp(prefix="eyeguard-sectest-")
(Path(_tmp) / "llm.json").write_text('{"provider": "rules", "fallback": false}')
os.environ.update({"EYEGUARD_DATA": _tmp, "EYEGUARD_LLM_CONFIG": str(Path(_tmp) / "llm.json"), "EYEGUARD_OTP_DEV": "1",
                   "EYEGUARD_ADMIN_PASSWORD": "TestAdmin12345", "SMTP_USERNAME": "", "SMTP_PASSWORD": "",
                   "EYEGUARD_PUBLIC": "1"})
os.chdir(BACKEND)
sys.path.insert(0, str(BACKEND))
from fastapi.testclient import TestClient
import app as appmod, security
R = []
def check(n, c, i=""):
    R.append(c); print(("PASS " if c else "FAIL ") + n + ("" if c else f" [{i}]"), flush=True)
with TestClient(appmod.app, base_url="https://testserver", client=("127.0.0.1", 50000)) as c:
    check("docs hidden in public mode", c.get("/docs").status_code == 404)
    check("openapi schema hidden in public mode", c.get("/openapi.json").status_code == 404)
    r = c.get("/")
    check("HSTS sent over https", "max-age" in r.headers.get("strict-transport-security", ""))
    r = c.options("/api/auth/login", headers={"Origin": "http://localhost:8081", "Access-Control-Request-Method": "POST"})
    check("local dev origins refused in public mode", "access-control-allow-origin" not in r.headers)
    login = lambda ip, i=0: c.post("/api/auth/login", json={"email": f"n{i}@test.pk", "password": "x1234567"},
                                   headers={"CF-Connecting-IP": ip}).status_code
    a = [login("203.0.113.5", i) for i in range(31)]
    check("visitor IP read from tunnel: attacker blocked", a[-1] == 429, a[-2:])
    check("other visitors behind the same tunnel unaffected", login("198.51.100.7", 99) == 401)
    check("security log shows the visitor's real IP", "203.0.113.5" in open(os.path.join(os.environ["EYEGUARD_DATA"], "security.log")).read())
with TestClient(appmod.app, base_url="https://testserver", client=("8.8.8.8", 50000)) as c:
    security.LIMITER.reset()
    codes = [c.post("/api/auth/login", json={"email": f"m{i}@test.pk", "password": "x1234567"},
                    headers={"CF-Connecting-IP": f"10.0.0.{i}"}).status_code for i in range(31)]
    check("spoofed CF-Connecting-IP from outside is ignored", codes[-1] == 429, codes[-2:])
print(f"{sum(R)}/{len(R)} passed"); sys.exit(0 if all(R) else 1)
