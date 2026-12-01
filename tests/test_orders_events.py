"""Hodisalarga asoslangan oqim: buyurtma -> OrderCreated -> ombor va hisob-faktura."""
import asyncio

import pytest

from app.events import Event, EventBus, PermanentError
from tests.conftest import ORDER, wait_until

B = "/api/v1"


def done(client, oid):
    o = client.get(f"{B}/orders/{oid}").json()
    return o if o["status"] != "processing" and o["email_status"] == "sent" else None


def test_order_flow_completes_via_events(client):
    r = client.post(f"{B}/orders", json=ORDER)
    assert r.status_code == 202 and r.headers["location"].endswith(f"{B}/orders/1")
    assert r.json()["total"] == 59000 * 2 + 3500 * 3
    o = wait_until(lambda: done(client, 1))
    assert o["status"] == "completed" and o["inventory_status"] == "reserved" and o["invoice_number"] == "INV-000001"
    assert client.get(f"{B}/stock").json()["BOOK-1"] == 8 and client.get(f"{B}/stock").json()["PEN-2"] == 97
    stats = client.get(f"{B}/events/stats").json()
    assert stats["published"] == 2 and stats["processed"] == 2   # OrderCreated + StockReserved and stats["dead_letters"] == []


def test_out_of_stock_goes_to_dead_letter_without_retries(client):
    r = client.post(f"{B}/orders", json={"customer_email": "a@example.com", "items": [{"sku": "NOTE-3", "qty": 1}]})
    assert r.status_code == 202
    o = wait_until(lambda: done(client, 1))
    assert o["status"] == "rejected" and o["inventory_status"] == "failed"
    stats = client.get(f"{B}/events/stats").json()
    assert stats["retried"] == 0
    assert stats["dead_letters"][0]["consumer"] == "inventory" and "omborda yetarli emas" in stats["dead_letters"][0]["reason"]
    assert client.get(f"{B}/stock").json()["NOTE-3"] == 0   # zaxira o'zgarmadi
    assert o["invoice_number"] is None                       # rad etilgan buyurtmaga hisob-faktura yozilmaydi


def test_transient_invoice_failure_is_retried_then_succeeds(client):
    client.app.state.store.invoice_failures = 2
    client.post(f"{B}/orders", json=ORDER)
    o = wait_until(lambda: done(client, 1))
    assert o["invoice_number"] == "INV-000001"
    assert client.get(f"{B}/events/stats").json()["retried"] == 2


@pytest.mark.parametrize("body", [
    {}, {"customer_email": "x", "items": [{"sku": "BOOK-1", "qty": 1}]},
    {"customer_email": "a@example.com", "items": []},
    {"customer_email": "a@example.com", "items": [{"sku": "book-1", "qty": 1}]},
    {"customer_email": "a@example.com", "items": [{"sku": "BOOK-1", "qty": 0}]},
    {"customer_email": "a@example.com", "items": [{"sku": "BOOK-1", "qty": 101}]},
    {"customer_email": "a@example.com", "items": [{"sku": "NOPE-9", "qty": 1}]},
    {"customer_email": "a@example.com", "items": [{"sku": "BOOK-1", "qty": 1}], "vip": True},
])
def test_invalid_order_400_and_nothing_published(client, body):
    r = client.post(f"{B}/orders", json=body)
    assert r.status_code == 400 and r.json()["status"] == 400
    assert client.get(f"{B}/events/stats").json()["published"] == 0
    assert client.get(f"{B}/emails").json() == []


def test_unknown_order_404_and_bad_id_400(client):
    assert client.get(f"{B}/orders/99").status_code == 404
    assert client.get(f"{B}/orders/abc").status_code == 400


# --- EventBus birlik testlari ---

def run_bus(coro_fn, **kw):
    async def go():
        bus = EventBus(retry_delay=0.01, **kw)
        await bus.start()
        try:
            return await coro_fn(bus)
        finally:
            await bus.stop()
    return asyncio.run(go())


def test_fan_out_to_all_subscribers():
    seen = []

    async def scenario(bus):
        async def a(e): seen.append(("a", e.id))
        async def b(e): seen.append(("b", e.id))
        bus.subscribe("X", "a", a)
        bus.subscribe("X", "b", b)
        await bus.publish(Event("X", {}))
        await bus.drain()
    run_bus(scenario)
    assert sorted(c for c, _ in seen) == ["a", "b"]


def test_retry_with_backoff_then_dead_letter():
    calls = []

    async def scenario(bus):
        async def flaky(e):
            calls.append(1)
            raise ConnectionError("tarmoq")
        bus.subscribe("X", "flaky", flaky)
        await bus.publish(Event("X", {}))
        await bus.drain()
        return bus
    bus = run_bus(scenario, max_attempts=3)
    assert len(calls) == 3 and bus.retried == 2
    assert bus.dead_letters[0].attempts == 3 and "ConnectionError" in bus.dead_letters[0].reason


def test_permanent_error_not_retried():
    calls = []

    async def scenario(bus):
        async def bad(e):
            calls.append(1)
            raise PermanentError("yaroqsiz")
        bus.subscribe("X", "bad", bad)
        await bus.publish(Event("X", {}))
        await bus.drain()
        return bus
    bus = run_bus(scenario)
    assert len(calls) == 1 and len(bus.dead_letters) == 1


def test_idempotent_consumer_ignores_redelivery():
    calls = []

    async def scenario(bus):
        async def h(e): calls.append(e.id)
        bus.subscribe("X", "h", h)
        ev = Event("X", {})
        await bus.publish(ev)
        await bus.publish(ev)   # xuddi shu hodisa qayta yetkazildi (at-least-once)
        await bus.drain()
        return bus
    bus = run_bus(scenario)
    assert len(calls) == 1 and bus.processed == 1


def test_producer_does_not_wait_for_slow_consumer():
    import time

    async def scenario(bus):
        async def slow(e): await asyncio.sleep(0.3)
        bus.subscribe("X", "slow", slow)
        t0 = time.perf_counter()
        await bus.publish(Event("X", {}))
        publish_time = time.perf_counter() - t0
        await bus.drain()
        return publish_time
    assert run_bus(scenario) < 0.05
