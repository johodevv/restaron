# WebSocket ulanishini tekshirish va telefon qaytgandagi tiklanish

Lokal server, domen, backend auth/heartbeat/chiqish navbatlari va brauzerning
qayta ulanish egasi tekshirildi. Telefon qaytganda brauzerning eski kanali hali
OPEN bo‘lib, ikki tomonlama trafik esa jim uzilgan holat alohida takrorlandi:
oldingi mantiq ping yuborar, lekin unga qisqa javob muddati qo‘ymas edi. Javobsiz
kanalni aniqlash navbatdagi heartbeat davrlarigacha cho‘zilishi mumkin edi.

Endi resume va jim kanaldagi ping uchun 5 soniyalik tekshiruv mavjud. Shu
muddatda yaroqli server xabari kelmasa kanal yopilib, mavjud bounded retry
mantiqi orqali qayta ulanadi. Ketma-ket resume hodisalari javob muddatini
yangidan boshlamaydi. Javob kelishi, ulanish almashtirilishi va komponent
yopilishi timerlarni tozalaydi. Noto‘g‘ri JSON/null xabarlar kanal tirikligiga
dalil hisoblanmaydi; eski kanalning kechikkan hodisalari yangi kanalga tegmaydi.

## Dalillar

- Yangi javobsiz-resume regressiyasi tuzatishdan oldin yiqildi, keyin o‘tdi.
- Frontend: **66 passed**, shu jumladan timeout, retry, manual retry, telefon
  qaytishi, auth rad etilishi, eski socket hodisalari, timer tozalanishi.
- Backend WebSocket auth, parallel yuborish va sekin mijoz/navbat: **12 passed**.
- Ishchi lokal/domen WebSocket welcome, ping/pong va status_check sinovlari
  bajarildi. Har ikkisi kamida 65 soniya ochiq turdi; to‘rttadan server pingiga
  javob qaytdi. Ulanishlar mos ravishda 109 ms va 1000 ms.
- Domen orqali 12 parallel ulanish: barchasi o‘tdi, eng sekini 1250 ms.
- Lokal va domenda yaroqsiz token 4401 close kodi bilan rad etildi.
- Chromium 390×844 brauzerida haqiqiy lokal/domen kanallarining ikki tarafdagi
  xabarlari sun’iy tashlab yuborildi. Resume javobsizligi 5031/5032 ms ichida
  aniqlandi; kanallar keyin muvaffaqiyatli qayta ulandi.

Sinovdagi tokenlar xotirada saqlandi va hisobotga chiqarilmadi. Savdo
buyurtmalari yaratilmagan yoki o‘zgartirilmagan. Natijalar mahalliy
`scratch/live_websocket_results.json` ichida. Haqiqiy Android/iOS radio/uyqu
holatlari ushbu Chromium simulyatsiyasiga to‘liq teng emas. Internet yoki
Cloudflare uzilganda ulanish mavjud bo‘lishini kafolatlab bo‘lmaydi; tiklanish
uzilishni aniqlashi va avtomatik qayta urinishni davom ettirishi tekshirildi.
