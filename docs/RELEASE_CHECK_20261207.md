# RestAron — 2026-12-07 tekshirish va yangilash

Holat: lokal tekshiruv yakunlandi, yangilashga tayyor. Quyidagi o‘lchovlar lokal sinovdan olingan;
choyxonadagi kompyuter, Wi-Fi va haqiqiy printerning kafolati emas.

## Ushbu relizdagi o‘zgarishlar

- Admin va ofitsiant oynalarida buyurtma o‘zgarishlarini tez aks ettirish;
  eski javobning yangi holatni bosib ketishiga qarshi versiya tekshiruvi.
- Taomni kamaytirish/o‘chirish effekti, sahifani sakratadigan saqlash yozuvini
  olib tashlash, birinchi Back harakatida chiqish va yuborilmagan taomlar so‘rovi.
- Oshxonaga yuborishdan keyin stollarga qaytish; yangi taom bo‘lmasa avtomatik
  takroriy chek chiqarmaslik. To‘lovdan keyin ortiqcha chek oynasisiz qaytish.
- Oshxona izohini faqat yuborilgan raund uchun arxivlash va muvaffaqiyatli
  yuborilgach tozalash. Saqlash muvaffaqiyatsiz bo‘lsa izoh qoladi.
- Xodimlar tili birinchi kirishda ruscha, keyingi tanlov shu qurilmada akkaunt
  bo‘yicha saqlanadi. Ruscha panelda taom, kategoriya, stol/zona nomlari o‘zbek
  kirilliga o‘tkaziladi. Mijoz menyusining tarjimasi alohida.
- Ofitsiantda stol zonalarini tanlash; mijozdagina ko‘rinadigan “Tavsiya etamiz”.
- Server vaqti bilan stol davomiyligini hisoblash; telefon soati farqidan himoya.
- Cheklar arxivi barcha kunlar bilan ochiladi; tarix va sanalar bo‘yicha qidirish.
  Hisobotlarda smena/davr tanlovi va to‘lovdan keyin avtomatik yangilanish.
- Toshkent vaqti bilan yarim tundan keyin barcha ochiq hisoblar tugagach smenani
  avtomatik yopish. Z-hisobot va audit bir tranzaksiyada saqlanadi; avtomatik
  yopish qog‘ozga chek yubormaydi. Tafsilot: [AUTOMATIC_CASH_SHIFTS.md](AUTOMATIC_CASH_SHIFTS.md).

## Audit davomida tuzatilgan xatolar

1. Ma’lumotlar bazasi ulanishini yopishda bekor qilish signali yutilsa, smena
   workeri cheksiz ishlashda davom etishi mumkin edi. Worker qolgan bekor qilish
   talabini ham tekshiradi. Haqiqiy serverni to‘xtatish holati va alohida
   regressiya testi bilan qayta tekshirildi.
2. Yangilagichning sinov serveri SQLite rejimida ishchi Redis sozlamasini
   meros olishi mumkin edi. Har ikki baza rejimida Redis uzildi, bitta worker
   belgilandi, printer monitoringi va avtomatik smena/maintenance sikllari
   sinov nusxasida o‘chirildi. Asosiy serverning sikllari ishlashda davom etadi.
3. PostgreSQL yangilangan taom satrini boshqa joydan qaytarishi sabab menyudagi
   taomlar joyi almashishi mumkin edi. Kategoriya va taomlar tartibi endi
   `sort_order, id` bilan aniq belgilanadi; tavsiya belgisini o‘zgartirish
   ofitsiant menyusining tartibini almashtirmaydi.
4. Ikki sinovdagi noto‘g‘ri shart ham tuzatildi: Redis testi parolli lokal URL’ni
   ham xavfsiz qabul qiladi va xatoda URL’ni oshkor qilmaydi. Printer startup
   testi 150 ms taxminiy pauza o‘rniga haqiqiy tiklash tugaganini kutadi.

## Tekshiruv dalillari

| Tekshiruv | Natija |
|---|---|
| Backend, PostgreSQL + Redis | 821 o‘tdi; 12 ta SQLite’ga xos holat boshqa rejimda tekshirildi |
| Backend, SQLite yakuniy to‘plam | 817 o‘tdi; bitta QR jarayoni 45 soniyalik muddatdan oshdi; 15 ta PostgreSQL holati boshqa rejimda tekshirildi |
| SQLite QR’ni alohida qayta tekshirish | O‘sha 45 soniyalik cheklov bilan ikki marta o‘tdi; har safar ikki haqiqiy app jarayoni ochildi |
| Windows yangilash/ko‘chirish/qaytarish | 106 o‘tdi, o‘tkazib yuborilgan yo‘q |
| Frontend | 258 o‘tdi; ishlab chiqarish build’i muvaffaqiyatli yig‘ildi |

Ikkala baza to‘plamidagi o‘tkazib yuborilgan testlar kesishmasi bo‘sh:
**833 ta backend holatining har biri kamida bitta mos rejimda o‘tdi**.
Avval bajarilmagan 10 ta Windows/PostgreSQL/Redis holati ham haqiqiy lokal
xizmatlar bilan bajarildi. QR vaqt chegarasi xatosi yashirilmadi: aynan shu
test PostgreSQL to‘plamida va SQLite’da ikkita alohida takrorda o‘tdi;
QR ma’lumoti o‘zgargani haqida xato qayd etilmadi.

Haqiqiy yangi backend eski SQLite bazasining nusxasida ishga tushirildi:
123 ta buyurtma, 89 ta taom, 55 ta arxiv cheki saqlandi. Cheklarning `raw_text`
SHA-256 qiymatlari teng; `integrity_check=ok`, tashqi kalit xatosi yo‘q.
Oldingi commit kodi ham yangi migratsiyadan o‘tgan nusxada muvaffaqiyatli ochildi.
Ikkala yangi ustun qo‘shish orqali kiritiladi; baza almashtirilmaydi.

## Bir vaqtda ishlash yuklamasi

Kompyuter: Windows, Core i3-1305U, taxminan 8 GB RAM. Sinovlar alohida
vaqtinchalik bazalarda, yangi o‘rnatilgan loyiha kutubxonalari bilan bajarildi.
Haqiqiy login sessiyalari, HTTP, WebSocket, oshxona navbati, to‘lov va ESC/POS
TCP qabul qiluvchi emulyatori ishlatildi. Har yuklama ikki marta bajarildi.
Boshqa testlar va build yuklama o‘lchovi paytida ishlatilmadi.

| Baza | Bir vaqtdagi ofitsiantlar | Buyurtma yaratish p95 | Oshxonaga yuborish p95 | To‘lov p95 |
|---|---:|---:|---:|---:|
| SQLite | 10 | 431–494 ms | 492–525 ms | 786–847 ms |
| SQLite | 30 | 1 258–1 807 ms | 2 023–2 419 ms | 2 131–2 396 ms |
| SQLite | 50 | 1 740–2 441 ms | 3 051–3 356 ms | 2 840–3 740 ms |
| PostgreSQL + Redis, 2 server jarayoni | 10 | 658–1 023 ms | 363–452 ms | 582–610 ms |
| PostgreSQL + Redis, 2 server jarayoni | 30 | 1 080–1 480 ms | 678–738 ms | 946–1 101 ms |
| PostgreSQL + Redis, 2 server jarayoni | 50 | 1 717–2 042 ms | 1 053–1 138 ms | 1 445–1 519 ms |
| PostgreSQL + Redis, 2 server jarayoni | 100 | 7 589–8 589 ms | 3 017–3 285 ms | 5 855–10 028 ms |

p95 — shu bosqichdagi so‘rovlarning 95 foizi yetib kelgan vaqt. Bu maksimum
yoki har bir so‘rovga va’da emas. 100 ta bir vaqtdagi katta yuklamada jiddiy
kutish bor. 11–30 ofitsiant uchun PostgreSQL + Redis afzal; SQLite bilan
30 ta bir vaqtdagi oshxona/to‘lov so‘rovida 2 soniyadan oshish kuzatildi.

- SQLite: 180 buyurtma / 180 to‘lov / 720 yakunlangan print job / 720 arxiv /
  720 TCP chek / 180 PDF. Navbatda va fon vazifalarida qolgan: 0.
- PostgreSQL + Redis: 380 buyurtma / 380 to‘lov / 1 520 yakunlangan print job /
  1 520 arxiv / 1 520 TCP chek / 380 PDF. Qolgan navbat/fon vazifasi: 0.
- Ikkala yuklamada HTTP yoki o‘lchov xatosi qayd etilmadi; buyurtma va chek
  sonlari kutilgan natija bilan to‘liq mos. Haqiqiy printerga yuborilmadi.

### Yakuniy kod bilan qo‘shimcha 30 ofitsiantli sinovlar

Og‘ir regressiya testlari tugaganidan keyingi birinchi takrorda kompyuterda
RAM kam va fon CPU yuklamasi yuqori edi. PostgreSQL’da buyurtma yaratish
p95 **7,75–14,63 soniya**, oshxonaga yuborish **3,19–10,40 soniya**,
to‘lov **4,97–8,08 soniya** bo‘ldi. SQLite’da mos ravishda **2,03–2,31**,
**3,55–3,78**, **2,83–3,36 soniya** kuzatildi. Bu sekin natijalar ham dalilda
saqlandi. Sababni faqat kodga yoki faqat bitta fon jarayoniga bog‘lash uchun
dalil yetarli emas; ko‘rsatilgan tezlikka har sharoitda kafolat berib bo‘lmaydi.

So‘ng faqat auditga tegishli eski PostgreSQL/Redis jarayonlari to‘xtatilib,
yangi alohida sinov klasteri yaratildi. Dastur kodi o‘zgartirilmadi, fsync
o‘chirilmadi, foydalanuvchining boshqa ilovalari yopilmadi. Barcha oldingi
testlar tugagan holatda yana ikki marta 30 ofitsiant bilan tekshirildi:

| Baza, yakuniy kod | Yaratish p95 | Oshxonaga yuborish p95 | To‘lov p95 |
|---|---:|---:|---:|
| SQLite | 1 377–1 461 ms | 2 347–2 506 ms | 1 924–2 092 ms |
| PostgreSQL + Redis, 2 jarayon | 1 304–1 984 ms | 869–1 511 ms | 1 208–1 410 ms |

Har qo‘shimcha sinov 60 buyurtma, 240 chek topshirig‘i va 60 PDF bilan
yakunlandi. To‘rtta qo‘shimcha sinovda ham hisoblar, arxiv va TCP qabul
qilingan cheklar mos; qolgan navbat 0. **Oltita mustaqil yuklama ishga
tushirilishida jami 800 buyurtma, 3 200 chek topshirig‘i va 800 PDF tekshirildi.**
Yo‘qolish aniqlanmadi. “30 ofitsiant bilan doim 2 soniyadan kam” sharti
kompyuter resurslari yetishmagan holatda tasdiqlanmadi. Savdo paytida shu
serverda katta testlar yoki boshqa og‘ir ishlarni bajarmaslik kerak.

Lokal xom dalillar `scratch/release_sqlite_load_test_20261207/` va
`scratch/release_pg2_load_test_20261207/` ichida saqlanadi. Ular GitHub’ga
joylanmaydi. `results.json`, `requests.json`, `print_lifecycle.json`,
`network_receipts.json` va dastur fayllarining hash ro‘yxati mavjud.
Qo‘shimcha dalillar `scratch/release_final_*30_test_20261207/`,
`scratch/release_clean_*30_test_20261207/` va
`scratch/design_preview_20261206/audit_final_summary.json` ichida.

## Choyxonada yangilash

GitHub tarmog‘i: **`origin/codex/audit-improvements-20261101`**.

1. Savdo tugagach ochiq hisoblar va printer navbatini tekshiring. Oshxonaga
   yetib bormagan yoki qog‘ozda chiqqani noma’lum cheklarni avval aniqlang.
2. Ushbu relizda yangi yordamchilar ham bor: tayyor yangilash ZIP’ini alohida
   papkaga **Extract All** qiling va undagi `1_YANGILASH.bat` ni oching.
   U ishchi `C:\RestAron` papkasini topadi va kerakli yordamchilarni o‘zi
   joylashtiradi. Internet kerak; administrator ruxsati chiqsa tasdiqlang.
   Oynani tugamaguncha yopmang. Keyingi odatiy yangilashlarda ishchi
   `C:\RestAron\RESTARON_YANGILASH.bat` ni ishlatish mumkin.
3. `YANGILASH TUGADI`, yangi commit va yakuniy kodni tekshiring: **0** —
   lokal/domen tekshiruvi o‘tdi; **2** — lokal ishladi, domen tasdiqlanmadi;
   **1** — xato, oynadagi aniq sababni tekshiring. Kod 1 bo‘lsa savdoni
   boshlashdan oldin tiklangan/ishlayotgan server holatini aniqlash kerak.
4. `http://localhost:8000` ni ochib **Ctrl+F5** bosing; telefonda sahifani
   yangilang. Hisobot, eski arxiv va xodim kirishini tekshiring.
5. Bitta kichik haqiqiy sinov buyurtmasini oshxonaga yuborib, qog‘oz chiqishi,
   stolga qaytish, narxni o‘zgartirish, to‘lov, kassa cheki va arxivini ko‘ring.

Yangilagich kodni avval alohida tayyorlaydi, baza nusxasida ochib ko‘radi va
zaxira oladi. Ishchi `.env`, baza, uploads va printer/Cloudflare sozlamalarini
dasturchining nusxasi bilan almashtirmaydi. Ustun migratsiyalari server
boshlanishida bajariladi. Jurnal: `backups/updates/<sana>/update.log`.
Zaxira va maxfiy sozlamalarni Telegram yoki ommaviy chatga yubormang.

**Oddiy yangilash BAT’i SQLite’ni PostgreSQL’ga o‘zi ko‘chirmaydi.**
PostgreSQL + Redis’ga birinchi marta o‘tish kerak bo‘lsa, yangilangandan keyin
shu loyiha ichidagi `RESTARON_TOLIQ_ORNATISH.bat` ni savdo tugagan paytda
oching. U alohida PostgreSQL/Redis o‘rnatish, SQLite nusxasini ko‘chirish va
solishtirish, konfiguratsiyani almashtirish bosqichlarini bajaradi. Ekrandagi
natijani kuting. Bu amaliyot choyxona kompyuterida masofadan bajarilmadi.
Allaqachon PostgreSQL ishlayotgan bo‘lsa bazani qayta ko‘chirish shart emas.

Yangi yangilash yordamchilari zarur bo‘lsa, tayyor ZIP paketini alohida
papkaga oching va `1_YANGILASH.bat` ni ishga tushiring. `2_FAQAT_TEKSHIRISH.bat`
paket va papkani tekshiradi; bu tugma to‘liq yangilash yoki printer sinovi emas.

## Qolgan amaliy chegaralar

Muhandislik bahosi: **80/100 — joyidagi printer/Wi-Fi sinovi sharti bilan
ishga tushirish mumkin**. Bu test qamrovi foizi yoki statistik kafolat emas.
Masofadagi CI natijasi va haqiqiy qog‘oz chiqishi tasdiqlanmagan.
Topilgan lokal nosozliklar tuzatilib, qayta tekshirishdan o‘tkazildi.

- Qog‘oz tugashi, printer uzilishi, Windows spooler, choyxonaning Wi-Fi/routeri,
  elektr uzilishi va uning aniq kompyuteri bu masofadagi lokal sinov bilan
  tasdiqlanmaydi. Ochilishdan oldin yuqoridagi haqiqiy qog‘oz sinovi kerak.
- Print job’ning TCP/spoolerga topshirilgani qog‘oz chindan chiqqanini
  isbotlamaydi. Noaniq topshirilgan chekni tekshirmasdan avtomatik takrorlash
  dublikat chiqarishi mumkin; qayta chiqarish arxivdan aniq chek uchun qilinadi.
- Saqlangan baza bo‘lsa tarix qoladi. Avval hech yozilmagan yoki o‘chirilgan
  tarixni dastur taxmin qilib qayta yaratmaydi. 3 yillik saqlash uchun zaxira,
  yetarli disk va arxiv siyosatini saqlash ham kerak.
- “100% xatosiz, hech qachon kutish bo‘lmaydi” degan kafolat berilmaydi.
  Ishga tushirish qarori yuqoridagi tekshirilgan dalillar va joyidagi sinovga tayanadi.
