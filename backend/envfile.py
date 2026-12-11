"""Load settings from backend/.env (KEY=value lines) before any other module reads them.

Real environment variables always win, so a server can set everything in its service file
instead (for example systemd's EnvironmentFile). EYEGUARD_ENV_FILE points to another file.
"""
from __future__ import annotations

import os
from pathlib import Path

DEFAULT = Path(__file__).with_name(".env")


def load(path: Path | None = None) -> None:
    if path is None:
        path = Path(os.environ["EYEGUARD_ENV_FILE"]) if os.environ.get("EYEGUARD_ENV_FILE") else DEFAULT
    if not path.is_file():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


load()
