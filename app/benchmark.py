"""Vazifa 1: 5 ta API'ga so'rov vaqtini solishtirish (haqiqiy HTTP, mahalliy simulyator serverga).

Ishga tushirish:  python -m app.benchmark
"""
from __future__ import annotations

import asyncio
import socket
import threading
import time
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor

import httpx
import uvicorn

from app.fetcher import FetchReport, fetch_async_parallel, fetch_async_sequential, fetch_sync_sequential
from app.mock_api import APIS, create_mock_app


def start_server() -> tuple[uvicorn.Server, str]:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    server = uvicorn.Server(uvicorn.Config(create_mock_app(), host="127.0.0.1", port=port, log_level="error"))
    threading.Thread(target=server.run, daemon=True).start()
    while not server.started:
        time.sleep(0.02)
    return server, f"http://127.0.0.1:{port}"


async def run_async(base: str) -> list[FetchReport]:
    async with httpx.AsyncClient(base_url=base, timeout=5) as c:
        await fetch_async_parallel(c)                      # isitish (ulanishlarni ochish)
        return [await fetch_async_sequential(c), await fetch_async_parallel(c)]


def cpu_task(n: int) -> int:
    return sum(i * i for i in range(n))


def cpu_bound_demo() -> None:
    n, jobs = 3_000_000, 4
    t = time.perf_counter(); [cpu_task(n) for _ in range(jobs)]; seq = time.perf_counter() - t
    t = time.perf_counter()
    with ThreadPoolExecutor(jobs) as ex:
        list(ex.map(cpu_task, [n] * jobs))
    thr = time.perf_counter() - t
    t = time.perf_counter()
    with ProcessPoolExecutor(jobs) as ex:
        list(ex.map(cpu_task, [n] * jobs))
    proc = time.perf_counter() - t
    print(f"\nCPU-bound ({jobs} ta hisoblash vazifasi):")
    print(f"  ketma-ket          : {seq:6.2f} s")
    print(f"  ThreadPool (GIL)   : {thr:6.2f} s   <- tezlashmaydi")
    print(f"  ProcessPool        : {proc:6.2f} s   <- yadrolar bo'yicha taqsimlanadi")


def main() -> None:
    server, base = start_server()
    total = sum(d for _, d, _ in APIS.values())
    print(f"5 ta API, kutilgan kechikishlar: " + ", ".join(f"{n}={d}s" for n, (_, d, _) in APIS.items()))
    print(f"Ketma-ket nazariy vaqt = {total:.1f} s, parallel nazariy vaqt = {max(d for _, d, _ in APIS.values()):.1f} s\n")
    reports = [fetch_sync_sequential(base)] + asyncio.run(run_async(base))
    base_time = reports[0].elapsed
    print(f"{'Variant':<28}{'Vaqt (s)':>10}{'Tezlanish':>12}")
    for r in reports:
        print(f"{r.mode:<28}{r.elapsed:>10.2f}{base_time / r.elapsed:>11.1f}x")
        assert len(r.results) == 5 and not r.errors
    cpu_bound_demo()
    server.should_exit = True


if __name__ == "__main__":
    main()
