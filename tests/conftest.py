from __future__ import annotations

import socket
import threading
import time

import httpx
import pytest
import uvicorn
from fastapi.testclient import TestClient

from app.config import Settings
from app.main import create_app


def wait_until(fn, timeout: float = 3.0, step: float = 0.02):
    """fn() rost qiymat qaytarguncha kutadi (fon ishlari uchun)."""
    end = time.time() + timeout
    while time.time() < end:
        value = fn()
        if value:
            return value
        time.sleep(step)
    raise AssertionError("Kutilgan holat vaqtida yuz bermadi")


@pytest.fixture()
def settings(tmp_path):
    return Settings(email_delay=0.05, uploads_dir=tmp_path / "uploads", retention_days=7, mock_scale=0.2)


@pytest.fixture()
def client(settings):
    with TestClient(create_app(settings)) as c:
        yield c


@pytest.fixture()
def live_server(tmp_path):
    """Haqiqiy uvicorn server (alohida oqimda): javob yuborilgandan keyin fon vazifasi davom etishini o'lchash uchun."""
    s = Settings(email_delay=0.8, uploads_dir=tmp_path / "uploads", mock_scale=0.2)
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    server = uvicorn.Server(uvicorn.Config(create_app(s), host="127.0.0.1", port=port, log_level="warning"))
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    wait_until(lambda: server.started, timeout=10)
    with httpx.Client(base_url=f"http://127.0.0.1:{port}/api/v1", timeout=10) as c:
        yield c
    server.should_exit = True
    thread.join(timeout=5)


ORDER = {"customer_email": "gulruh@example.com", "items": [{"sku": "BOOK-1", "qty": 2}, {"sku": "PEN-2", "qty": 3}]}
