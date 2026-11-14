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

## Edge oynasida javobsiz qolgan handshake uchun HTTP zaxira kanal

Foydalanuvchi yuborgan Network rasmida oddiy API so‘rovlari 200 bilan javob
bergan, WebSocket Upgrade so‘rovlari esa status olmasdan Pending holatida
qolgan. Yangi nazorat Edge oynasida shu akkaunt bilan WebSocket ishlashi
muammoli mavjud oynadagi ulanish tuzalganini isbotlamaydi. Aynan u oynada
Upgrade nima sababdan to‘silgani rasmning o‘zidan aniqlanmaydi.

Xodimlar uchun `/api/v1/ws/events/{restaurant_id}` HTTP event stream qo‘shildi.
Asosiy WebSocket to‘rt soniyada ochilmasa yoki uzilsa, frontend shu kanalga
avtomatik ulanadi. HTTP orqali ham mavjud ConnectionManager xabarlarni restoran,
rol va foydalanuvchi bo‘yicha ajratadi. Kanal haqiqiy server xabarini olgandan
keyingina ulanish faol deb ko‘rsatiladi. WebSocket qayta ochilganda HTTP kanal
yopiladi; qayta ulanishda ekran ma’lumotlari mavjud refresh hodisasi bilan olinadi.

- Token URLga yozilmaydi, Authorization header orqali yuboriladi. Boshlanishida
  va oqim davomida sessiya, akkaunt faolligi/tasdiqlanishi va restoran tekshiriladi.
- Oqim umriga teng DB sessiyasi yoki tranzaksiya saqlanmaydi. Har bir kanalning
  navbati cheklangan, sekin mijoz uziladi, uzilganda manager resurslari tozalanadi.
- Frontend HTTP javobi/xabarini cheksiz kutmaydi: welcome uchun 12 soniya,
  ochiq oqim jim qolsa 45 soniya. Qayta urinish oralig‘i 1–15 soniya.
- Edge 390×844 sinovida WebSocket ataylab CONNECTING holatida qoldirildi.
  HTTP kanal haqiqiy stol biriktirish hodisasini yetkazdi; bu paytda stolni
  qayta GET qilish so‘rovlari bloklangan edi. WebSocket ochishga ruxsat
  berilganda tizim unga qaytdi. Sinov alohida baza bilan o‘tkazildi.
- Unit sinovlari: boshqa restoran/rol/foydalanuvchi xabarini ajratish,
  yaroqsiz tokenni rad etish, ochiq sessiyani bekor qilish, navbat chegarasi,
  bo‘laklangan oqim, autentifikatsiya headeri, timeout va qayta ulanish.

Bu yo‘l WebSocket Upgrade ishlamagan tarmoqda oddiy HTTP ishlashidan
foydalanadi. Umuman internet/server ishlamay qolsa yashil ulanish belgisi
ko‘rsatilmaydi.

### Yakuniy tekshiruv

- Backend to‘liq test to‘plami: **319 passed**; frontend: **69 passed**.
- Tayyor production build alohida QA bazasida Edge orqali tekshirildi:
  javobsiz WebSocket → HTTP orqali haqiqiy hodisa → WebSocket’ga qaytish o‘tdi.
- Ishchi lokal/domen HTTP welcome: **500/968 ms**, keyingi server heartbeat
  xabari ham keldi. Yaroqsiz token ikkala manzilda 401 bilan rad etildi.
- Ishchi domen WebSocket welcome/pong tekshiruvi o‘tdi. Domendagi Edge 390×844
  sinovida WebSocket ataylab javobsiz qoldirilganda sahifa **5813 ms** ichida
  faol bo‘ldi, WebSocket’ga qaytish o‘tdi, brauzer JS xatosi: **0**.
- Yangilanishdan oldin bazaning tekshirilgan nusxasi va eski frontend build
  `RestAron/backups` ichida saqlandi. Ishchi bazaga sinov buyurtmasi yozilmadi.
- Foydalanuvchi aynan muammo turgan Edge oynasini yangilagach **“Ha, Tizim
  faol chiqdi”** deb tasdiqladi. Bu oynada endi jonli kanal faol; asl Upgrade
  bloklanishining tashqi sababi aniqlangan deb da’vo qilinmaydi.
