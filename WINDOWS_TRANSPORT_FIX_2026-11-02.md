# Windows socket yopilishidagi xato — 2026-11-02

## Aniqlangan sabab

Windows Python 3.12 Proactor TCP transportida ulanish yopilish callbacki
`socket.shutdown()`dan WinError 10054 olganida `socket.close()` va
`server._detach()`gacha yetmagan. Bu holat RestAronning alohida sintetik
serverida brauzer konteksti yopilishida qayta takrorlandi.

Mahalliy Python 3.12 manbasi hamda [CPython 3.12 manbasi](https://github.com/python/cpython/blob/3.12/Lib/asyncio/proactor_events.py)
tekshirildi. Python o‘rnatmasidagi fayllar o‘zgartirilmadi.

## Tuzatish

`backend/app/core/windows_transport.py` ilova startupida faqat Windows
Python 3.12 `_ProactorSocketTransport` cleanup callbackini moslashtiradi.
Protokol avvalgidek aynan bir marta xabardor qilinadi; so‘ng shutdown,
close va detach bajariladi. Shutdown paytidagi aniq WinError 10054
resurslarni yopishga to‘sqinlik qilmaydi. Boshqa shutdown/close xatolari,
shuningdek protokolning o‘z xatosi ko‘rinishda qoladi.

Hook takror o‘rnatilganda yana o‘ralmaydi. Pipe transportlari va boshqa
platformalar o‘zgartirilmaydi. Umumiy event-loop exception handler orqali
xatolarni yashirish ishlatilmaydi. Private CPython API ishlatilgani uchun
Python 3.12dan boshqa runtimega o‘tish ushbu moslikni qayta tekshirishni talab qiladi.

## Tekshiruv dalillari

| Tekshiruv | Oldin | Keyin |
|---|---|---|
| Nazorat qilingan callback regressiyasi | 3 failed / 2 passed; socket close chaqirilmagan, protokol xatosi almashgan | Kengaytirilgan 9 test o‘tdi |
| Bir xil Edge oqimi, 375/1440 px, admin/kassir/ofitsiant | 6 sahifa tekshiruvi o‘tdi, ammo server jurnalida 1 ta WinError 10054 callback xatosi bor | 3 takror / 18 sahifa tekshiruvi o‘tdi; 0 callback/HTTP/sahifa xatosi |
| Qo‘shimcha haqiqiy TCP RST, ProactorEventLoop | Alohida diagnostika | 16 ta ataylab uzilgan ulanish; 16 ta kutilgan stream reset (WinError 64), 0 callback xatosi; barcha socketlar yopiq; server active_count=0 |
| To‘liq Python regressiyasi | — | **504 passed**, bitta Starlette/httpx deprecation ogohlantirishi |

TCP RST diagnostikasining ilk varianti streamning kutilgan WinError 64
resetini handlerda qayd etmagani sabab yiqildi. U ishlab chiqarish kodini
o‘zgartirish uchun sabab sifatida ishlatilmadi. Diagnostika kutilgan stream
resetini alohida sanashga tuzatildi; loopdagi callback xatolari hamon xato
sifatida hisoblanadi. Bu RST sinovi eski WinError 10054ni qayta ko‘rsatgan
brauzer va nazorat qilingan callback testlarining o‘rnini bosmaydi.

Barcha yozuvchi API/telefon/brauzer ishlari yangi test bazasida va soxta
printer transportida bajarildi. Haqiqiy savdo bazasiga test buyurtma yozilmadi.
Ishlayotgan manba serverga ushbu fix qo‘llangani ushbu hujjat bilan
tasdiqlanmaydi; boshqa kompyuterga o‘rnatish foydalanuvchi so‘rovi bilan keyinga qoldirildi.

Dalillar: `scratch/20261102-transport-before.log`,
`scratch/20261102-transport-after.log`, `scratch/20261102-transport-verification.json`,
`scratch/20261102-transport-browser-before-server.log`,
`scratch/20261102-transport-browser-after-server.log`,
`scratch/qa_test_transport_after_round1_20261102/browser_results.json`,
`scratch/qa_test_transport_after_round2_20261102/browser_results.json`,
`scratch/qa_test_transport_after_round3_20261102/browser_results.json`,
`scratch/20261102-rst-after-v2.json`, `scratch/20261102-transport-full.xml`.
