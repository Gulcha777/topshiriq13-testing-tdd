"""Parallel so'rovlar paneli (dashboard) va rejalashtirilgan vazifalar."""
from __future__ import annotations

from typing import Annotated, Literal

import httpx
from fastapi import APIRouter, Query, Request

from app import fetcher
from app.errors import ApiError
from app.mock_api import APIS
from app.scheduler import Job, Scheduler
from app.schemas import DashboardRead, ErrorResponse, JobRead

router = APIRouter()
R400 = {"model": ErrorResponse, "description": "Validatsiya xatosi"}
R404 = {"model": ErrorResponse, "description": "Topilmadi"}


@router.get("/dashboard", response_model=DashboardRead, tags=["Async I/O"], responses={400: R400},
            summary="5 ta tashqi API: parallel yoki ketma-ket")
async def dashboard(
    request: Request,
    mode: Annotated[Literal["parallel", "sequential"], Query(description="parallel = asyncio.gather")] = "parallel",
    fail: Annotated[str | None, Query(description="Xato qaytarishi kerak API'lar (vergul bilan): news,rates")] = None,
):
    """Beshta tashqi API'dan ma'lumot yig'adi. Biri ishlamasa ham qolganlari qaytadi (`errors` maydonida sabab)."""
    names = {n.strip() for n in fail.split(",") if n.strip()} if fail else set()
    bad = names - set(APIS)
    if bad:
        raise ApiError(400, "Kiritilgan ma'lumotlar noto'g'ri",
                       [{"field": "fail", "message": f"Noma'lum API: {', '.join(sorted(bad))}", "in": "query"}])
    transport = httpx.ASGITransport(app=request.app.state.mock_app)
    async with httpx.AsyncClient(transport=transport, base_url="http://mock", timeout=fetcher.TIMEOUT) as client:
        run = fetcher.fetch_async_parallel if mode == "parallel" else fetcher.fetch_async_sequential
        report = await run(client, names)
    return DashboardRead(mode=report.mode, elapsed_ms=round(report.elapsed * 1000), results=report.results,
                         errors=report.errors)


def _job_read(s: Scheduler, j: Job) -> JobRead:
    sched = f"har kuni {j.daily_at:%H:%M}" if j.daily_at else f"har {j.every} soniyada"
    return JobRead(name=j.name, schedule=sched, next_run=s.next_run(j), runs=j.runs, last_run=j.last_run,
                   last_result=j.last_result, last_error=j.last_error)


@router.get("/scheduler/jobs", response_model=list[JobRead], tags=["Scheduler"], summary="Rejalashtirilgan vazifalar")
def jobs(request: Request):
    s: Scheduler = request.app.state.scheduler
    return [_job_read(s, j) for j in s.jobs.values()]


@router.post("/scheduler/jobs/{name}/run", response_model=JobRead, tags=["Scheduler"], responses={404: R404},
             summary="Vazifani hoziroq ishga tushirish")
async def run_job(name: str, request: Request):
    s: Scheduler = request.app.state.scheduler
    if name not in s.jobs:
        raise ApiError(404, f"'{name}' nomli vazifa topilmadi")
    await s.run_job(name)
    return _job_read(s, s.jobs[name])
