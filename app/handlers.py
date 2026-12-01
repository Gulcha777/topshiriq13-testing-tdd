"""Consumer'lar: OrderCreated -> ombor (inventory) -> StockReserved -> hisob-faktura (invoice)."""
from __future__ import annotations

import asyncio
import logging
from dataclasses import dataclass, field
from datetime import datetime, timezone

from app.events import Event, EventBus, PermanentError

log = logging.getLogger("app.handlers")

CATALOG = {"BOOK-1": 59000, "BOOK-2": 48000, "PEN-2": 3500, "NOTE-3": 12000}


@dataclass
class Order:
    id: int
    customer_email: str
    items: list[dict]
    total: int
    created_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    email_status: str = "queued"
    inventory_status: str = "pending"
    invoice_number: str | None = None

    @property
    def status(self) -> str:
        if self.inventory_status == "failed":
            return "rejected"
        if self.inventory_status == "reserved" and self.invoice_number:
            return "completed"
        return "processing"


@dataclass
class Store:
    orders: dict[int, Order] = field(default_factory=dict)
    stock: dict[str, int] = field(default_factory=lambda: {"BOOK-1": 10, "BOOK-2": 5, "PEN-2": 100, "NOTE-3": 0})
    invoices: int = 0
    # Soxta "tashqi" xizmat ishlamay turganini taqlid qilish (qayta urinishni ko'rsatish uchun)
    invoice_failures: int = 0


def make_handlers(store: Store, bus: EventBus):
    async def reserve_stock(event: Event) -> None:
        order = store.orders[event.payload["order_id"]]
        await asyncio.sleep(0)  # I/O ni taqlid qiladi
        for it in order.items:
            if store.stock.get(it["sku"], 0) < it["qty"]:
                order.inventory_status = "failed"
                raise PermanentError(f"{it['sku']} omborda yetarli emas (kerak {it['qty']}, bor {store.stock.get(it['sku'], 0)})")
        for it in order.items:
            store.stock[it["sku"]] -= it["qty"]
        order.inventory_status = "reserved"
        log.info("Ombor: buyurtma #%d uchun zaxira qilindi", order.id)
        await bus.publish(Event("StockReserved", {"order_id": order.id}))  # zanjir: keyingi bosqich shu hodisaga bog'liq

    async def make_invoice(event: Event) -> None:
        order = store.orders[event.payload["order_id"]]
        await asyncio.sleep(0)
        if store.invoice_failures > 0:
            store.invoice_failures -= 1
            raise ConnectionError("hisob-faktura xizmati javob bermadi")
        store.invoices += 1
        order.invoice_number = f"INV-{store.invoices:06d}"
        log.info("Hisob-faktura %s: buyurtma #%d, %d so'm", order.invoice_number, order.id, order.total)

    return reserve_stock, make_invoice
