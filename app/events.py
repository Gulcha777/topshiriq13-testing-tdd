"""Hodisalarga asoslangan arxitektura (Event-Driven): producer -> broker (navbat) -> consumer.

RabbitMQ/Kafka o'rniga jarayon ichidagi asyncio.Queue ishlatilgan; tushunchalar bir xil:
  * producer  - hodisani e'lon qiladi (publish), natijani kutmaydi;
  * broker    - hodisani navbatda saqlaydi va har bir obunachiga yetkazadi (fan-out);
  * consumer  - hodisani qayta ishlaydi; vaqtinchalik xatoda qayta uriniladi, doimiy xatoda dead-letter ro'yxatiga tushadi.
Yetkazish "kamida bir marta" (at-least-once), shuning uchun consumer'lar idempotent: bir hodisa bir consumer'da ikki marta bajarilmaydi.
"""
from __future__ import annotations

import asyncio
import itertools
import logging
from collections import defaultdict
from dataclasses import dataclass, field
from typing import Any, Awaitable, Callable

log = logging.getLogger("app.events")
_ids = itertools.count(1)


class PermanentError(Exception):
    """Qayta urinishdan foyda yo'q (masalan, omborda tovar yetarli emas): darhol dead-letter."""


@dataclass
class Event:
    type: str
    payload: dict[str, Any]
    id: str = field(default_factory=lambda: f"evt-{next(_ids):05d}")


@dataclass
class Delivery:
    event: Event
    consumer: str
    handler: Callable[[Event], Awaitable[None]]
    attempt: int = 1


@dataclass
class DeadLetter:
    event_id: str
    consumer: str
    reason: str
    attempts: int


class EventBus:
    def __init__(self, workers: int = 2, max_attempts: int = 3, retry_delay: float = 0.05) -> None:
        self._subs: dict[str, list[tuple[str, Callable[[Event], Awaitable[None]]]]] = defaultdict(list)
        self._queue: asyncio.Queue[Delivery] | None = None
        self._tasks: list[asyncio.Task] = []
        self._workers = workers
        self.max_attempts = max_attempts
        self.retry_delay = retry_delay
        self._done: set[tuple[str, str]] = set()
        self.dead_letters: list[DeadLetter] = []
        self.published = 0
        self.processed = 0
        self.retried = 0

    def subscribe(self, event_type: str, consumer: str, handler: Callable[[Event], Awaitable[None]]) -> None:
        self._subs[event_type].append((consumer, handler))

    async def start(self) -> None:
        self._queue = asyncio.Queue()
        self._tasks = [asyncio.create_task(self._worker(i)) for i in range(self._workers)]

    async def stop(self) -> None:
        for t in self._tasks:
            t.cancel()
        await asyncio.gather(*self._tasks, return_exceptions=True)
        self._tasks = []

    async def publish(self, event: Event) -> None:
        """Producer chaqiradi: hodisa navbatga qo'yiladi va darhol qaytadi."""
        assert self._queue is not None, "EventBus ishga tushirilmagan"
        self.published += 1
        log.info("PUBLISH %s id=%s", event.type, event.id)
        for consumer, handler in self._subs[event.type]:
            self._queue.put_nowait(Delivery(event, consumer, handler))

    async def drain(self) -> None:
        """Navbat bo'shaguncha kutadi (test va demo uchun)."""
        assert self._queue is not None
        await self._queue.join()

    async def _worker(self, n: int) -> None:
        assert self._queue is not None
        while True:
            d = await self._queue.get()
            try:
                await self._handle(d)
            finally:
                self._queue.task_done()

    async def _handle(self, d: Delivery) -> None:
        key = (d.event.id, d.consumer)
        if key in self._done:
            log.info("SKIP    %s -> %s (allaqachon bajarilgan)", d.event.id, d.consumer)
            return
        try:
            await d.handler(d.event)
        except PermanentError as exc:
            self._dead(d, str(exc))
        except Exception as exc:  # vaqtinchalik xato: eksponensial kechikish bilan qayta urinish
            if d.attempt >= self.max_attempts:
                self._dead(d, f"{type(exc).__name__}: {exc}")
                return
            self.retried += 1
            wait = self.retry_delay * 2 ** (d.attempt - 1)
            log.warning("RETRY   %s -> %s urinish %d/%d, %.2fs dan keyin (%s)",
                        d.event.id, d.consumer, d.attempt, self.max_attempts, wait, exc)
            await asyncio.sleep(wait)
            assert self._queue is not None
            self._queue.put_nowait(Delivery(d.event, d.consumer, d.handler, d.attempt + 1))
        else:
            self._done.add(key)
            self.processed += 1
            log.info("DONE    %s -> %s", d.event.id, d.consumer)

    def _dead(self, d: Delivery, reason: str) -> None:
        self.dead_letters.append(DeadLetter(d.event.id, d.consumer, reason, d.attempt))
        log.error("DEAD    %s -> %s: %s", d.event.id, d.consumer, reason)
