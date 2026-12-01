"""Hujjatlash uchun: butun tizimni haqiqiy serverda ishga tushirib, vaqt belgili loglar bilan ko'rsatadi.

Ishga tushirish:  python -m app.demo
"""
from __future__ import annotations

import logging
import os
import socket
import tempfile
import threading
import time
from pathlib import Path

import httpx
import uvicorn

from app.config import Settings
from app.main import create_app

T0 = time.perf_counter()


class RelTime(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        return f"[t={time.perf_counter() - T0:5.2f}s] {record.name:<14} {record.getMessage()}"


def say(msg: str) -> None:
    print(f"[t={time.perf_counter() - T0:5.2f}s] >>> {msg}")


def main() -> None:
    h = logging.StreamHandler()
    h.setFormatter(RelTime())
    root = logging.getLogger("app")
    root.setLevel(logging.INFO)
    root.addHandler(h)

    uploads = Path(tempfile.mkdtemp()) / "uploads"
    uploads.mkdir()
    now = time.time()
    for name, days in {"hisobot_eski.pdf": 30, "rasm_eski.png": 12, "nusxa_yangi.docx": 2, "bugun.txt": 0}.items():
        (uploads / name).write_text("x")
        os.utime(uploads / name, (now - days * 86400, now - days * 86400))

    app = create_app(Settings(email_delay=2.0, uploads_dir=uploads, retention_days=7, mock_scale=1.0))
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port, log_level="error"))
    threading.Thread(target=server.run, daemon=True).start()
    while not server.started:
        time.sleep(0.02)
    c = httpx.Client(base_url=f"http://127.0.0.1:{port}/api/v1", timeout=10)

    say("1-qism. Fon vazifasi (BackgroundTasks): email yuborish 2 soniya davom etadi")
    t = time.perf_counter()
    r = c.post("/orders", json={"customer_email": "gulruh@example.com",
                                "items": [{"sku": "BOOK-1", "qty": 2}, {"sku": "PEN-2", "qty": 3}]})
    say(f"POST /orders -> {r.status_code} {r.reason_phrase} ({(time.perf_counter() - t) * 1000:.0f} ms), email_status={r.json()['email_status']}")
    say(f"GET /emails darhol -> status={c.get('/emails').json()[0]['status']}")
    time.sleep(2.3)
    say(f"GET /emails 2.3 s dan keyin -> status={c.get('/emails').json()[0]['status']}")
    o = c.get("/orders/1").json()
    say(f"GET /orders/1 -> status={o['status']}, ombor={o['inventory_status']}, hisob-faktura={o['invoice_number']}")

    say("2-qism. Hodisalar zanjiri: tovar yetarli emas -> dead-letter; vaqtinchalik xato -> qayta urinish")
    c.post("/orders", json={"customer_email": "a@example.com", "items": [{"sku": "NOTE-3", "qty": 1}]})
    app.state.store.invoice_failures = 2
    c.post("/orders", json={"customer_email": "b@example.com", "items": [{"sku": "BOOK-2", "qty": 1}]})
    time.sleep(2.4)
    st = c.get("/events/stats").json()
    say(f"events/stats: published={st['published']}, processed={st['processed']}, retried={st['retried']}, dead_letters={len(st['dead_letters'])}")
    for d in st["dead_letters"]:
        say(f"  dead-letter: {d['consumer']} - {d['reason']}")

    say("3-qism. Rejalashtirilgan vazifa: eski fayllarni tozalash")
    say("Papkada: " + ", ".join(sorted(p.name for p in uploads.iterdir())))
    j = c.get("/scheduler/jobs").json()[0]
    say(f"Jadval: {j['name']} - {j['schedule']}, keyingi ishga tushish: {j['next_run']}")
    j = c.post("/scheduler/jobs/cleanup-old-files/run").json()
    say(f"Vazifa bajarildi, o'chirilgan: {j['last_result']}")
    say("Papkada: " + ", ".join(sorted(p.name for p in uploads.iterdir())))

    say("4-qism. Dashboard: 5 ta API (parallel va ketma-ket)")
    for mode in ("parallel", "sequential"):
        d = c.get("/dashboard", params={"mode": mode}).json()
        say(f"mode={mode:<10} elapsed={d['elapsed_ms']} ms, natijalar={len(d['results'])}")
    d = c.get("/dashboard", params={"fail": "news"}).json()
    say(f"news ishlamasa: natijalar={sorted(d['results'])}, xatolar={d['errors']}")
    server.should_exit = True


if __name__ == "__main__":
    main()
