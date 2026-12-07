# Choyxona kompyuteridagi PostgreSQL o'rnatish xatosi

2026-12-07 kuni olingan rasmdagi holat:

- Kod yangilanishi `082750cae148` deb tugagan. Bu audit tarmog'iga avval
  joylangan `c84b46b43456` emas. Oynadagi branch nomi local branch nomi;
  Git `branch.<nom>.remote` va `branch.<nom>.merge` qiymatlari hali olinmagan.
  Shu sabab kuzatilayotgan tarmoqni taxmin qilib o'zgartirmaymiz.
- PostgreSQL 18 yangi bazani yaratishda `0xC0000005` bilan qulagan.
  Ko'chirishning 3-bosqichi boshlanmagan; oynada dastur SQLite'da qolishi
  yozilgan. Bu natija PostgreSQL/Redis'ga muvaffaqiyatli o'tishni anglatmaydi.
- Kompyuterdagi boshqa PostgreSQL 13 xizmati 5432-portda ishlaydi.
  RestAron uchun tanlangan portlar 5433 va 6380. Boshqa xizmatga tegilmaydi.

## Hozirgi xavfsiz keyingi qadam

`RESTARON_BAZA_TEKSHIRUV_20261207.zip` ni alohida papkaga oching. Ichidagi
`RESTARON_BAZA_DIAGNOSTIKA.bat` ni ishga tushiring. Terminalga buyruq
yozish yoki loyiha papkasiga fayllarni almashtirish shart emas.

BAT faqat Windows ma'lumotlari, Visual C++ x64 versiyasi, postgres/initdb
fayllari versiyasi va SHA256, oxirgi 7 kundagi Application Error yozuvlaridan
xato moduli/versiyasi/kodi va Git branch/remote/merge nomlarini o'qiydi.
Parollar, `.env`, baza tarkibi, remote URL yoki tunnel tokenini chiqarmaydi.
PostgreSQL, initdb va dasturni ishga tushirmaydi; internetga chiqmaydi,
xizmatlarni, Git sozlamasini va bazani o'zgartirmaydi.

Yaratilgan `RESTARON_BAZA_DIAGNOSTIKA_...txt` fayli ish stolida saqlanadi;
ish stoli mavjud bo'lmasa TEMP papkasiga yoziladi. Oyna jurnalning to'liq
manzilini ko'rsatadi. Faqat shu hisobotni dasturchiga yuboring.
Jurnalga ruxsat yetmasa administrator sifatida qayta tekshirish mumkin.
Xato yozuvi topilmasligi PostgreSQL sog'lomligini tasdiqlamaydi.

## Sabab hali tasdiqlanmagan

EnterpriseDB'ning Windows bo'yicha ochiq issue'ida shu exception kodi bilan
Visual C++ runtime yangilanishi yordam bergan holatlar bor. Bu bizdagi
kompyuter uchun tasdiqlangan tashxis emas:
https://github.com/EnterpriseDB/edb-installers/issues/407

Microsoft rasmiy Visual C++ x64 yuklash manzili:
https://aka.ms/vc14/vc_redist.x64.exe

Runtime o'rnatish/Repair alohida qadam; diagnostika uni avtomatik bajarmaydi.
Kompyuterni avtomatik qayta yoqmaydi. PostgreSQL 13 yoki antivirusni
o'chirmang. `C:\RestAronDB\data` papkasini o'chirmang: muvaffaqiyatsiz
o'rnatishdan qolgan holat ko'rib chiqilgach keyingi qadam belgilanadi.
Eski BAT'ni takrorlash bu xatoni tuzatgani isbotlanmagan.

## Lokal tekshiruv

Windows PowerShell 5.1 da haqiqiy bajarilgan regressiya sinovlari:

- XML maydonlaridan xato olish (tilga bog'lanmaydi), boshqa dastur xatosini
  o'tkazib yuborish, ortiqcha maydon/yo'lni chiqarib yubormaslik;
- soxta o'rnatmada `.env`, SQLite va Git fayllari xeshlari o'zgarmasligi,
  postgres/initdb bajarilmasligi va maxfiy qiymatlar chiqmasligi;
- yo'q o'rnatma va o'qilmaydigan Windows jurnalida aniq xabar berish;
- diagnostika va o'rnatish skriptlarini PowerShell 5.1 parserida tekshirish.

Choyxonadagi `0xC0000005` lokal kompyuterda qayta yuz bermadi. Ushbu ZIP
diagnostika uchun; u o'rnatish muammosi tuzatilganini da'vo qilmaydi.
