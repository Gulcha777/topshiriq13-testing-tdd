"""5 ta tashqi API'ga so'rov: ketma-ket (sinxron), ketma-ket (async) va parallel (asyncio.gather)."""
from __future__ import annotations

import asyncio
import time
from dataclasses import dataclass, field

import httpx

from app.mock_api import APIS

TIMEOUT = httpx.Timeout(5.0)


@dataclass
class FetchReport:
    mode: str
    elapsed: float
    results: dict[str, dict] = field(default_factory=dict)
    errors: dict[str, str] = field(default_factory=dict)


def _params(name: str, fail: set[str]) -> dict[str, int]:
    return {"fail": 1} if name in fail else {}


async def _fetch_one(client: httpx.AsyncClient, name: str, fail: set[str]) -> dict:
    r = await client.get(APIS[name][0], params=_params(name, fail))
    r.raise_for_status()
    return r.json()


def _collect(mode: str, started: float, names: list[str], outcomes: list) -> FetchReport:
    report = FetchReport(mode=mode, elapsed=time.perf_counter() - started)
    for name, out in zip(names, outcomes):
        if isinstance(out, Exception):
            report.errors[name] = (f"HTTP {out.response.status_code}" if isinstance(out, httpx.HTTPStatusError)
                                   else f"{type(out).__name__}: {out}")
        else:
            report.results[name] = out
    return report


def fetch_sync_sequential(base_url: str, fail: set[str] | None = None, transport=None) -> FetchReport:
    """Oddiy bloklanadigan variant: har so'rov oldingisi tugagach boshlanadi."""
    fail = fail or set()
    names = list(APIS)
    started = time.perf_counter()
    outcomes: list = []
    with httpx.Client(base_url=base_url, timeout=TIMEOUT, transport=transport) as client:
        for name in names:
            try:
                r = client.get(APIS[name][0], params=_params(name, fail))
                r.raise_for_status()
                outcomes.append(r.json())
            except httpx.HTTPError as exc:
                outcomes.append(exc)
    return _collect("sync-sequential", started, names, outcomes)


async def fetch_async_sequential(client: httpx.AsyncClient, fail: set[str] | None = None) -> FetchReport:
    """async/await, lekin ketma-ket: har biri await qilinadi, parallellik yo'q."""
    fail = fail or set()
    names = list(APIS)
    started = time.perf_counter()
    outcomes: list = []
    for name in names:
        try:
            outcomes.append(await _fetch_one(client, name, fail))
        except httpx.HTTPError as exc:
            outcomes.append(exc)
    return _collect("async-sequential", started, names, outcomes)


async def fetch_async_parallel(client: httpx.AsyncClient, fail: set[str] | None = None) -> FetchReport:
    """Hammasi bir vaqtda: umumiy vaqt eng sekin so'rov vaqtiga teng. return_exceptions=True: bittasi xato bersa, qolganlari yo'qolmaydi."""
    fail = fail or set()
    names = list(APIS)
    started = time.perf_counter()
    outcomes = await asyncio.gather(*(_fetch_one(client, n, fail) for n in names), return_exceptions=True)
    return _collect("async-parallel", started, names, [o if isinstance(o, Exception) else o for o in outcomes])
