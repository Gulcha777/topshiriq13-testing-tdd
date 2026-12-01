"""Eski fayllarni tozalash (rejalashtirilgan vazifa)."""
from __future__ import annotations

import logging
import os
import time
from pathlib import Path

log = logging.getLogger("app.cleanup")


def cleanup_old_files(directory: Path, max_age_days: int, now: float | None = None) -> list[str]:
    """`directory` ichidagi (ichki papkalarsiz) `max_age_days` kundan eski oddiy fayllarni o'chiradi.

    Simvolik havolalar va papkalarga tegilmaydi (papkadan tashqariga chiqib ketmaslik uchun).
    """
    directory = Path(directory)
    if not directory.is_dir():
        return []
    limit = (now if now is not None else time.time()) - max_age_days * 86400
    removed: list[str] = []
    with os.scandir(directory) as it:
        for entry in it:
            if entry.is_symlink() or not entry.is_file(follow_symlinks=False):
                continue
            if entry.stat(follow_symlinks=False).st_mtime < limit:
                os.remove(entry.path)
                removed.append(entry.name)
                log.info("O'chirildi: %s", entry.name)
    return sorted(removed)
