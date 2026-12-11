"""Run EyeGuard for phones and computers on the same Wi-Fi, and show the address to use.

Starts the server on all network interfaces (port 8000), opens that port in Windows Firewall for
private networks when allowed, waits until the models are loaded and prints the Wi-Fi address
for the website and the mobile app.

Usage (from the backend folder):  python lan.py [--port 8000]
"""
from __future__ import annotations

import argparse
import ipaddress
import os
import socket
import subprocess  # nosec B404 - starts uvicorn and netsh with fixed arguments
import sys
import time
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
RULE = "EyeGuard-{port}"


def lan_addresses() -> list[str]:
    """Private IPv4 addresses of this computer, the one used for the default route first."""
    found: list[str] = []
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(("10.255.255.255", 1))          # no packet is sent; picks the outgoing interface
            found.append(s.getsockname()[0])
    except OSError:
        pass
    try:
        found += socket.gethostbyname_ex(socket.gethostname())[2]
    except OSError:
        pass
    out = []
    for a in found:
        try:
            ip = ipaddress.ip_address(a)
        except ValueError:
            continue
        if ip.is_private and not ip.is_loopback and not ip.is_link_local and a not in out:
            out.append(a)
    # virtual adapters (Hyper-V, WSL, VirtualBox) commonly use 172.x; prefer 192.168.x / 10.x
    return sorted(out, key=lambda a: (out.index(a) != 0, not a.startswith(("192.168.", "10."))))


def open_firewall(port: int) -> str:
    """Allow incoming connections on the port (Windows only). All network profiles, because Windows
    often marks home Wi-Fi as Public; the server itself requires sign-in and limits requests."""
    if os.name != "nt":
        return "not windows"
    name = RULE.format(port=port)
    show = subprocess.run(["netsh", "advfirewall", "firewall", "show", "rule", f"name={name}"],  # nosec B603 B607
                          capture_output=True, text=True)
    if show.returncode == 0 and name in show.stdout:
        return "exists"
    add = subprocess.run(["netsh", "advfirewall", "firewall", "add", "rule", f"name={name}", "dir=in",  # nosec B603 B607
                          "action=allow", "protocol=TCP", f"localport={port}", "profile=any"],
                         capture_output=True, text=True)
    return "added" if add.returncode == 0 else "denied"


def wait_healthy(port: int, server: subprocess.Popen, timeout: float = 300) -> bool:
    t0 = time.time()
    while time.time() - t0 < timeout:
        if server.poll() is not None:
            return False
        try:
            with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/health", timeout=3) as r:  # nosec B310 - fixed local URL
                if r.status == 200:
                    return True
        except Exception:  # noqa: BLE001  # nosec B110 - still starting
            pass
        time.sleep(1)
    return False


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--port", type=int, default=8000)
    a = ap.parse_args()
    try:
        import uvicorn  # noqa: F401
    except ImportError:
        print("The server packages are not installed for this Python. Run once:\n"
              f'    "{sys.executable}" -m pip install -r requirements.txt')
        return 1

    fw = open_firewall(a.port)
    print("Starting the EyeGuard server (loading models can take a minute)...", flush=True)
    server = subprocess.Popen([sys.executable, "-m", "uvicorn", "app:app", "--host", "0.0.0.0",  # nosec B104 B603 - LAN mode on purpose
                               "--port", str(a.port), "--timeout-keep-alive", "15"], cwd=HERE)
    try:
        if not wait_healthy(a.port, server):
            print("The server did not start. Read the messages above for the reason.")
            return 1
        ips = lan_addresses()
        url = f"http://{ips[0]}:{a.port}" if ips else None
        line = "=" * 60
        print(f"\n{line}")
        print(f"  On this computer : http://127.0.0.1:{a.port}")
        if url:
            print(f"  Phone / other PC : {url}")
            for other in ips[1:]:
                print(f"  (other adapters) : http://{other}:{a.port}")
        else:
            print("  No Wi-Fi address found: connect this computer to Wi-Fi.")
        print(line)
        if url:
            print("Mobile app: tap Change under the sign-in box, enter the 'Phone' address, Test, Save.")
            print("The phone must be on the SAME Wi-Fi. Test first in the phone's browser:")
            print(f"    {url}/api/health   (should show \"status\": \"ok\")")
            (HERE / "lan_url.txt").write_text(url + "\n", encoding="utf-8")
        if fw == "denied":
            print("\nWindows Firewall may block the phone. Start everything with start_all.bat, which asks")
            print("Windows once for permission to open the port.")
        elif fw in ("added", "exists"):
            print(f"\nWindows Firewall: port {a.port} is open.")
            print("If the phone still cannot connect, the Wi-Fi probably blocks devices from reaching each")
            print("other (common on university Wi-Fi): connect the laptop to your phone's hotspot instead.")
        print("\nKeep this window open. Press Ctrl+C to stop.\n", flush=True)
        while server.poll() is None:
            time.sleep(1)
        print("The server stopped.")
        return 1
    except KeyboardInterrupt:
        print("\nStopping...")
        return 0
    finally:
        if server.poll() is None:
            server.terminate()


if __name__ == "__main__":
    sys.exit(main())
