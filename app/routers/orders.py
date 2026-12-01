"""Buyurtmalar: endpoint darhol 202 qaytaradi, email esa fon vazifasida yuboriladi; qolgan ishlar hodisa orqali."""
from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, BackgroundTasks, Path, Request, Response

from app.emailer import Outbox
from app.errors import ApiError
from app.events import Event, EventBus
from app.handlers import CATALOG, Order, Store
from app.schemas import (
    DeadLetterRead, EmailRead, ErrorResponse, EventStats, OrderCreate, OrderRead,
)

router = APIRouter(tags=["Orders"])
R400 = {"model": ErrorResponse, "description": "Validatsiya xatosi"}
R404 = {"model": ErrorResponse, "description": "Topilmadi"}


def _read(o: Order) -> OrderRead:
    return OrderRead(id=o.id, customer_email=o.customer_email, items=o.items, total=o.total, status=o.status,
                     email_status=o.email_status, inventory_status=o.inventory_status,
                     invoice_number=o.invoice_number, created_at=o.created_at)


@router.post("/orders", response_model=OrderRead, status_code=202, summary="Buyurtma yaratish (202 Accepted)",
             responses={400: R400})
async def create_order(payload: OrderCreate, request: Request, response: Response, background: BackgroundTasks):
    """Buyurtma qabul qilinadi va **darhol** javob qaytadi. Keyin:
    1. tasdiq emaili **BackgroundTasks** orqali fonda yuboriladi (javobni kechiktirmaydi);
    2. `OrderCreated` hodisasi e'lon qilinadi: ombor consumer'i tovarni zaxiralaydi va `StockReserved` e'lon qiladi, hisob-faktura consumer'i shundan keyin ishlaydi."""
    store: Store = request.app.state.store
    outbox: Outbox = request.app.state.outbox
    bus: EventBus = request.app.state.bus
    unknown = [i.sku for i in payload.items if i.sku not in CATALOG]
    if unknown:
        raise ApiError(400, "Kiritilgan ma'lumotlar noto'g'ri",
                       [{"field": "items.sku", "message": f"Noma'lum tovar kodi: {', '.join(unknown)}", "in": "body"}])
    order = Order(id=len(store.orders) + 1, customer_email=payload.customer_email,
                  items=[i.model_dump() for i in payload.items],
                  total=sum(CATALOG[i.sku] * i.qty for i in payload.items))
    store.orders[order.id] = order

    rec = outbox.queue(order.customer_email, f"Buyurtma #{order.id} qabul qilindi")

    async def send_email() -> None:
        await outbox.send(rec)
        order.email_status = rec.status

    background.add_task(send_email)                                   # Vazifa 2: fon vazifasi
    await bus.publish(Event("OrderCreated", {"order_id": order.id}))  # Bonus: hodisa
    response.headers["Location"] = str(request.url_for("get_order", order_id=order.id))
    return _read(order)


@router.get("/orders", response_model=list[OrderRead], summary="Buyurtmalar ro'yxati")
def list_orders(request: Request):
    return [_read(o) for o in request.app.state.store.orders.values()]


@router.get("/orders/{order_id}", response_model=OrderRead, summary="Buyurtma holati", responses={400: R400, 404: R404})
def get_order(order_id: Annotated[int, Path(ge=1)], request: Request):
    order = request.app.state.store.orders.get(order_id)
    if order is None:
        raise ApiError(404, f"ID={order_id} bo'lgan buyurtma topilmadi")
    return _read(order)


@router.get("/emails", response_model=list[EmailRead], summary="Jo'natmalar qutisi (email holati)")
def list_emails(request: Request):
    return [EmailRead(id=r.id, to=r.to, subject=r.subject, status=r.status, queued_at=r.queued_at, sent_at=r.sent_at)
            for r in request.app.state.outbox.records]


@router.get("/stock", response_model=dict[str, int], summary="Ombor qoldig'i")
def stock(request: Request):
    return request.app.state.store.stock


@router.get("/events/stats", response_model=EventStats, summary="Hodisalar statistikasi va dead-letter ro'yxati")
def event_stats(request: Request):
    bus: EventBus = request.app.state.bus
    return EventStats(published=bus.published, processed=bus.processed, retried=bus.retried,
                      dead_letters=[DeadLetterRead(**vars(d)) for d in bus.dead_letters])
