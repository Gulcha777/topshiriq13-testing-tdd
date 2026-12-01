"""Tashqi API'lar simulyatori: har biri turlicha kechikish bilan javob beradi (haqiqiy tarmoq so'rovini taqlid qiladi).

?fail=1 berilsa 503 qaytaradi (qisman xatolikni sinash uchun).
"""
from __future__ import annotations

import asyncio

from fastapi import FastAPI, HTTPException

# nomi -> (manzil, kechikish soniya, javob)
APIS: dict[str, tuple[str, float, dict]] = {
    "users": ("/users", 0.5, {"count": 1280}),
    "weather": ("/weather", 0.4, {"city": "Buxoro", "temp_c": 7}),
    "rates": ("/rates", 0.6, {"USD": 12650.0, "EUR": 13720.0}),
    "news": ("/news", 0.7, {"headlines": 3}),
    "quotes": ("/quotes", 0.3, {"quote": "Sabr tagi sariq oltin"}),
}


def create_mock_app(scale: float = 1.0) -> FastAPI:
    app = FastAPI(title="Mock tashqi API'lar")

    def make(name: str, delay: float, payload: dict):
        async def handler(fail: int = 0):
            await asyncio.sleep(delay * scale)  # bloklanmaydigan kutish: boshqa so'rovlar xalaqit bermaydi
            if fail:
                raise HTTPException(503, f"{name} vaqtincha ishlamayapti")
            return {"source": name, **payload}
        return handler

    for name, (path, delay, payload) in APIS.items():
        app.add_api_route(path, make(name, delay, payload), methods=["GET"])
    return app
