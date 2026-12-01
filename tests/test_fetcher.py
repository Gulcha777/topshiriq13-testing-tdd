"""Vazifa 1: ketma-ket va parallel so'rovlar vaqtini solishtirish."""
import asyncio

import httpx

from app.fetcher import fetch_async_parallel, fetch_async_sequential, fetch_sync_sequential
from app.mock_api import APIS, create_mock_app

SCALE = 0.2
TOTAL = sum(d for _, d, _ in APIS.values()) * SCALE      # ketma-ket kutiladigan vaqt
SLOWEST = max(d for _, d, _ in APIS.values()) * SCALE    # parallel kutiladigan vaqt


def run(fn, **kw):
    async def go():
        transport = httpx.ASGITransport(app=create_mock_app(SCALE))
        async with httpx.AsyncClient(transport=transport, base_url="http://mock") as c:
            return await fn(c, **kw)
    return asyncio.run(go())


def test_parallel_takes_about_slowest_request():
    r = run(fetch_async_parallel)
    assert len(r.results) == 5 and not r.errors
    assert SLOWEST <= r.elapsed < SLOWEST + 0.25


def test_sequential_takes_sum_of_all():
    r = run(fetch_async_sequential)
    assert len(r.results) == 5
    assert r.elapsed >= TOTAL * 0.95


def test_parallel_is_much_faster_than_sequential():
    seq, par = run(fetch_async_sequential), run(fetch_async_parallel)
    assert par.elapsed < seq.elapsed / 2
    assert par.results == seq.results  # natija bir xil, faqat vaqt farq qiladi


def test_async_sequential_is_not_faster_than_sync_sequential():
    """async/await o'zi tezlashtirmaydi: parallellik gather/create_task dan keladi."""
    sync = fetch_sync_sequential("http://mock", transport=httpx.WSGITransport(app=_wsgi()))
    seq = run(fetch_async_sequential)
    assert abs(sync.elapsed - seq.elapsed) < 0.4


def _wsgi():
    """Sinxron mijoz uchun oddiy WSGI mock (asosiy kechikishlar bilan)."""
    import time

    def app(environ, start_response):
        path = environ["PATH_INFO"]
        for name, (p, delay, payload) in APIS.items():
            if p == path:
                time.sleep(delay * SCALE)
                body = ('{"source": "%s"}' % name).encode()
                start_response("200 OK", [("Content-Type", "application/json")])
                return [body]
        start_response("404 Not Found", [])
        return [b""]
    return app


def test_partial_failure_keeps_other_results():
    r = run(fetch_async_parallel, fail={"news", "rates"})
    assert set(r.errors) == {"news", "rates"} and set(r.results) == {"users", "weather", "quotes"}
    assert r.errors["news"] == "HTTP 503"
    assert r.elapsed < SLOWEST + 0.25  # xato umumiy vaqtni oshirmaydi
