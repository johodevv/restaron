# Eski versiya va PostgreSQL o'rnatish uchun tuzatish

Choyxonadan olingan rasmlarda kod `082750cae148` bilan yangilangan,
PostgreSQL esa `initdb` vaqtida `0xC0000005` bilan to'xtagan. Ko'chirish
boshlanmagan. Cheklar arxivida faqat 07-dekabr filtri tanlangan edi.

## Yangilash

Yangi `RESTARON_TUZATILGAN_YANGILASH_20261207.zip` ni alohida papkaga
to'liq oching. Eski ZIP va eski BAT o'rniga shu paketdan foydalaning.
Savdo tugagach `1_YANGILASH.bat` ni bosing va Windows ruxsatini tasdiqlang.

Paket mavjud `codex/audit-improvements-20261101` local branch va aynan
`johodevv/restaron` loyihasini tekshiradi. Eski tracking ikki qiymati alohida
zaxiralanadi; kerakli audit branch to'g'ridan-to'g'ri fetch qilinadi va
upstream shu branchga sozlanadi. Branch checkout/reset qilinmaydi.
Paketdagi minimal commitdan eski yoki boshqa tarixdagi versiya qabul
qilinmaydi. Haqiqiy o'rnatilgan commit yakunda ko'rsatiladi.

Ma'lumot zaxirasi va menyuni nusxada solishtirish tekshiruvlari saqlangan.
`1_YANGILASH.bat` bazani PostgreSQL'ga almashtirmaydi.

## PostgreSQL va Redis

Keyin, faqat savdo tugagach, shu paketdagi
`3_POSTGRESQL_REDIS_GA_OTISH.bat` ni bajarish mumkin. U avval kodni yuqoridagi
tarmoqdan yangilaydi, keyin bazani o'rnatib, tekshirib, mavjud ma'lumotlarni
solishtirib ko'chiradi. O'rnatish tugamasa ko'chirish boshlanmaydi.

- Visual C++ x64 DLL versiyalari oldindan tekshiriladi. Yetishmasa/eski
  bo'lsa, Microsoft'ning aniq versiyali, SHA256 va raqamli imzosi tekshirilgan
  paketi o'rnatiladi. Mavjud runtime o'chirilmaydi. `/norestart` ishlatiladi.
  Qayta yoqish kerak bo'lsa aniq xabar bilan to'xtaydi; initdb boshlanmaydi.
- Oldingi urinishdagi bo'sh `data` va binar papkalar o'chirilmaydi.
  Yangi urinish `C:\RestAronDB\attempts\<unikal nom>` ichida bajariladi.
  Noma'lum eski `data` bo'sh bo'lmasa yoki tayyor sozlamalar bo'lsa to'xtaydi.
- Eski fayllarning ACL merosi rekursiv olib tashlanmaydi. Qayta tekshirish
  manifestdagi haqiqiy yangi binar manzilini ishlatadi.
- AliPoster PostgreSQL 13/5432 xizmati o'zgartirilmaydi. RestAron alohida
  xizmat nomlari va bo'sh mahalliy portlardan foydalanadi.

Microsoft parametrlari: https://learn.microsoft.com/en-us/cpp/windows/redistributing-visual-cpp-files

Bu prerequisite tuzatishi choyxonadagi crash sababi aynan Visual C++
ekanini isbotlamaydi. Xato takrorlansa `RESTARON_BAZA_DIAGNOSTIKA.bat`
orqali modul/kod va runtime versiyasini olish kerak. Antivirus, boshqa
PostgreSQL yoki `data` papkasini o'chirish kerak emas.

## Hisobotlar

Ochiq smena oraliqlarining tugashi endi server soatidan hisoblanadi.
Qurilma soati 5 soat orqada bo'lgan holat sinov bilan tekshirildi.
Yopilgan smenaning saqlangan ochilish/yopilish vaqtlari o'zgartirilmaydi.
Yangi versiyada cheklar arxivi avvaldan `Barcha kunlar` bilan ochiladi;
07-dekabr filtri eski versiya ekanini tekshirish uchun foydali belgi.
Yangilashdan keyin sahifani Ctrl+F5 bilan qayta yuklang.

Choyxona bazasidagi eski cheklar tarkibi masofadan tekshirilmagan.
Bo'sh ro'yxatni cheklar o'chganining isboti deb hisoblash mumkin emas.

## Bajarilgan tekshiruvlar

- PowerShell 5.1: eski bo'sh papkadan haqiqiy PostgreSQL 18.7 va Redis bilan
  alohida o'rnatish, autentifikatsiya, kirill kollatsiyasi, qayta status
  tekshiruvi; eski fayl saqlanishi. Sinov xizmat yaratmaydigan rejimda o'tdi.
- Visual C++ 0/3010/1641/1638/xato kodlari, imzosiz paket rad etilishi,
  sog'lom runtime qayta o'rnatilmasligi, eski ma'lumotni himoya qilish.
- Mahalliy Git remote orqali haqiqiy fetch: noto'g'ri upstreamni tuzatish,
  muvaffaqiyatsiz fetchda tracking saqlanishi, boshqa loyiha/branch/detached
  HEAD rad etilishi, eski minimal commit rad etilishi.
- Frontend: 259 test va production build o'tdi.
- Hisobot/davr/arxiv PDF: 46 backend testi o'tdi.

Choyxonadagi haqiqiy Windows o'rnatishi va qog'oz printer sinovi hali
bajarilmagan. Lokal natija bular uchun 100 foizlik kafolat emas.
