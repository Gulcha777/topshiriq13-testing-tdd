"""Vazifa 3: rejalashtirilgan vazifa va eski fayllarni tozalash."""
import asyncio
import os
import time
from datetime import datetime, time as dtime

from app.cleanup import cleanup_old_files
from app.scheduler import Scheduler, next_daily

DAY = 86400


def make_files(d, ages):
    d.mkdir(parents=True, exist_ok=True)
    now = time.time()
    for name, days in ages.items():
        p = d / name
        p.write_text("x")
        os.utime(p, (now - days * DAY, now - days * DAY))


def test_cleanup_removes_only_old_files(tmp_path):
    make_files(tmp_path, {"eski.txt": 10, "chegara.txt": 8, "yangi.txt": 1, "bugun.txt": 0})
    assert cleanup_old_files(tmp_path, 7) == ["chegara.txt", "eski.txt"]
    assert sorted(p.name for p in tmp_path.iterdir()) == ["bugun.txt", "yangi.txt"]


def test_cleanup_keeps_exactly_seven_days_boundary(tmp_path):
    make_files(tmp_path, {"a.txt": 6.9, "b.txt": 7.1})
    assert cleanup_old_files(tmp_path, 7) == ["b.txt"]


def test_cleanup_ignores_directories_and_symlinks(tmp_path):
    outside = tmp_path / "outside.txt"
    outside.write_text("muhim")
    os.utime(outside, (0, 0))
    up = tmp_path / "uploads"
    make_files(up, {"eski.txt": 30})
    (up / "papka").mkdir()
    os.utime(up / "papka", (0, 0))
    (up / "havola").symlink_to(outside)
    assert cleanup_old_files(up, 7) == ["eski.txt"]
    assert outside.exists() and (up / "papka").is_dir() and (up / "havola").is_symlink()


def test_cleanup_missing_directory_is_noop(tmp_path):
    assert cleanup_old_files(tmp_path / "yoq", 7) == []


def test_next_daily_before_at_after_and_equal():
    at = dtime(3, 0)
    assert next_daily(datetime(2026, 12, 1, 1, 0), at) == datetime(2026, 12, 1, 3, 0)
    assert next_daily(datetime(2026, 12, 1, 3, 0, 1), at) == datetime(2026, 12, 2, 3, 0)
    assert next_daily(datetime(2026, 12, 1, 3, 0, 0), at) == datetime(2026, 12, 2, 3, 0)
    assert next_daily(datetime(2026, 12, 31, 23, 59), at) == datetime(2027, 1, 1, 3, 0)


def test_interval_job_runs_repeatedly_and_stops():
    async def go():
        s = Scheduler()
        s.add_interval("tick", lambda: 1, 0.05)
        s.start()
        await asyncio.sleep(0.32)
        await s.stop()
        runs = s.jobs["tick"].runs
        await asyncio.sleep(0.15)
        return runs, s.jobs["tick"].runs
    runs, after = asyncio.run(go())
    assert 4 <= runs <= 7 and after == runs   # to'xtagach ishlamaydi


def test_failing_job_is_recorded_and_scheduler_survives():
    state = {"n": 0}

    def flaky():
        state["n"] += 1
        if state["n"] == 1:
            raise RuntimeError("disk to'la")
        return ["ok"]

    async def go():
        s = Scheduler()
        s.add_interval("flaky", flaky, 0.05)
        s.start()
        await asyncio.sleep(0.3)
        await s.stop()
        return s.jobs["flaky"]
    job = asyncio.run(go())
    assert job.runs >= 3 and job.last_error is None and job.last_result == ["ok"]


def test_blocking_job_does_not_freeze_event_loop():
    async def go():
        s = Scheduler()
        s.add_interval("slow", lambda: time.sleep(0.3), 10)
        ticks = 0

        async def beat():
            nonlocal ticks
            while True:
                ticks += 1
                await asyncio.sleep(0.01)
        b = asyncio.create_task(beat())
        await s.run_job("slow")
        b.cancel()
        return ticks
    assert asyncio.run(go()) >= 15   # vazifa oqimda ishlaganida loop band bo'lmadi


def test_scheduled_cleanup_endpoints(client, settings):
    make_files(settings.uploads_dir, {"eski.pdf": 20, "yangi.pdf": 1})
    jobs = client.get("/api/v1/scheduler/jobs").json()
    assert jobs[0]["name"] == "cleanup-old-files" and jobs[0]["schedule"] == "har kuni 03:00" and jobs[0]["runs"] == 0
    r = client.post("/api/v1/scheduler/jobs/cleanup-old-files/run")
    assert r.status_code == 200 and r.json()["last_result"] == ["eski.pdf"] and r.json()["runs"] == 1
    assert [p.name for p in settings.uploads_dir.iterdir()] == ["yangi.pdf"]
    assert client.post("/api/v1/scheduler/jobs/yoq/run").status_code == 404


def test_dashboard_endpoint_and_validation(client):
    par = client.get("/api/v1/dashboard").json()
    seq = client.get("/api/v1/dashboard", params={"mode": "sequential"}).json()
    assert par["mode"] == "async-parallel" and len(par["results"]) == 5 and par["elapsed_ms"] < seq["elapsed_ms"] / 2
    part = client.get("/api/v1/dashboard", params={"fail": "news"}).json()
    assert part["errors"] == {"news": "HTTP 503"} and len(part["results"]) == 4
    assert client.get("/api/v1/dashboard", params={"mode": "x"}).status_code == 400
    assert client.get("/api/v1/dashboard", params={"fail": "nope"}).status_code == 400
    assert client.get("/openapi.json").status_code == 200 and "422" not in str(client.get("/openapi.json").json()["paths"])
