"""Email yuborishni taqlid qiluvchi (sekin) async funksiya va jo'natmalar qutisi (outbox)."""
from __future__ import annotations

import asyncio
import logging
from dataclasses import dataclass, field
from datetime import datetime, timezone

log = logging.getLogger("app.email")


def now() -> datetime:
    return datetime.now(timezone.utc)


@dataclass
class EmailRecord:
    id: int
    to: str
    subject: str
    status: str = "queued"          # queued -> sent
    queued_at: datetime = field(default_factory=now)
    sent_at: datetime | None = None


class Outbox:
    def __init__(self, delay: float) -> None:
        self.delay = delay
        self.records: list[EmailRecord] = []

    def queue(self, to: str, subject: str) -> EmailRecord:
        rec = EmailRecord(id=len(self.records) + 1, to=to, subject=subject)
        self.records.append(rec)
        log.info("EMAIL #%d navbatga qo'yildi: %s", rec.id, to)
        return rec

    async def send(self, rec: EmailRecord) -> None:
        """Fon vazifasi: SMTP serverga ulanishni taqlid qiladi (asyncio.sleep loop'ni bloklamaydi)."""
        await asyncio.sleep(self.delay)
        rec.status = "sent"
        rec.sent_at = now()
        log.info("EMAIL #%d yuborildi: %s", rec.id, rec.to)
