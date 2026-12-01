# Async, fon vazifalari va hodisalar (Topshiriq №12)

FastAPI + asyncio: parallel I/O (`asyncio.gather`), fon vazifasi (`BackgroundTasks`), rejalashtirilgan vazifa (scheduler) va hodisalarga asoslangan arxitektura (producer, broker, consumer).

Talaba: Xamroyeva Gulruh, guruh 1-1DIM-24

## Ishga tushirish

```bash
python3 -m venv .venv && . .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env
uvicorn app.main:app --port 8000                  # Swagger: http://localhost:8000/docs
```

## Natijalarni ko'rish (loglar)

```bash
python -m app.benchmark   # Vazifa 1: ketma-ket va parallel so'rovlar vaqti (+ CPU-bound taqqoslash)
python -m app.demo        # Vazifa 2, 3 va hodisalar: vaqt belgili loglar
./test.sh                 # 39 ta pytest testi (Windows: test.bat)
```

## Vazifalar

| Vazifa | Joyi |
|---|---|
| 1. 5 ta API'ga parallel (async/await) va ketma-ket so'rov, vaqtni taqqoslash | `app/fetcher.py`, `app/mock_api.py`, `app/benchmark.py`, `GET /api/v1/dashboard` |
| 2. Fon vazifasi: endpoint darhol javob beradi, email fonda yuboriladi | `app/routers/orders.py` (`BackgroundTasks`), `app/emailer.py` |
| 3. Rejalashtirilgan vazifa: har kuni eski fayllarni tozalash | `app/scheduler.py`, `app/cleanup.py`, `GET /api/v1/scheduler/jobs` |
| Qo'shimcha: event producer va consumer | `app/events.py`, `app/handlers.py` |

Tashqi API'lar tarmoqsiz sinash uchun mahalliy simulyator (`app/mock_api.py`) bilan almashtirilgan: har biri 0.3-0.7 soniya kechikadi.

## Endpointlar (`/api/v1`)

| Metod | URL | Tavsif |
|---|---|---|
| POST | /orders | Buyurtma (202 darhol; email fonda; hodisa e'lon qilinadi) |
| GET | /orders, /orders/{id} | Buyurtma holati |
| GET | /emails | Jo'natmalar qutisi (queued, sent) |
| GET | /stock, /events/stats | Ombor, hodisalar statistikasi va dead-letter |
| GET | /dashboard?mode=parallel\|sequential&fail=news | 5 ta API ma'lumoti |
| GET | /scheduler/jobs | Rejalashtirilgan vazifalar |
| POST | /scheduler/jobs/{name}/run | Vazifani hozir ishga tushirish |

Sozlamalar (`.env`): `EMAIL_DELAY`, `UPLOADS_DIR`, `RETENTION_DAYS`, `CLEANUP_AT`, `MOCK_SCALE`.
