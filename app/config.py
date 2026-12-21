"""Application configuration loaded from environment variables."""
from __future__ import annotations

import os
import time
from pathlib import Path


def _load_local_env() -> None:
    env_file = Path(__file__).resolve().parent.parent / ".env"
    if not env_file.is_file():
        return
    for line in env_file.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip().strip("\"'"))


_load_local_env()

BOT_TOKEN = os.environ.get("BOT_TOKEN", "").strip()
JAMENDO_CLIENT_ID = os.environ.get("JAMENDO_CLIENT_ID", "").strip()
OWNER_NAME = os.environ.get("OWNER_NAME", "Muhammadamin").strip() or "Muhammadamin"
BOT_NAME = os.environ.get("BOT_NAME", "Winter Music").strip() or "Winter Music"
PORT = int(os.environ.get("PORT", "10000"))
BOT_VERSION = "1.0.0"
START_TIME = time.time()
