# To'liq o'rnatish BAT tuzatishi — 2026-12-08

`RESTARON_TOLIQ_ORNATISH.bat` endi eski upstreamga to'g'ridan-to'g'ri
yangilamaydi. U alohida vaqtinchalik yangilash paketini tayyorlaydi va
SHA256 bilan tekshiriladigan audit-tarmoq yangilagichidan foydalanadi.
Mavjud baza/menyu zaxirasi, to'g'ri target va minimal commit tekshiruvi
saqlanadi. Ishlayotgan BAT/script yangilanishda almashtirilsa ham,
bajarilayotgan paketning nusxasi o'zgarmaydi.

Yangilash va baza ishlari uchun ikki alohida nusxadagi mantiq qolmadi:
paketdagi `3_POSTGRESQL_REDIS_GA_OTISH.bat` ham xuddi shu to'liq o'rnatish
vositasining baza bosqichidan foydalanadi.

## Ishlatish

1. Savdo tugagach `RESTARON_YANGILASH_20261208.zip` ni alohida papkaga oching.
2. `1_YANGILASH.bat` bilan yangi kodni o'rnating. Bu SQLite bazasini
   PostgreSQL'ga almashtirmaydi; tuzatilgan to'liq BAT ham loyiha ichiga keladi.
3. PostgreSQL/Redis'ga o'tish kerak bo'lsa loyiha papkasidagi
   `RESTARON_TOLIQ_ORNATISH.bat` ni bosing va `ha` yozing.
   Yoki ZIP ichidagi `3_POSTGRESQL_REDIS_GA_OTISH.bat` ni ishlating.
   Ikkalasini bir paytda ochmang.
4. Visual C++ yangilanishi Windows restartini talab qilsa, xabardagi
   ko'rsatmani bajaring. Restart avtomatik bajarilmaydi; baza ko'chirish
   o'rnatish tayyor bo'lmaguncha boshlanmaydi.
5. Oxirida `TAYYOR: ishchi PostgreSQL, Redis va lokal server tekshirildi`
   chiqishi kerak. So'ng bitta kichik buyurtmaning oshxona va to'lov
   cheklarini haqiqiy printerda sinang.

`RESTARON_TOLIQ_ORNATISH.bat -CheckOnly` faqat loyiha/paket/targetni
tekshiradi. U savdo ma'lumotlarini yoki Git trackingni o'zgartirmaydi va
GitHub kirishi, migratsiya, xizmatlar yoki printerni to'liq sinamaydi.
Yangilash nusxasi TEMP papkasida tayyorlanadi.

## Xatolarni boshqarish

- Baza o'rnatish muvaffaqiyatsiz bo'lsa ko'chirish boshlanmaydi.
- Baza bosqichi yangilagich bilan bir lock faylini ishlatadi: parallel
  yangilash yoki ikkinchi to'liq o'rnatish shu vaqtda boshlanmaydi.
- PostgreSQL oldindan tanlangan bo'lsa eski SQLite qayta ko'chirilmaydi.
- Ko'chirish xatosida tekshirmasdan “SQLite da qoldi” deb aytmaydi.
  Konfiguratsiya almashtirilgan bo'lishi mumkin; `backups\p7` jurnali kerak.
- “Tayyor” uchun ishchi `.env`, PostgreSQL jadvallari, parolli Redis PING
  va lokal serverning haqiqiy baza turi tekshiriladi. `.env` PostgreSQL
  bo'lib, eski SQLite serveri hali ishlab turgan holat rad etiladi.
- `/health` faqat baza turining nomini qo'shadi; ulanish URL/parol bermaydi.
- Tekshirish vositasi baza yoki konfiguratsiyaga yozmaydi; tashqi domen
  javobi PostgreSQL tasdig'iga shart qilib qo'yilmaydi.

## Bajarilgan tekshiruvlar

- 70 ta Windows/paket/target/yakuniy tekshiruv testi o'tdi; parallel lock
  haqiqiy PowerShell va Python jarayonlari bilan ham tekshirildi.
- Haqiqiy CMD BAT bajarilishi: 0/1/2 kodlari, bo'sh joy, `&` va qavsli
  papka nomlari, bajarilish paytida BAT almashtirilishi tekshirildi.
- Haqiqiy BAT -> PowerShell -> alohida yig'ilgan paket `CheckOnly` oqimi
  ishladi; loyiha fayllari, SQLite va Git config xeshlari o'zgarmadi.
- Alohida child-process sinovlari o'rnatish/ko'chirish/tekshiruv xatosida
  keyingi bosqich boshlanmasligini tekshirdi. Bu sinovlarda haqiqiy savdo
  bazasi va Windows xizmatlari ishlatilmadi.
- Baza turi/konfiguratsiya parseri, eski SQLite serverining rad etilishi,
  Redis va tayyorlik xatolari, maxfiy URL chiqmasligi tekshirildi.
- Backend `/health` va texnik xizmatning 3 ta testi o'tdi.

Oldingi PostgreSQL 18.7/Redis native o'rnatish sinovi alohida test papkasida
bajarilgan. Choyxonadagi Windows xizmatlari, UAC oynasi va qog'oz printer
bilan yakuniy o'rnatish hali qayta sinovdan o'tmagan. Barcha mumkin bo'lgan
Windows yoki qurilma nosozliklari yo'q degan kafolat berilmaydi.
