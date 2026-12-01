"""Vazifa 2: endpoint darhol javob qaytaradi, email fonda yuboriladi."""
import time

from tests.conftest import ORDER, wait_until


def test_endpoint_responds_before_background_email_finishes(live_server):
    """Haqiqiy server: email 0.8s kutadi, lekin javob undan ancha oldin keladi."""
    t0 = time.perf_counter()
    r = live_server.post("/orders", json=ORDER)
    elapsed = time.perf_counter() - t0
    assert r.status_code == 202
    assert elapsed < 0.4, f"javob kechikdi: {elapsed:.2f}s"
    # Javob kelgan paytda email hali yuborilmagan
    assert live_server.get("/emails").json()[0]["status"] == "queued"
    assert r.json()["email_status"] == "queued"
    # Fonda yuboriladi
    wait_until(lambda: live_server.get("/emails").json()[0]["status"] == "sent", timeout=3)
    email = live_server.get("/emails").json()[0]
    assert email["sent_at"] > email["queued_at"]
    assert live_server.get("/orders/1").json()["email_status"] == "sent"


def test_background_email_does_not_block_other_requests(live_server):
    live_server.post("/orders", json=ORDER)
    t0 = time.perf_counter()
    assert live_server.get("/emails").status_code == 200   # fon vazifasi davomida server band emas
    assert time.perf_counter() - t0 < 0.3


def test_each_order_gets_its_own_email(client):
    for _ in range(3):
        assert client.post("/api/v1/orders", json=ORDER).status_code == 202
    wait_until(lambda: all(e["status"] == "sent" for e in client.get("/api/v1/emails").json())
               and len(client.get("/api/v1/emails").json()) == 3)
    assert {e["to"] for e in client.get("/api/v1/emails").json()} == {"gulruh@example.com"}
