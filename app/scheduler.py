"""Oddiy asyncio rejalashtiruvchi: har kuni belgilangan vaqtda yoki har N soniyada vazifa bajaradi."""
from __future__ import annotations

import asyncio
import logging
from dataclasses import dataclass
from datetime import datetime, time, timedelta
from typing import Any, Callable

log = logging.getLogger("app.scheduler")


@dataclass
class Job:
    name: str
    func: Callable[[], Any]
    daily_at: time | None = None
    every: float | None = None
    runs: int = 0
    last_run: datetime | None = None
    last_result: Any = None
    last_error: str | None = None


def next_daily(now: datetime, at: time) -> datetime:
    """Keyingi `at` vaqti (aynan hozir bo'lsa ham, ertangisi: bir vaqtda ikki marta ishga tushmasligi uchun)."""
    candidate = now.replace(hour=at.hour, minute=at.minute, second=at.second, microsecond=0)
    return candidate if candidate > now else candidate + timedelta(days=1)


class Scheduler:
    def __init__(self, clock: Callable[[], datetime] = datetime.now) -> None:
        self.clock = clock
        self.jobs: dict[str, Job] = {}
        self._tasks: list[asyncio.Task] = []

    def add_daily(self, name: str, func: Callable[[], Any], at: time) -> None:
        self.jobs[name] = Job(name, func, daily_at=at)

    def add_interval(self, name: str, func: Callable[[], Any], seconds: float) -> None:
        self.jobs[name] = Job(name, func, every=seconds)

    def next_run(self, job: Job) -> datetime | None:
        if job.daily_at:
            return next_daily(self.clock(), job.daily_at)
        if job.every is not None:
            return (job.last_run or self.clock()) + timedelta(seconds=job.every)
        return None

    async def run_job(self, name: str) -> Any:
        """Vazifani bajaradi. Funksiya oqimda (thread) ishlaydi, shuning uchun fayl operatsiyalari event loop'ni bloklamaydi.
        Xato butun rejalashtiruvchini to'xtatmaydi: yozib qo'yiladi."""
        job = self.jobs[name]
        log.info("JOB %s boshlandi", name)
        try:
            job.last_result = await asyncio.to_thread(job.func)
            job.last_error = None
        except Exception as exc:
            job.last_result = None
            job.last_error = f"{type(exc).__name__}: {exc}"
            log.exception("JOB %s xato bilan tugadi", name)
        job.runs += 1
        job.last_run = self.clock()
        log.info("JOB %s tugadi: %s", name, job.last_result if job.last_error is None else job.last_error)
        return job.last_result

    async def _loop(self, job: Job) -> None:
        while True:
            if job.daily_at:
                target = next_daily(self.clock(), job.daily_at)
                await asyncio.sleep(max((target - self.clock()).total_seconds(), 0))
                if self.clock() < target:   # erta uyg'onsa, qayta kutamiz
                    continue
            else:
                await asyncio.sleep(job.every or 1)
            await self.run_job(job.name)

    def start(self) -> None:
        self._tasks = [asyncio.create_task(self._loop(j)) for j in self.jobs.values()]

    async def stop(self) -> None:
        for t in self._tasks:
            t.cancel()
        await asyncio.gather(*self._tasks, return_exceptions=True)
        self._tasks = []
