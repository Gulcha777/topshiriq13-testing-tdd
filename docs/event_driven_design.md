# Mini-tadqiqot: buyurtma yaratilganda email, ombor va hisob-faktura (Event-Driven)

Sxema: `docs/architecture.png` (manba: `architecture.dot`).

Oqim: mijoz buyurtma yuboradi -> Order Service (producer) buyurtmani saqlab, darhol 202 qaytaradi va `OrderCreated` hodisasini brokerga e'lon qiladi ->
broker hodisani obunachilarga yetkazadi: Email Service (tasdiq xati) va Inventory Service (ombordan ayirish) -> Inventory `StockReserved` e'lon qiladi ->
Invoice Service hisob-faktura chiqaradi. Qayta ishlab bo'lmagan hodisalar dead-letter navbatiga tushadi.

Afzalliklari: servislar bir-biriga bog'liq emas (yangi consumer qo'shish producer'ni o'zgartirmaydi); foydalanuvchi sekin ishlarni kutmaydi;
bir servis ishdan chiqsa, hodisa navbatda saqlanadi va keyin bajariladi; yuklama navbat orqali tekislanadi.
Kamchiliklari: yakuniy izchillik (eventual consistency: javob qaytganda hisob-faktura hali yo'q bo'lishi mumkin); qayta yetkazish tufayli consumer idempotent bo'lishi shart;
nosozlikni kuzatish murakkabroq (loglar, dead-letter).

Loyihada: broker o'rniga `asyncio.Queue` (`app/events.py`), email esa `BackgroundTasks` bilan fonda yuboriladi.
