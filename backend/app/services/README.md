# Backendda birgalikda ishlash

HTTP va WebSocket manzillari `app/routers` ichida e'lon qilinadi. Marshrutlar
kiruvchi ma'lumotlarni tekshirtiradi, ruxsat va baza sessiyasini oladi, so'ng
tegishli xizmat metodini chaqiradi. Biznes qoidalari shu papkadagi klasslarda.
So'rov va javob modellari `app/schemas` ichida.

| Vazifa | Xizmat modullari |
|---|---|
| Buyurtma yaratish | `order_creation.py` |
| Taom qo'shish, soni, vazni va izohi | `order_items.py` |
| To'lov, xizmat haqi va mijoz cheki | `order_payments.py`, `order_pricing.py` |
| Oshxona/bar, qayta yuborish va bekor qilish | `order_kitchen.py`, `kitchen_dispatch.py` |
| Buyurtmalarni o'qish va holatlari | `order_queries.py`, `order_status.py`, `order_repository.py` |
| Ofitsiant chaqiruvlari | `waiter_calls.py` |
| Stol, zona, kirish va QR | `table_management.py`, `table_zones.py`, `table_access.py`, `table_qr.py` |
| Stol hisobi va ko'chirish | `table_accounts.py` |
| Menyu va surat yuklash | `menu.py`, `menu_support.py` |
| Xodim va login | `staff.py`, `authentication.py` |
| Kassa, KPI va smena | `reporting.py`, `shift_reports.py` |
| Chek arxivi, navbat va printer | `receipt_archive.py`, `print_jobs.py`, `printer_tools.py`, `receipt_templates.py` |
| Sozlamalar, qarzlar va baholar | `restaurant.py`, `debts.py`, `reviews.py` |
| Bildirishnomalar, audit va aloqa | `notifications.py`, `audit.py`, `realtime.py` |
| POS ekrani va server holati | `pos.py`, `network_info.py`, `server_status.py` |

Xizmat obyektlari har bir chaqiruv uchun yaratiladi. Baza bilan ishlaydigan
xizmatga shu so'rovning `db` sessiyasi beriladi. Bitta buyurtma ichidagi boshqa
xizmatlarga ham shu sessiya uzatiladi. Tranzaksiya, idempotency va commit tartibi
amaldagi operatsiya tomonidan boshqariladi. DB sessiyasini umumiy klass maydoniga
yoki global o'zgaruvchiga saqlamang.

`*_support.py` modullari umumiy tekshiruv, serializatsiya va moslik yordamchilarini
saqlaydi. Pul, printer transporti, tarix va xavfsizlik qoidalari uchun `app/core`
ichidagi mavjud yordamchilardan foydalaning.

Ishni alohida Git branchida bajaring. Dastur ildizidan tekshirish buyrug'i
`python -m pytest backend/tests tests -q`. Sinov bazasi va printerlar test muhiti
orqali ajratiladi. Haqiqiy choyxona domeniga sinov buyurtmasi yubormang.
