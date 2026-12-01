"""Sozlamalar .env dan o'qiladi."""
from __future__ import annotations

import os
from dataclasses import dataclass
from datetime import time
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")


@dataclass(frozen=True)
class Settings:
    email_delay: float = 2.0
    uploads_dir: Path = BASE_DIR / "uploads"
    retention_days: int = 7
    cleanup_at: time = time(3, 0)
    mock_scale: float = 1.0


def get_settings() -> Settings:
    hh, mm = (os.getenv("CLEANUP_AT", "03:00")).split(":")
    uploads = Path(os.getenv("UPLOADS_DIR", "uploads"))
    return Settings(
        email_delay=float(os.getenv("EMAIL_DELAY", "2.0")),
        uploads_dir=uploads if uploads.is_absolute() else BASE_DIR / uploads,
        retention_days=int(os.getenv("RETENTION_DAYS", "7")),
        cleanup_at=time(int(hh), int(mm)),
        mock_scale=float(os.getenv("MOCK_SCALE", "1.0")),
    )
