"""DTO sxemalari."""
from __future__ import annotations

import re
from datetime import datetime
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, field_validator

EMAIL_RE = re.compile(r"^[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+(\.[A-Za-z0-9-]+)*\.[A-Za-z]{2,}$")


class OrderItem(BaseModel):
    model_config = ConfigDict(extra="forbid")
    sku: Annotated[str, Field(pattern=r"^[A-Z]+-\d+$", description="Tovar kodi", examples=["BOOK-1"])]
    qty: Annotated[int, Field(ge=1, le=100, description="Soni (1-100)")]


class OrderCreate(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    customer_email: str = Field(examples=["gulruh@example.com"])
    items: Annotated[list[OrderItem], Field(min_length=1, max_length=20)]

    @field_validator("customer_email")
    @classmethod
    def _email(cls, v: str) -> str:
        v = v.lower()
        if len(v) > 254 or not EMAIL_RE.match(v):
            raise ValueError("Email manzili noto'g'ri")
        return v


class OrderRead(BaseModel):
    id: int
    customer_email: str
    items: list[OrderItem]
    total: int = Field(description="Jami summa (so'm)")
    status: str
    email_status: str
    inventory_status: str
    invoice_number: str | None
    created_at: datetime


class EmailRead(BaseModel):
    id: int
    to: str
    subject: str
    status: str
    queued_at: datetime
    sent_at: datetime | None


class DeadLetterRead(BaseModel):
    event_id: str
    consumer: str
    reason: str
    attempts: int


class EventStats(BaseModel):
    published: int
    processed: int
    retried: int
    dead_letters: list[DeadLetterRead]


class DashboardRead(BaseModel):
    mode: str
    elapsed_ms: int
    results: dict[str, dict]
    errors: dict[str, str]


class JobRead(BaseModel):
    name: str
    schedule: str
    next_run: datetime | None
    runs: int
    last_run: datetime | None
    last_result: list[str] | None
    last_error: str | None


class FieldError(BaseModel):
    field: str
    message: str
    location: str = Field(alias="in")
    model_config = ConfigDict(populate_by_name=True)


class ErrorResponse(BaseModel):
    status: int
    error: str
    message: str
    path: str
    errors: list[FieldError] | None = None
