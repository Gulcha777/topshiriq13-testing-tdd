"""FastAPI ilovasi: async I/O, fon vazifalari, rejalashtiruvchi va hodisalarga asoslangan arxitektura."""
from __future__ import annotations

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.openapi.utils import get_openapi

from app.cleanup import cleanup_old_files
from app.config import Settings, get_settings
from app.emailer import Outbox
from app.errors import register_error_handlers
from app.events import EventBus
from app.handlers import Store, make_handlers
from app.mock_api import create_mock_app
from app.routers import ops, orders
from app.scheduler import Scheduler

log = logging.getLogger("app")

DESCRIPTION = """
**Topshiriq №12.** Asinxron dasturlash va fon vazifalari.

* `GET /api/v1/dashboard` - 5 ta tashqi API'ga parallel (`asyncio.gather`) yoki ketma-ket so'rov
* `POST /api/v1/orders` - darhol **202**; email `BackgroundTasks` orqali fonda yuboriladi
* `OrderCreated` -> ombor -> `StockReserved` -> hisob-faktura (producer, broker, consumer)
* Scheduler: har kuni eski fayllarni tozalash (`/api/v1/scheduler/jobs`)
"""


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or get_settings()
    store = Store()
    bus = EventBus()
    reserve, invoice = make_handlers(store, bus)
    bus.subscribe("OrderCreated", "inventory", reserve)
    bus.subscribe("StockReserved", "invoice", invoice)

    scheduler = Scheduler()
    scheduler.add_daily("cleanup-old-files",
                        lambda: cleanup_old_files(settings.uploads_dir, settings.retention_days), settings.cleanup_at)

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        settings.uploads_dir.mkdir(parents=True, exist_ok=True)
        await bus.start()
        scheduler.start()
        log.info("Ilova ishga tushdi: %d ta consumer, %d ta rejalashtirilgan vazifa",
                 sum(len(v) for v in bus._subs.values()), len(scheduler.jobs))
        yield
        await scheduler.stop()
        await bus.stop()

    app = FastAPI(title="Async va fon vazifalari API", version="1.0.0", description=DESCRIPTION, lifespan=lifespan)
    app.state.settings = settings
    app.state.store = store
    app.state.bus = bus
    app.state.scheduler = scheduler
    app.state.outbox = Outbox(settings.email_delay)
    app.state.mock_app = create_mock_app(settings.mock_scale)

    register_error_handlers(app)
    app.include_router(orders.router, prefix="/api/v1")
    app.include_router(ops.router, prefix="/api/v1")

    @app.get("/health", tags=["Service"], summary="Xizmat holati")
    def health() -> dict[str, str]:
        return {"status": "ok"}

    def custom_openapi():
        if app.openapi_schema:
            return app.openapi_schema
        schema = get_openapi(title=app.title, version=app.version, description=app.description, routes=app.routes)
        for item in schema["paths"].values():
            for op in item.values():
                op.get("responses", {}).pop("422", None)
        comps = schema.get("components", {}).get("schemas", {})
        comps.pop("HTTPValidationError", None)
        comps.pop("ValidationError", None)
        app.openapi_schema = schema
        return schema

    app.openapi = custom_openapi  # type: ignore[method-assign]
    return app


app = create_app()
