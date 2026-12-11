"""Run EyeGuard on this computer and publish it on a public https address.

Starts the FastAPI server on 127.0.0.1:8000 and a Cloudflare Quick Tunnel in front of it,
then prints the public address (https://<random>.trycloudflare.com). The website and the
mobile app both use that address. The address changes every time this script starts.

Network protections in this mode
  - the server listens on 127.0.0.1 only: nothing on the Wi-Fi network can reach it directly,
    all outside traffic arrives through the encrypted Cloudflare tunnel (HTTPS / TLS)
  - EYEGUARD_PUBLIC=1: API docs hidden, visitor IPs read from the tunnel for rate limits and the
    security log, HSTS sent to browsers, no CORS for other websites
  - uvicorn: proxy headers only from 127.0.0.1, limited concurrent connections, short keep-alive,
    no "server" header

Usage (from the backend folder):  python public.py [--port 8000]
"""
from __future__ import annotations

import argparse
import os
import re
import shutil
import subprocess  # nosec B404 - starts only uvicorn and cloudflared with fixed arguments
import sys
import threading
import time
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
URL_RE = re.compile(r"https://(?!api\.)[a-z0-9-]+\.trycloudflare\.com")   # not the api. host in error lines


def find_cloudflared() -> str | None:
    exe = shutil.which("cloudflared")
    if exe:
        return exe
    for p in (Path(r"C:\Program Files (x86)\cloudflared\cloudflared.exe"),
              Path(r"C:\Program Files\cloudflared\cloudflared.exe"),
              HERE / "cloudflared.exe", HERE / "cloudflared"):
        if p.exists():
            return str(p)
    return None


def wait_healthy(port: int, server: subprocess.Popen, timeout: float = 300) -> bool:
    t0 = time.time()
    while time.time() - t0 < timeout:
        if server.poll() is not None:
            return False
        try:
            with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/health", timeout=3) as r:  # nosec B310 - fixed local URL
                if r.status == 200:
                    return True
        except Exception:  # noqa: BLE001  # nosec B110 - server still starting
            pass
        time.sleep(1)
    return False


def banner(url: str) -> None:
    line = "=" * (len(url) + 8)
    print(f"\n{line}\n    {url}\n{line}")
    print("Website:     open the address above in any browser")
    print("Mobile app:  Server -> paste the address -> Test -> Save")
    print("Keep this window open. Press Ctrl+C to stop.\n", flush=True)
    (HERE / "public_url.txt").write_text(url + "\n", encoding="utf-8")


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--port", type=int, default=8000)
    a = ap.parse_args()

    cf = find_cloudflared()
    if not cf:
        print("cloudflared was not found. Install it with:\n"
              "    winget install --id Cloudflare.cloudflared\n"
              "then close this window, open a new one and run the script again.")
        return 1

    print("Starting the EyeGuard server (loading models can take a minute)...", flush=True)
    env = {**os.environ, "EYEGUARD_PUBLIC": "1", "EYEGUARD_TRUST_PROXY": "1"}
    server = subprocess.Popen([sys.executable, "-m", "uvicorn", "app:app", "--host", "127.0.0.1",
                               "--port", str(a.port), "--proxy-headers", "--forwarded-allow-ips", "127.0.0.1",
                               "--limit-concurrency", "100", "--timeout-keep-alive", "15", "--no-server-header"],
                              cwd=HERE, env=env)  # nosec B603 - fixed arguments, no shell
    try:
        if not wait_healthy(a.port, server):
            print("The server did not start. Read the messages above for the reason.")
            return 1
        print("Server is up. Opening the public tunnel...", flush=True)
        tunnel = subprocess.Popen([cf, "tunnel", "--no-autoupdate", "--url", f"http://127.0.0.1:{a.port}"],
                                  stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                                  encoding="utf-8", errors="replace")  # nosec B603 - fixed arguments, no shell
        found = threading.Event()
        recent: list[str] = []

        def pump() -> None:
            for line in tunnel.stdout:            # cloudflared logs the address once it is ready
                recent[:] = (recent + [line.strip()])[-4:]
                m = URL_RE.search(line)
                if m and not found.is_set():
                    found.set()
                    banner(m.group(0))
                elif " ERR " in line and found.is_set():
                    print("tunnel:", line.strip(), flush=True)

        threading.Thread(target=pump, daemon=True).start()
        t0 = time.time()
        while not found.is_set() and tunnel.poll() is None and time.time() - t0 < 90:
            found.wait(1)
        if not found.is_set():
            print("The tunnel did not start. Check the internet connection and try again.")
            print("Last messages from cloudflared:", *recent, sep="\n  ")
            tunnel.terminate()
            return 1
        while server.poll() is None and tunnel.poll() is None:
            time.sleep(1)
        print("The server or the tunnel stopped.")
        tunnel.terminate()
        return 1
    except KeyboardInterrupt:
        print("\nStopping...")
        return 0
    finally:
        for p in (server,) + ((tunnel,) if "tunnel" in locals() else ()):
            if p.poll() is None:
                p.terminate()


if __name__ == "__main__":
    sys.exit(main())
