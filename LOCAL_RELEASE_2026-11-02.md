# Manba serverni tiklash va tekshirish — 2026-11-02

## Joriy ishchi kod: 258dd89 — to‘lov va worker

547 Python testi, sintetik yuklama va Edge tekshiruvlaridan o‘tgan kod
GitHubga yuborildi va manba serverda ishga tushirildi. To‘xtatish oldidan
printer uzatishlari xavfsizligi tekshirildi; SQLite va to‘liq recovery bundle
olindi. Rollback ZIP `fb33e3e` oldingi ishchi kodiga tegishli. Frontend
fingerprint mosligi sabab almashtirilmadi.

| Qabul tekshiruvi | Natija |
|---|---|
| Lokal /health va domen /health | ready=true, versiya 258dd89 |
| Readonly POS | Ikkala manzilda HTTP 200, restoran chegarasi mos |
| HTTP event welcome | Lokal 219 ms, domen 331 ms; bir martalik o‘lchov |
| Domen native WebSocket | Welcome va ping/pong o‘tdi |
| Ma’lumot va QR | orders, order_items, debts, deposit_movements, receipt_archives, users, tables nazorat summalari bir xil |
| SQLite | integrity=ok; recovery bundle FK tekshiruvidan o‘tdi |
| Ishchi bazaga test savdosi | 0 |

Zaxira: `backups/local_release/20261102T091036392050Z/verified_snapshot`.
Dalil: `scratch/20261102-local-release.json`; oldingi metadata zaxira
katalogida saqlangan. Alohida 24 soatlik **readonly health** kuzatuvi UTC
2026-11-02 09:12:02 da boshlandi; dastlabki lokal/domen 200, ready=true,
versiya mos. Natija: `scratch/20261102-source-24h-health.json`.
Bu kuzatuv hali tugamagan va aralash smena/haqiqiy printer/Wi-Fi/reboot
sinovini almashtirmaydi. Kompyuter/supervisor qattiq o‘chsa kuzatuv avtomatik
davom etdi deb belgilanmaydi; fayldagi phase/elapsed tekshirilishi kerak.

A04 ≤2 s talabi hali bajarilmagan. Printer hali ulanmagan. Sessiya
Administrator emas va SYSTEM startup vazifasi o‘rnatilmagan. Tayyor
o‘rnatuvchining definition/mock sinovlari o‘tdi; fizik reboot bajarilmagan.
Quyidagi bo‘limlar oldingi release tarixidir.

## Printer/PDF bosqichidan keyingi manba yangilanishi

Ishchi kod **fb33e3e** ga yangilandi. Oldingi server scoped stop bilan
to‘xtatildi; SQLite zaxirasi, to‘liq verified recovery bundle va oldingi
ishchi `3e3268b` kodining rollback ZIPi saqlandi. Frontend o‘zgarmagan va
fingerprint mosligi tasdiqlangani uchun qayta almashtirilmadi.

| Yangilanishdan keyingi tekshiruv | Natija |
|---|---|
| Lokal va domen /health | ready=true, versiya fb33e3e |
| Readonly POS | Ikkala manzilda restoran chegarasi mos, HTTP 200 |
| HTTP event welcome | Lokal 32 ms, domen 307 ms; bir martalik o‘lchov |
| Domen WebSocket | Welcome va ping/pong o‘tdi |
| Savdo va QR | orders, order_items, debts, deposit_movements, receipt_archives, users, tables nazorat summalari bir xil |
| SQLite | integrity=ok; recovery bundle FK tekshiruvidan o‘tdi |
| Ishchi bazaga sinov savdosi | 0 |

Yangi zaxira: `backups/local_release/20261102T034303064576Z/verified_snapshot`.
Oldingi release dalili shu zaxira katalogidagi `previous_release_metadata.json`
ichida saqlangan. Hozirgi dalil: `scratch/20261102-local-release.json`.
Python regressiyasi 540 passed; oldingi frontendning 87 testi va buildi
o‘zgarmagan kodga tegishli. Server fon supervisor bilan ishlaydi;
`RestAron Server` scheduled task topilmadi, Windows qayta yoqilganda
avtomatik start ushbu tekshiruvda tasdiqlanmagan. Boshqa kompyuterga o‘rnatish
hamon keyinga qoldirilgan. Quyidagi bo‘lim oldingi release tarixidir.

## Oldingi tiklash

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
