"""Nazariya 1: bloklanmaydigan va bloklanadigan kod event loop'ga qanday ta'sir qiladi."""
import asyncio
import time


async def heartbeat(ticks: list[float], stop: asyncio.Event):
    while not stop.is_set():
        ticks.append(time.perf_counter())
        await asyncio.sleep(0.01)


async def measure(work) -> int:
    ticks: list[float] = []
    stop = asyncio.Event()
    hb = asyncio.create_task(heartbeat(ticks, stop))
    await asyncio.sleep(0)
    await work()
    stop.set()
    await hb
    return len(ticks)


def test_non_blocking_sleep_lets_loop_run():
    n = asyncio.run(measure(lambda: asyncio.sleep(0.3)))
    assert n >= 15   # 0.3s ichida ~30 marta uradi


def test_blocking_sleep_freezes_the_loop():
    async def blocking():
        time.sleep(0.3)   # NOTO'G'RI: event loop'ni to'xtatadi
    n = asyncio.run(measure(blocking))
    assert n <= 3


def test_to_thread_keeps_loop_free_for_blocking_calls():
    async def offloaded():
        await asyncio.to_thread(time.sleep, 0.3)
    n = asyncio.run(measure(offloaded))
    assert n >= 15


def test_gather_runs_coroutines_concurrently():
    async def go():
        start = time.perf_counter()
        await asyncio.gather(*(asyncio.sleep(0.2) for _ in range(10)))
        return time.perf_counter() - start
    assert asyncio.run(go()) < 0.4   # 10 x 0.2s = 2s emas, ~0.2s
