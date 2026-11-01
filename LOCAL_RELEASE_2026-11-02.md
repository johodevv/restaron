# Manba serverni tiklash va tekshirish — 2026-11-02

Foydalanuvchi boshqa kompyuterga o‘rnatishni keyinga qoldirib, tuzatishni
davom ettirishni so‘radi. Keyingi preflightda localhost:8000 connection refused,
RestAron supervisor/backend jarayonlari 0 va `RestAron Server` scheduled task
yo‘qligi kuzatildi. To‘xtashning aniq sababi aniqlangan deb da’vo qilinmaydi.

Tekshirilgan recovery bundle olindi, oldingi kodning rollback ZIPi va oldingi
frontend build saqlandi. Oxirgi tekshirilgan frontend manifest/fingerprint bilan
joylandi. Server yashirin supervisor jarayoni bilan qayta ishga tushirildi;
Windows jobdan ajralgan jarayon keyingi mustaqil tool chaqiruvlarida ham ishladi.
Bu Windows boot yoki 24 soat uzluksiz ishlash sinovi emas.

| Mahalliy qabul tekshiruvi | Natija |
|---|---|
| Ishlayotgan kod | `3e3268b` |
| localhost /health va domen /health | ready=true, healthy, versiya mos |
| Adminning readonly POS holati | Lokal va domenda 200, restoran chegarasi mos |
| HTTP event welcome | Lokal 59 ms, domen 355 ms; bu bir martalik o‘lchov |
| Domen WebSocket | Haqiqiy welcome va ping/pong o‘tdi |
| Savdo ma’lumotlari | orders, order_items, debts, deposit_movements, receipt_archives, users, tables snapshot nazorat summalari bilan bir xil |
| SQLite integrity/FK | integrity=ok, FK tekshiruvi o‘tdi |
| Ishchi bazaga sinov savdosi | 0 ta; faqat readonly API/ulanish tekshiruvlari |

Stol jadvali to‘liq saqlangani QR tokenlari ham saqlanganini tasdiqlaydi.
Qog‘ozdagi QRni fizik telefonda skanerlash bu sinovga kirmaydi. Domen/tunnel
sozlamasi almashtirilmadi. Koddan tashqari ushbu hujjat yangilanishi serverda
yangi ishchi kod versiyasi ishga tushgan degan ma’noni bermaydi.

Maxfiy zaxira va nazorat summalari joyi:
`backups/local_release/20261101T204948899815Z/verified_snapshot`.
Oldingi frontend: `backups/frontend_before_update_20261101T204954461780Z`.
Mahalliy dalil: `scratch/20261102-local-release.json`.

Qolganlar: barcha API uchun 30 parallel foydalanuvchi p95≤2s mezoni,
haqiqiy printer/qog‘oz/uzilish, zal Wi-Fi va fizik telefon uyqusi,
24 soat/smena, boshqa kompyuterda o‘rnatish va Windows boot/tiklash.
Avvalgi ko‘chirish ZIPi yangi tuzatishlarni avtomatik olmaydi; ko‘chirishdan
oldin so‘nggi kod va bazadan qayta tayyorlanadi.
