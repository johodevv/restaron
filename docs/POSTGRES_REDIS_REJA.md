# PostgreSQL va Redis'ga o'tish rejasi

Holat (2026-12-05): P0 o'lchovi va P1 (testlar PostgreSQL'da) bajarildi, natijalari pastda. P1 da PostgreSQL'ga
xos 3 ta ilova xatosi tuzatildi. SQLite'da faqat chekdagi miqdor yozuvi tegildi (butun son hech qachon «2.0»
bo'lib chiqmaydi); qolgan ishlash o'zgarmagan. Har bir bosqich egasining alohida ruxsati bilan boshlanadi.

## Qisqa javob

- **Tezlik qayerdan keladi.** Hozir SQLite'da bir vaqtda faqat bitta yozuv bo'ladi: hamma «Oshxonaga», «To'lov»
  navbatda turadi (`get_db` dagi yozuv navbati + `BEGIN IMMEDIATE`). O'lchovlarda kutishning katta qismi shu
  navbatda edi. PostgreSQL'da har xil stollarning yozuvlari bir-birini kutmasligi mumkin — tezlashish asosan
  shundan. **Lekin** (P1 da topildi): hozirgi kod PostgreSQL'da ham har bir yozuv so'rovini butun restoran
  bo'yicha bitta qulf bilan navbatga qo'yadi. Bitta choyxona uchun bu yana o'sha bitta navbat — shu qulf
  toraytirilmasa PostgreSQL deyarli tezlashtirmaydi. P1b da toraytirildi: endi ochish, qo'shish, oshxona va
  to'lov har xil stollarda parallel ishlaydi (pastda P1b natijasi).
- **Redis o'zi tezlashtirmaydi.** U faqat server bir nechta jarayonda (worker) ishlaganda kerak: jarayonlar
  orasida WebSocket xabarlari, printer navbati va qulflarni bo'lishish uchun. Shuning uchun Redis — ikkinchi
  bosqich, va faqat PostgreSQL'ning o'zi yetmasa.
- **Tezlashish va'da qilinmaydi, o'lchanadi.** Har bosqichdan keyin bir xil yuklama sinovi (10 / 30 / 50
  ofitsiant). Natija yaxshilanmasa, keyingi bosqichga o'tilmaydi.
- **AliPoster PostgreSQL'da** — u minglab restoranlar xizmat qiladigan bulut tizimi. Bizda bitta choyxona,
  bitta kompyuter; foyda bor, lekin AliPoster miqyosidagi sabablar bilan emas.

## Docker kerakmi?

**Choyxona kompyuterida — yo'q, tavsiya qilinmaydi.**

| Sabab | Izoh |
|---|---|
| Xotira | Choyxona kompyuteri Windows 10, 8 GB RAM. Docker Desktop WSL2 virtual mashinasini ishga tushiradi; u odatda bir necha GB xotira oladi. |
| Avtomatik ishga tushish | Server hozir kompyuter yonishi bilan SYSTEM vazifasi sifatida turadi (`RESTARON_AVTO_SERVER.bat`). Docker Desktop esa foydalanuvchi Windows'ga kirgandan keyin ishga tushadi — tok o'chib yonsa server o'zi turmay qolishi mumkin. |
| Printerlar | Windows nomi bilan ulangan (USB) printerlarga konteyner ichidan chiqib bo'lmaydi. |
| Qo'llab-quvvatlash | Yana bitta dastur, uning yangilanishlari va xatolari. Masofadan (AnyDesk) tuzatish qiyinlashadi. |
| Eski fayl | Loyihadagi `docker-compose.yml` eski: unda Redis yo'q, printer va zaxira tizimi hisobga olinmagan. |

Buning o'rniga PostgreSQL Windows'ning o'z xizmati sifatida o'rnatiladi (rasmiy Windows o'rnatuvchisi bor):
kompyuter yonishi bilan ishlaydi, faqat shu kompyuterdan ulanishga ruxsat beriladi.

Dasturchi kompyuterida Docker'ni faqat sinov uchun ishlatish mumkin (ixtiyoriy).

**Redis haqida:** Redis'ning rasmiy Windows versiyasi yo'q. Variantlar: Redis bilan mos Windows xizmatlari
(masalan Memurai yoki Microsoft Garnet) yoki WSL ichidagi Redis. Qaysi biri ishonchli va litsenziyasi mos —
5-bosqichda sinab, keyin tanlanadi.

## Koddagi hozirgi holat

Tayyor qismlar:
- PostgreSQL drayveri (`asyncpg`), ulanishlar puli, qator qulflari (`with_for_update`), takroriy so'rov
  himoyasi va bir qancha joyda PostgreSQL uchun alohida yo'l bor.

O'zgartirish kerak bo'lgan joylar:
- **Testlar faqat SQLite'da ishlaydi** (`tests/conftest.py`). 791 ta testning PostgreSQL'da o'tishi tekshirilmagan.
- **Zaxira faqat SQLite uchun.** PostgreSQL'ga ulansa soatlik zaxira xato beradi
  (`maintenance.py`: «PostgreSQL requires an externally configured pg_dump backup»). Tiklash to'plami, baza
  sog'ligi tekshiruvi va ta'mirlash vositalari ham SQLite fayliga yozilgan (`tools/backup_db.py`,
  `tools/recovery_bundle.py`, `tools/check_data_health.py` va boshqalar).
- **SQLite'ga xos joylar:** yozuv navbati va `BEGIN IMMEDIATE`, JSON ustunlarini yangilash
  (`kitchen_history.py`), kirill/lotin qidiruvi (`unicode_casefold`), foydalanuvchi ID'lari, eski ustunlar
  migratsiyasi (`database.py`).
- **Server bitta jarayonga bog'langan.** WebSocket xabarlari, printer navbati, printer holati va texnik xizmat
  bitta jarayon xotirasida. PostgreSQL'da ham ikkinchi worker ishga tushmaydi (`instance_guard.py`).
  Redis aynan shu joy uchun kerak bo'ladi.

## Bosqichlar

| # | Ish | Model | Natija |
|---|---|---|---|
| P0 | **O'lchov va ma'lumot.** Hozirgi SQLite bilan 10/30/50 ofitsiant yuklama sinovi (shu kompyuterda, alohida nusxada). Egasidan: choyxona kompyuteri protsessori, disk turi (SSD/HDD), Windows nashri, tig'iz paytda nechta ofitsiant ishlashi, qaysi amal sekin tuyuladi. | Sonnet | Taqqoslash uchun boshlang'ich raqamlar; qabul mezoni kelishiladi (masalan, 30 ofitsiantda p95 ≤ 1 s). |
| P1 | **PostgreSQL'da testlar.** Dasturchi kompyuterida PostgreSQL; hamma testlar SQLite'da ham, PostgreSQL'da ham ishlaydi. Farqlar tuzatiladi (JSON, qidiruv, qulflash tartibi, ID'lar, vaqt). Pul, chek, smena testlari ikkala bazada o'tishi shart. | Opus | 791 test ikkala bazada o'tadi. |
| P1b | **Restoran qulfini toraytirish** (P1 da topildi). Hozir PostgreSQL'da har bir yozuv so'rovi butun restoran bo'yicha `pg_advisory_xact_lock` oladi va uni so'rov oxirigacha ushlaydi — bitta choyxonada bu SQLite'dagi bitta navbatning o'zi. Qulf faqat butun restoranga tegadigan amallarda (stol ko'chirish/birlashtirish, smena yopish va shu kabi) qoladi; boshqa amallar o'z stol va buyurtma qatorlarini qulflaydi. Parallel testlar (ikki to'lov, ikki ko'chirish, ikki Z) PostgreSQL'da qayta tekshiriladi. | Opus | Har xil stollar bir-birini kutmaydi; pul va chek testlari ikkala bazada o'tadi. |
| P2 | **Zaxira va tiklash.** Soatlik `pg_dump`, zaxirani vaqtinchalik bazaga tiklab tekshirish, kunlik to'plam, saqlash muddati, sog'liq tekshiruvi PostgreSQL uchun. | Opus | Zaxira o'z-o'zidan olinadi va tiklab ko'rilgan. |
| P3 | **Ko'chirish vositasi (SQLite → PostgreSQL).** Har bir jadval ko'chiriladi; qatorlar soni, savdo, naqd/karta/qarz, smena summalari ikkala bazada solishtiriladi; ID hisoblagichlari to'g'rilanadi. Haqiqiy zaxiraning nusxasida faqat lokal sinaladi. | Opus | Farqsiz ko'chirish hisoboti. |
| P4 | **Taqqoslash yuklamasi.** P0 dagi sinov PostgreSQL bilan, bitta jarayonda. | Sonnet | Raqamlar. **Qaror nuqtasi:** sezilarli tezlashmasa — to'xtaymiz, choyxona SQLite'da qoladi. Yetarli bo'lsa — P5 shart emas. |
| P5 | **Redis va bir nechta worker** (egasi so'radi: P4 natijasidan qat'i nazar qo'shib sinaladi; choyxonada yoqish-yoqmaslikni egasi o'lchov natijasi bilan hal qiladi). WebSocket xabarlari Redis orqali; printer navbati, printer holati va texnik xizmat faqat bitta jarayonda; qulflar va takroriy so'rov himoyasi umumiy. Redis o'chib qolsa server ishlashda davom etadi, ekranlar qayta yuklanib to'g'rilanadi. | Opus | Yana yuklama sinovi; printerga ikki marta chiqmasligi isbotlanadi. |
| P6 | **Windows o'rnatish paketi.** PostgreSQL xizmatini o'rnatish va sozlash skripti (parol `.env` da, faqat shu kompyuterdan ulanish), server undan keyin ishga tushadi, `RESTARON_TEKSHIRISH.bat` PostgreSQL'ni ham tekshiradi; P5 bo'lsa Redis xizmati ham. Toza Windows 10 da sinov (virtual mashina). | Sonnet | Bir tugma bilan o'rnatish va tekshirish. |
| P7 | **Choyxonada o'tish** (egasi bilan, ish vaqtidan tashqarida). SQLite zaxirasi → o'rnatish → ko'chirish → summalarni solishtirish → sinov buyurtmasi va chek → ish boshlash. | Opus | Choyxona PostgreSQL'da. |

## P0 natijasi: hozirgi SQLite tezligi (2026-12-05)

Vosita: `tools/acceptance_load.py --counts 10,30,50 --repeats 3 --printer-mode loopback`. Har ofitsiant alohida
login va WebSocket bilan: stol ochadi, taom qo'shadi, oshxonaga yuboradi, hisobni yopadi (har buyurtmada 4 chek).
Alohida sinov bazasi (`scratch/p0_sqlite2_test_20261205`), printerlar shu kompyuterdagi taqlid; Wi-Fi va
haqiqiy printer yo'q. Kompyuter: Intel i3-1305U, 7,7 GB RAM (sinov paytida bo'sh 0,7–0,85 GB), SSD.

**Hisob to'g'ri:** 270 buyurtma, 16 335 000 so'm (hammasi naqd), 1080 chek ishi va 1080 chek printer
taqlidiga yetib bordi, arxiv 1080, PDF 270; baza butun (integrity ok), xato 0.

p95 — so'rovlarning 95 foizi shu vaqtdan tez (millisoniya, 3 raund oralig'i):

| Ofitsiant | Stol ochish | Taom qo'shish | Oshxonaga | Ekranlar | Hisobni yopish |
|---:|---:|---:|---:|---:|---:|
| 10 | 283–325 | 218–306 | 460–540 | 372–414 | 388–471 |
| 30 | 889–1 259 | 637–948 | 1 407–1 861 | 871–1 338 | 1 219–1 514 |
| 50 | 1 426–1 877 | 1 252–1 438 | 3 133–3 267 | 1 541–2 251 | 2 239–2 721 |

**Vaqt qayerga ketadi** (sinovning og'ir yarmi, asosan 50 ofitsiant; har bir yozuv so'rovi o'lchangan):

| Amal | Jami, mediana | Navbatda kutish, mediana | O'z ishi, mediana | Navbatning ulushi |
|---|---:|---:|---:|---:|
| Stol ochish | 898 ms | 849 ms | 31 ms | 93 % |
| Taom qo'shish | 716 ms | 636 ms | 24 ms | 92 % |
| Oshxonaga | 2 341 ms | 2 299 ms | 26 ms | 99 % |
| Hisobni yopish | 1 415 ms | 1 371 ms | 25 ms | 96 % |

Xulosa: har bir amalning o'zi 25–30 ms; qolgan vaqt — SQLite'ning yagona yozuv navbatida kutish. Bitta yozuvchi
soniyasiga taxminan 35–40 yozuvni o'tkazadi; ofitsiant ko'payishi bilan navbat uzayadi. PostgreSQL aynan shu
navbatni olib tashlaydi, shuning uchun P4 da sezilarli farq kutish uchun asos bor. Lekin PostgreSQL'da har bir
amalning o'zi biroz sekinroq bo'lishi mumkin (alohida xizmat bilan aloqa) — farqni faqat P4 o'lchovi aytadi.

**Taklif qilinadigan qabul mezoni (P4 uchun, egasi tasdiqlaydi):** xato 0 va hisob to'g'ri; 30 ofitsiantda
hamma amallar p95 ≤ 1 s; 50 ofitsiantda ≤ 2 s. Hozir SQLite 30 ofitsiantda 0,6–1,9 s, 50 da 1,3–3,3 s.

**Sinov vositasi tuzatildi:** server S1 dan beri chekdan oldin va keyin printer holatini o'sha ulanishda
so'raydi; vositadagi printer taqlidi buni bilmagani uchun chekni sanamay «hisob mos emas» deb to'xtardi
(birinchi o'lchov, `scratch/p0_sqlite_test_20261205`: savdo va cheklar to'g'ri, faqat taqlid sanog'i 0).
Taqlid endi holat savollariga javob berib, chekni ham sanaydi.

**Egasidan hali kerak:** choyxona kompyuterining protsessori va disk turi, Windows nashri (Home/Pro), tig'iz
paytda bir vaqtda nechta ofitsiant ishlaydi, qaysi amal sekin tuyuladi.

## P1 natijasi: testlar PostgreSQL'da (2026-12-05)

Sinov serveri: PostgreSQL 18.7, rasmiy EDB ZIP (SHA-256 va EnterpriseDB imzosi tekshirilgan), scratch papkasida,
faqat `127.0.0.1:55432`, Windows xizmati sifatida o'rnatilmagan. Testlar shunday yuradi:

```
RESTARON_TEST_POSTGRES=postgresql://postgres:<parol>@127.0.0.1:55432/postgres  pytest tests
```

Har yugurishda vaqtinchalik `restaron_test_…` bazasi yaratiladi va oxirida o'chiriladi; manzil faqat shu
kompyuter bo'lishi mumkin. O'zgaruvchi berilmasa testlar avvalgidek SQLite'da.

**Birinchi yugurish:** 791 dan 730 tasi o'zgarishsiz o'tdi, 61 tasi yiqildi. Sabablari:

| Soni | Sabab | Nima qilindi |
|---:|---|---|
| 31 | Test vositasi ilovani boshqa event loop'da ishlatadi, asyncpg ulanishi esa bitta loop'ga bog'langan (faqat testda; ilovada bunday joy yo'q) | PostgreSQL testlarida har so'rovga yangi ulanish |
| 9 | Test ma'lumotida buyurtma raqami 20 belgidan uzun (SQLite uzunlikni tekshirmaydi) | Test raqamlari qisqartirildi |
| 3 | **Ilovadagi xato:** oshxona chekida «2.0 та» (PostgreSQL miqdorni kasr son qaytaradi) | `quantity_text`: «2 та», «0.5 та»; oddiy va chiroyli chek, mijoz cheki |
| 1 | **Ilovadagi xato:** to'lovlar hisobotida jami va qatorlar har xil paytdagi holatni ko'rsatishi mumkin (to'lov o'rtada yozilsa) | PostgreSQL'da o'qish so'rovi bitta snapshot'da (`REPEATABLE READ`), SQLite'dagidek |
| 1 | **Ilovadagi xato:** hisobotda kirillcha qidiruv katta-kichik harfni farqlaydi (`lower()` baza lokaliga bog'liq) | `pg_c_utf8` bilan (PostgreSQL 17+ talab qilinadi) |
| 12 | SQLite'ning o'ziga xos testlari: fayl zaxirasi, tiklash to'plami, SQLite ta'mirlash vositalari, `PRAGMA`/`EXPLAIN QUERY PLAN`, yozuv navbati | `sqlite_only` belgisi; PostgreSQL'da o'tkazib yuboriladi. Zaxira testlari P2 da PostgreSQL uchun yoziladi |
| 4 | Testlar SQLite'ga xos yo'l bilan yozilgan (navbat vaqti, SQL soni, ID o'zgartirish, sana) | Testlar ikkala bazaga moslashtirildi |

**Yakuniy yugurish:** PostgreSQL'da 780 o'tdi, 12 tasi SQLite'ga xos deb o'tkazib yuborildi, 0 xato; SQLite'da
792 o'tdi (yangi test bilan); ildiz testlari 85.

**Muhim topilma — restoran qulfi.** PostgreSQL'da har bir yozuv so'rovi (taom qo'shish, oshxonaga, to'lov…)
kirishda `pg_advisory_xact_lock(73411, restoran)` oladi va uni so'rov tugaguncha ushlaydi. Bitta choyxona
bo'lgani uchun bu SQLite'dagi yagona navbatning aynan o'zi — PostgreSQL'ga o'tilsa ham P0 dagi 92–99 % kutish
qoladi. Yechim P1b: qulfni faqat butun restoranga tegadigan amallarga qoldirish. Bunga e'tibor talab qiladigan
joylar: buyurtma raqami (hozir son bo'yicha beriladi — qulfsiz ikki buyurtma bir xil raqam olishi mumkin),
stol ko'chirish/birlashtirish, smena yopish, ombor. 25 ta faylda qator qulflari (`lock_rows`) allaqachon bor.

**PostgreSQL'da bir buyurtma ochish** 24 o'rniga 29 ta SQL so'rov (restoran qulfi, qator qulflari va qayta
tekshiruv, savepoint) — mahalliy serverda har biri millisoniyadan kam.

**P3 uchun eslatma** (P3 da hal qilindi — ko'chirish vositasi buni yozishdan oldin tekshiradi): SQLite matn uzunligi chegarasini tekshirmaydi. Choyxona bazasida chegaradan uzun yozuv
bo'lsa, PostgreSQL'ga ko'chirishda xato beradi — ko'chirishdan oldin tekshiriladi.

**Choyxona o'rnatmasi uchun (P6):** PostgreSQL 17 yoki yangiroq (`pg_c_utf8` uchun) va vaqt mintaqalari
bazasi (`Asia/Tashkent`) — EDB Windows paketida bor.

## P1b natijasi: restoran qulfi toraytirildi (2026-12-05)

Faqat PostgreSQL'ga tegishli; SQLite yo'li o'zgarmadi (u yerda yozuvlar baribir bitta navbatda).

**Qanday ishlaydi.** Restoran qulfi (`73411`) endi ikki xil:

| Amal | Restoran qulfi | Qo'shimcha |
|---|---|---|
| Buyurtma ochish (`waiter-create`), taom qo'shish (`add-items`), oshxonaga yuborish (`send-to-kitchen`), to'lov (`checkout`) | **umumiy** — bir-biri bilan parallel | o'z **stol qulfi** (`73413`, stol raqami bo'yicha): bir stolda baribir navbat bilan |
| Qolgan hamma yozuvlar (Z-hisobot, stol ko'chirish/birlashtirish, chek bo'lish, admin tahrirlari…) | **yakka** — avvalgidek butun restoran | umumiy qulfdagilar tugashini kutadi, keyingilar uni kutadi |

Ro'yxat `app/core/tenant.py` dagi `TABLE_SCOPED_WRITES`; stol qulfi `app/core/transactions.py` dagi
`lock_table_keys`. Stol qulfi stol va uning hisoblaridagi har qanday qator qulfidan **oldin** olinadi
(`lock_rows` buni o'zi qiladi), shuning uchun bir stoldagi amallar qatorlarni qaysi tartibda qulflashidan
qat'i nazar bir-birini tiqib qo'ymaydi (deadlock yo'q).

**Tahlilda topilgan va tuzatilgan xavflar** (eski yagona qulf ularni yashirib turgan):

| # | Xavf | Tuzatish |
|---|---|---|
| 1 | Kassir/admin stol ochganda qulflar teskari tartibda (avval stol, keyin hisob), ofitsiant esa aksincha — bir stolda ikkisi to'qnashsa deadlock | Hamma yo'l avval stol qulfini oladi |
| 2 | Taom hisoblagichi (`menu_items.total_ordered`) o'qib-yozib yangilanardi — ikki stol bir taomni birga buyurtma qilsa, son yo'qoladi; taomlar teskari tartibda bo'lsa deadlock | `total_ordered + n` bitta SQL bilan, taom ID tartibida (`count_ordered_dishes`) |
| 3 | Ombor yoqilgan bo'lsa, to'lov restoran qatorini `FOR UPDATE` bilan qulflaydi; buyurtma/chek qo'shish shu qatorga havola qilgani uchun ikki to'lov bir-birini kutib qolishi mumkin edi | Qator qulflari `FOR NO KEY UPDATE` (o'zi yozadigan qatorni himoya qiladi, havola qiluvchi yozuvlarni to'smaydi) |
| 4 | Bir xil so'rov ikki marta kelishi (idempotency) | Tekshirildi — kalit `INSERT … ON CONFLICT` bilan band qilinadi, PostgreSQL ikkinchisini birinchisi tugaguncha kuttiradi. O'zgartirish kerak emas |
| 5 | Buyurtma raqami | Tekshirildi — raqam buyurtma ID'sidan olinadi (`#R1-0042`), takrorlanmaydi. P1 dagi xavotir noto'g'ri edi |

**Yangi testlar** (`tests/test_table_scoped_locks.py`):
- 8 ta stolda bir vaqtda ochish → taom qo'shish → oshxona → to'lov, taomlar har xil tartibda, ombor o'chiq va
  yoqiq: har bir hisob summasi, to'lov va taom hisoblagichlari aniq; ochiq hisob qolmaydi. PostgreSQL'da
  ketma-ket 8 marta (ombor yoqiq holati 3 marta) o'tkazildi — deadlock ham, xato ham yo'q.
- Bitta stolga bir vaqtda 6 ta ochish → bitta hisob, 6 ta taom (ikkala bazada).
- Restoran umumiy qulfda turganda 4 ta tez amal o'tadi, xizmat haqini o'zgartirish (yakka) esa kutadi.

**Yakuniy yugurish:** PostgreSQL'da 784 o'tdi, 12 tasi SQLite'ga xos deb o'tkazib yuborildi, 0 xato
(server logida deadlock yo'q); SQLite'da 795 o'tdi, 1 tasi (PostgreSQL qulf testi) o'tkazib yuborildi;
ildiz testlari 85.

**Narxi:** PostgreSQL'da buyurtma ochish 29 o'rniga 30 SQL (stol qulfi). Bir stoldagi amallar avvalgidek
navbatda; farq — har xil stollar endi bir-birini kutmaydi.

**Hali qilinmagan:** tezlik o'lchovi (yuk testi PostgreSQL bilan) — P4 da. Fon jarayonlari (printer
navbati) restoran qulfini umuman olmaydi — bu P1b dan oldin ham shunday edi; P4 yuk testida kuzatiladi.

## P2 natijasi: PostgreSQL zaxirasi va tiklash (2026-12-05)

Yangi vosita: `backend/tools/pg_backup.py`. SQLite zaxirasi o'zgarmadi.

**Har soatda** (server ichidagi texnik xizmat va `RESTARON_ZAXIRA_JADVAL.bat` vazifasi — ikkalasi ham):
1. Bitta izchil holatdan (snapshot) `pg_dump` olinadi: `zaxira/restaron_YYYYMMDD_HHMM_….dump`.
2. Aynan shu holatda har bir jadvalning qatorlar soni va barcha qatorlarning nazorat yig'indisi (SHA-256)
   yoziladi: yonidagi `….dump.json` faylga. Unda rasm havolalari ro'yxati ham bor; parol yo'q.
3. Zaxira **vaqtinchalik bazaga tiklanadi**, o'sha son va yig'indilar qayta hisoblanadi va solishtiriladi,
   so'ng vaqtinchalik baza o'chiriladi. Mos kelmasa — fayl `XATO_` bilan qoldiriladi va xato holatga yoziladi.
4. Saqlash muddati SQLite'dagidek: 48 soat — hammasi, 14 kungacha — kuniga bittasi, eskisi o'chadi. O'chirishdan
   oldin fayl yig'indisi tekshiriladi; o'zgargan fayl o'chirilmaydi.
5. `BACKUP_EXTRA_DIR` bo'lsa, zaxira o'sha papkaga ham ko'chiriladi va baytma-bayt tekshiriladi (u yerda ham
   saqlash muddati).

**Kuniga bir marta** — to'liq to'plam (`zaxira/full_…`): tekshirilgan zaxira + rasmlar + chek PDF'lari +
`.env`. Zaxiradagi har bir rasm havolasining fayli to'plamda borligi tekshiriladi.

**Tiklash** (`backend/tools/restore_db.py`, PostgreSQL bazada o'zi shu yo'lni tanlaydi): faqat tiklab
tekshirilgan zaxiralar ro'yxatda. Tanlangan zaxira yangi bazaga tiklanadi va tekshiriladi, keyin asosiy nomni
oladi. **Eski baza o'chirilmaydi** — `<nomi>_oldingi_<vaqt>` nomi bilan qoladi. Server ishlab turgan bo'lsa
(bazaga boshqa ulanish bor) tiklash rad etiladi: "Avval RestAron serverini to'xtating".

**Sozlama:** `PG_BIN_DIR` — `pg_dump`/`pg_restore` papkasi. Berilmasa PATH, keyin `C:\Program Files\PostgreSQL\…\bin`
dagi eng yangi versiya. Versiya serverdan eski bo'lsa zaxira olinmaydi. Ilova foydalanuvchisiga vaqtinchalik baza
yaratish huquqi (CREATEDB) kerak — P6 o'rnatish skriptida beriladi.

**Testlar** (`backend/tests/test_pg_backup.py`): zaxira tiklanib mos kelishi; o'zgartirilgan zaxira rad etilishi;
boshqacha tiklangan zaxira `XATO_` bo'lib qolishi; to'liq soatlik sikl (zaxira, qo'shimcha papka, kunlik to'plam,
rasm yo'qolsa to'plam rad etiladi); tiklashda eski bazaning saqlanishi va server ulanganda rad etilishi; saqlash
muddati. PostgreSQL'da ikki marta ketma-ket o'tdi.

**Yakuniy yugurish:** PostgreSQL'da 790 o'tdi, 12 tasi SQLite'ga xos deb o'tkazib yuborildi, 0 xato; sinovdan
keyin vaqtinchalik baza qolmadi. SQLite'da 796 o'tdi, 6 tasi (PostgreSQL'ga xos) o'tkazib yuborildi; ildiz
testlari 85.

**Hali qilinmagan:** `RESTARON_TEKSHIRISH.bat` dagi zaxira tekshiruvi PostgreSQL uchun — P6 da.

## P3 natijasi: SQLite → PostgreSQL ko'chirish vositasi (2026-12-05)

Vosita: `backend/tools/sqlite_to_postgres.py`.

```
python tools/sqlite_to_postgres.py --sqlite <SQLite zaxira fayli> --check-only
python tools/sqlite_to_postgres.py --sqlite <SQLite zaxira fayli> [--allow-legacy]
```

Qayerga: `.env` dagi `DATABASE_URL` (yoki `--target-env` bilan boshqa o'zgaruvchi). Parol buyruq qatoriga
yozilmaydi. Faqat shu kompyuterdagi va **bo'sh** PostgreSQL bazaga yozadi; yozuvi bor bazani rad etadi.

**Qadamlar:**
1. SQLite faylining nusxasi olinadi (asl fayl faqat o'qiladi). Nusxa server ishga tushgandagidek joriy sxemaga
   keltiriladi. Ish tugagach nusxa o'chiriladi.
2. **Yozishdan oldin tekshiruv:** SQLite yaxlitligi va bog'lanishlari; har bir qiymat PostgreSQL ustuniga
   sig'ishi — matn uzunligi (P1 dagi xavotir), son/sana/mantiqiy turi, majburiy ustunlar, PostgreSQL qabul
   qilmaydigan NUL belgi. Bitta muammo bo'lsa ham hech narsa yozilmaydi; hisobotda jadval, ustun, muammo turi,
   soni va 5 tagacha ID.
3. Ilova endi ishlatmaydigan eski jadval/ustunlarda ma'lumot bo'lsa, ular ro'yxat qilinadi va `--allow-legacy`
   bayrog'isiz davom etilmaydi. Ular ko'chirilmaydi, SQLite faylida qoladi.
4. **Bitta tranzaksiyada ko'chirish.** Stol ↔ buyurtma kabi aylanma bog'lanishlar avval bo'sh, oxirida
   to'ldiriladi. ID hisoblagichlari eng katta ID'dan keyinga qo'yiladi.
5. **Commit'dan oldin isbot:** PostgreSQL'dagi yozuvlar shu tranzaksiya ichida qayta o'qiladi. Har bir jadval
   uchun qatorlar soni, barcha qatorlar nazorat yig'indisi va har bir son ustunining yig'indisi, hamda
   to'langan savdo (jami, naqd, karta, Click, nasiya, avans) SQLite bilan solishtiriladi. Bitta farq bo'lsa ham
   hammasi bekor qilinadi — PostgreSQL bo'sh qoladi.
6. Hisobot (ekranda va JSON): faqat sonlar, summalar, jadval/ustun nomlari va ID'lar. Ism, telefon, karta
   raqami va boshqa shaxsiy ma'lumot chiqmaydi.

**Vaqt:** SQLite'dagi vaqtlar UTC (mintaqasiz), PostgreSQL'da `timestamptz`. Ilovaning `UTCDateTime` turi
orqali ko'chiriladi — lahza o'zgarmaydi (testda tekshirilgan).

**Lokal sinov** (shu kompyuterdagi ish bazasining nusxasida, faqat lokal sinov serveriga): 31 jadval, 939 qator.
Qiymatlarda muammo yo'q. Eski qoldiqlar topildi: `themes` jadvalida 6 qator va `restaurant_settings` da 11 ta eski
ustun (bron, yetkazish, admin kartasi). `--allow-legacy` bilan ko'chirildi: hamma jadval va savdo summasi
(6 ta to'langan buyurtma) bir xil. Ikkinchi marta ishga tushirish rad etildi. Ilova ko'chirilgan bazada ishga
tushdi va o'qidi. Sinov bazasi va nusxa keyin o'chirildi.

**Choyxona bazasi uchun (P7):** avval `--check-only` bilan tekshiriladi. Eski jadval/ustunlar chiqsa egasi
ko'radi; ular ilovada ishlatilmaydi va SQLite zaxirasida qoladi.

**Testlar** (`backend/tests/test_sqlite_to_postgres.py`):
- to'liq ko'chirish — aylanma bog'lanish, kirillcha matn, kasr miqdor, mikrosoniyali vaqt, ID hisoblagichlari,
  asl fayl o'zgarmasligi, ikkinchi ishga tushirishning rad etilishi, hisobotda shaxsiy ma'lumot yo'qligi;
- ko'chirishdan keyin farq chiqsa hammasi bekor bo'lishi;
- uzun matn, buzuq sana, NUL belgi va eski jadval/ustun yozishdan oldin to'xtatishi;
- boshqa kompyuterdagi yoki PostgreSQL bo'lmagan manzil rad etilishi.

**Yakuniy yugurish:** PostgreSQL'da 793 o'tdi, 12 tasi SQLite'ga xos deb o'tkazib yuborildi, 1 xato; SQLite'da
798 o'tdi, 8 tasi o'tkazib yuborildi, 0 xato; ildiz testlari 85. Xato `test_printer_queue_7a.py::test_startup_cleanup`
da bo'ldi: kompyuter band paytda (yugurish odatdagidan sekin, 45 daqiqa) printer navbatini ishga tushirishdagi
tozalash «tranzaksiya bekor qilinmagan, qayta ulanib bo'lmaydi» xatosini berdi. Shu fayl alohida 3 marta
ishga tushirildi va har safar 6/6 o'tdi. P3 kodiga aloqasi topilmadi. Lekin bu xato ulanish uzilsa tozalash
tranzaksiyani bekor qilmasligini ko'rsatadi. P4 yuklama sinovida kuzatiladi; takrorlansa, tuzatish
alohida ruxsat bilan qilinadi.

## P4 tayyorgarligi: yuklama sinovi PostgreSQL bilan

`tools/acceptance_load.py` ga `--database postgresql` qo'shildi. Sinov serveri manzili `--pg-admin-env`
nomli muhit o'zgaruvchisida (sukut bo'yicha `RESTARON_LOAD_POSTGRES`) beriladi — buyruq qatoriga ham,
natija fayllariga ham yozilmaydi. Faqat shu kompyuterdagi server qabul qilinadi. Har bir yugurish uchun
yangi `restaron_load_test_<tasodifiy>` bazasi yaratiladi va oxirida o'chiriladi (`--keep-database` qoldiradi).
Oxirgi tekshiruvlar (to'langan buyurtmalar, summalar, porsiyalar, chek navbati, arxiv) ikkala bazada bir xil
so'rovlar bilan. SQLite rejimi o'zgarmadi.

```
NO_PROXY=127.0.0.1,localhost python tools/acceptance_load.py --state scratch/<nomi_test> --database postgresql \
    --counts 10,30,50 --repeats 3 --printer-mode loopback
```

## P4 natijasi: SQLite va PostgreSQL yuklama ostida (2026-12-05, birinchi o'lchov)

Shu kompyuterda, TCP orqali, har bir ofitsiant alohida login bilan; soxta printerga haqiqiy ESC/POS.
Har bir son uchun 3 marta; jadvalda p95 (eng sekin 5% chegarasi), ms, 3 yugurishning o'rtachasi (mediana).

| Ofitsiant | Amal | SQLite | PostgreSQL |
|---|---|---|---|
| 10 | buyurtma ochish | 575 | 495 |
| 10 | taom qo'shish | 356 | 397 |
| 10 | oshxonaga yuborish | 892 | 339 |
| 10 | hisobni yopish | 489 | 387 |
| 30 | buyurtma ochish | 1 245 | 2 186 |
| 30 | taom qo'shish | 977 | 3 007 |
| 30 | oshxonaga yuborish | 1 973 | 351 |
| 30 | hisobni yopish | 1 610 | 1 472 |
| 50 | buyurtma ochish | 2 163 | 5 712 |
| 50 | taom qo'shish | 1 652 | 5 803 |
| 50 | oshxonaga yuborish | 3 568 | 1 851 |
| 50 | hisobni yopish | 3 459 | 2 242 |

**To'g'rilik — ikkala bazada bir xil:** 270 buyurtma, 270 tasi to'langan, summa 16 335 000; 1 080 porsiya;
1 080 chek chop etildi va arxivlandi; xato javob 0; navbatda chek qolmadi.

**Nega PostgreSQL buyurtma ochish va taom qo'shishda sekin:** 50 ofitsiantli raund paytida PostgreSQL'dan
har 100 ms so'raldi (228 o'lchov). Kutishlarning asosiy qismi (736 marta) bitta so'rovda:
`UPDATE menu_items SET total_ordered = total_ordered + n`. Hamma bir xil taomni buyurtma qilsa, har bir
tranzaksiya shu taom qatorini commit'gacha qulflab turadi va buyurtmalar navbatga tushadi. SQLite'da hamma
yozuv baribir bitta navbatda (`gate`), shuning uchun u yerda bu sezilmaydi. Ikkinchi sabab: ulanishlar
havzasi 10 ta doimiy + 20 qo'shimcha; 50 ofitsiantda qo'shimcha ulanishlar qayta ochiladi (har safar asyncpg
turlarni so'raydi), buyurtma ochishda ulanishni kutish o'rtacha ~950 ms.

`total_ordered` faqat menyu javobida qaytadi; ekranlar va hisobotlar uni ishlatmaydi (hisobotlar
`order_items` dan hisoblaydi).

**Tavsiya (ruxsat bilan, P4a):** (1) hisoblagichni buyurtma tranzaksiyasidan chiqarish — kerak bo'lsa
`order_items` dan hisoblash; (2) PostgreSQL uchun doimiy ulanishlarni 30 taga oshirish; keyin shu sinovni
qayta yuritib solishtirish.

## P4a natijasi (2026-12-05, egasi ruxsati bilan)

**O'zgarish:** buyurtma ochish va taom qo'shish endi `menu_items.total_ordered` ga tegmaydi
(`count_ordered_dishes` olib tashlandi). Soatlik xizmat sikli `refresh_dish_counts()` bilan sonni
`order_items` dan qayta hisoblaydi: avval navbatsiz o'qiydi, keyin faqat o'zgargan taomlarni yozadi; xato
bo'lsa zaxira baribir davom etadi. Son bir soatgacha kechikishi mumkin — uni hech bir ekran va hisobot
ishlatmaydi. `DB_POOL_SIZE` 10 → 30 (PostgreSQL). Testlar: `test_table_scoped_locks.py` yangilandi,
qayta hisoblash testi qo'shildi (yarim porsiya; o'zgarmagan taom qayta yozilmaydi).

| Ofitsiant | Amal | SQLite | PostgreSQL |
|---|---|---|---|
| 10 | buyurtma ochish | 401 | 482 |
| 10 | taom qo'shish | 346 | 297 |
| 10 | oshxonaga yuborish | 532 | 214 |
| 10 | hisobni yopish | 436 | 273 |
| 30 | buyurtma ochish | 1 013 | 1 343 |
| 30 | taom qo'shish | 888 | 1 321 |
| 30 | oshxonaga yuborish | 1 770 | 779 |
| 30 | hisobni yopish | 1 467 | 1 267 |
| 50 | buyurtma ochish | 1 834 | 4 533 |
| 50 | taom qo'shish | 1 433 | 3 699 |
| 50 | oshxonaga yuborish | 3 580 | 2 690 |
| 50 | hisobni yopish | 2 677 | 4 057 |

To'g'rilik yana bir xil: 270/270 to'langan, 16 335 000, 1 080 chek, xato 0. SQLite ham tezlashdi
(hisoblagich unda ham yo'q).

**50 ofitsiantda PostgreSQL nega hali sekin:** qayta o'lchovda qulf kutishi qolmadi; PostgreSQL deyarli doim
dasturning keyingi so'rovini kutyapti (`ClientRead`). Ya'ni to'siq bazada emas, bitta Python jarayonida
(sinov kompyuteri: i3-1305U, 6 oqim, 7,7 GB; server, 50 mijoz va PostgreSQL bir kompyuterda). PostgreSQL
yo'lida bitta buyurtma uchun so'rov ko'proq (34 ta, SQLite'da 26) va har biri tarmoq orqali boradi.
Qo'shimcha ulanishlar hali ham qayta ochiladi (50 ofitsiantda bir vaqtdagi so'rovlar 30 dan ko'p).

**Xulosa:** hozirgi tuzilishda (bitta server jarayoni) PostgreSQL tezlik bermaydi: 10–30 ofitsiantda
aralash (buyurtma ochish biroz sekin, oshxonaga yuborish va yopish tezroq), 50 da sekinroq. PostgreSQL'ning
foydasi tezlikda emas — bir nechta server jarayoni (Redis bilan, P5) va baza buzilishiga chidamlilikda.
Qaror egasining eng gavjum paytdagi ofitsiantlar soniga bog'liq.

## P5 natijasi: Redis va bir nechta server jarayoni (2026-12-05, egasi ruxsati bilan)

**Yoqish:** `.env` da `REDIS_URL` (faqat PostgreSQL bilan). Bo'sh bo'lsa — bitta jarayon, avvalgidek;
SQLite'da hech narsa o'zgarmaydi. Paket: `redis==5.2.1` (P6 da `backend/requirements.txt` ga qo'shildi, yangilash uni o'zi o'rnatadi).

**Kod:** `backend/app/core/cluster.py`, `cluster_events.py`.
- **Yetakchi:** printer navbati, printer holati tekshiruvi va soatlik xizmat (zaxira, taom soni) faqat
  PostgreSQL qulfi 73412 ni ushlagan jarayonda. Yetakchi to'xtasa yoki bazaga ulanishi uzilsa, qulf
  bo'shaydi va boshqa jarayon ~5 soniyada oladi. Chek olish atomar (`UPDATE … WHERE status='pending'`),
  ikki jarayon bitta chekni ololmaydi.
- **Redis kanali:** WebSocket xabarlari (buyurtma, oshxona, stol, menyu), «chiqish» (`disconnect_user`),
  printerni uyg'otish va printer holati hamma jarayonga yetadi. Har bir jarayon o'z ekranlariga darhol
  yuboradi; Redis faqat qolganlariga.
- **So'rov cheklovlari** (login va boshqalar) Redis'da umumiy; kalitlar SHA-256 — IP/login yozilmaydi.
  Onlayn sonlar hamma jarayon bo'yicha qo'shiladi.
- **Jadval yaratish** jarayonlar orasida navbat bilan (qulf 73414).
- **Redis o'chsa:** server ishlayveradi — har jarayon o'z ekranlariga yuboradi, cheklov o'z xotirasida,
  minutiga bir ogohlantirish. Ekranlar keyingi yangilanishda to'g'rilanadi.

**Testlar:** `backend/tests/test_cluster_p5.py` (7 ta, haqiqiy PostgreSQL + Redis, `RESTARON_TEST_REDIS`):
xabar ikki tomonga, o'z aks-sadosi va ro'yxatdan tashqari amal e'tiborsiz; chiqish hamma jarayonda;
bitta yetakchi va almashish; umumiy cheklov va Redis o'chganda qaytish; Redis'siz mahalliy yetkazish;
printer uyg'otish/holati; onlayn sonlar. To'liq to'plam: PostgreSQL+Redis 802 o'tdi (12 SQLite'ga xos
o'tkazildi), SQLite 799, ildiz 85 — xato 0.

**Yuklama** (`tools/acceptance_load.py --processes N`, sinov Redis'i `RESTARON_LOAD_REDIS`; jarayonlar
alohida portda, ofitsiantlar navbat bilan taqsimlanadi — `uvicorn --workers` dagidek; soxta printerlar
0-jarayonda). Sinov kompyuteri: i3-1305U, 6 oqim, 7,7 GB; hammasi bir kompyuterda. p95, ms:

| Ofitsiant | Amal | SQLite | PG, 1 jarayon | PG+Redis, 2 | PG+Redis, 4 |
|---|---|---|---|---|---|
| 10 | buyurtma ochish | 409 | 758 | 369 | 325 |
| 10 | oshxonaga yuborish | 833 | 467 | 146 | 152 |
| 10 | hisobni yopish | 687 | 497 | 257 | 259 |
| 10 | butun raund, s | 3,2 | 2,6 | 1,4 | 1,2 |
| 30 | buyurtma ochish | 1 267 | 1 746 | 667 | 613 |
| 30 | taom qo'shish | 1 109 | 1 297 | 359 | 457 |
| 30 | butun raund, s | 9,2 | 8,4 | 2,9 | 3,0 |
| 50 | buyurtma ochish | 1 978 | 4 268 | 1 041 | 947 |
| 50 | taom qo'shish | 1 813 | 3 706 | 706 | 514 |
| 50 | oshxonaga yuborish | 3 467 | 2 108 | 690 | 490 |
| 50 | ekranlarni o'qish | 2 611 | 3 804 | 1 166 | 811 |
| 50 | hisobni yopish | 4 010 | 3 123 | 927 | 973 |
| 50 | butun raund, s | 15,8 | 18,2 | 4,7 | 4,2 |

**To'g'rilik — to'rttasida bir xil:** 270/270 to'langan, 16 335 000; 1 080 chek bazada `done`, arxivda
1 080 va soxta printerga **aynan 1 080** keldi (har printerga 270) — ikki jarayonda ham, to'rttasida ham
hech bir chek ikki marta chiqmadi; xato 0; navbatda qolgan chek 0. SQLite va PG 1 raqamlari P4a
o'lchovi bilan mos (masalan 50 da buyurtma ochish 1 834/4 533 edi).

**Sessiya uzilishi (tasodifiy sinov):** birinchi 2 jarayonli yugurish oxirida sinov PostgreSQL'i to'xtadi;
yetakchi «Leader session lost» deb yetakchilikdan chiqdi. Shu yugurish dalili `scratch/p5_pg2_interrupted_test`
da; jadvaldagi 2 jarayon raqamlari qayta yugurishdan.

**Xulosa:** PostgreSQL + Redis + 2 jarayon 50 ofitsiantda butun raundni SQLite'dan ~3,4 marta tez
o'tkazadi (15,8 → 4,7 s), 10 ofitsiantda ham ~2,3 marta (3,2 → 1,4 s). 4 jarayon bu kompyuterda 2 dan
sezilarli farq qilmaydi — choyxona uchun **2 jarayon** tavsiya. Qo'shimcha xotira: Redis jarayoni ~73 MB
(ma'lumot eng ko'pi 5 MB, yuklamadan keyin o'lchandi); PostgreSQL P6 da o'lchanadi.

**Hali qilinmagan (P6):** PostgreSQL va Redis'ni Windows xizmati qilib o'rnatish, serverni
`--workers 2` bilan ishga tushirish (`server_manager.py`), `RESTARON_TEKSHIRISH.bat` da Redis tekshiruvi.

## P6 natijasi, 1-qism: o'rnatish paketi (2026-12-06, egasi ruxsati bilan)

Choyxona kompyuteri: Windows 10, 8 GB, 50 stol. **AliPoster'ning PostgreSQL'i ham shu kompyuterda** — unga tegilmaydi.

**`RESTARON_BAZA_ORNATISH.bat`** (`tools/windows_database_setup.ps1`):
- Kompyuterdagi boshqa PostgreSQL/Redis xizmatlarini va band portlarni aniqlaydi; ularni to'xtatmaydi va o'zgartirmaydi.
- O'zining papkasi (`C:\RestAronDB`), xizmatlari (`RestAron-PostgreSQL`, `RestAron-Redis`) va bo'sh portlari bilan
  o'rnatadi: PostgreSQL 5433–5499, Redis 6380–6399; 5432 va 6379 bo'sh ko'rinsa ham olinmaydi.
- Arxivlar: PostgreSQL 18.7 (EDB) va Redis 5.0.14.1; SHA256 mos kelmasa o'rnatilmaydi. `ornatish\` papkasida bo'lsa
  (fleshkadan), yuklab olinmaydi.
- Parollar yaratiladi va faqat `C:\RestAronDB\restaron_baza.env` ga yoziladi; bu faylni faqat administrator va SYSTEM o'qiydi.
  Ekranga chiqmaydi.
- PostgreSQL faqat `127.0.0.1` da, kichik sozlama: `shared_buffers` 256 MB, 150 ulanish, vaqt mintaqasi `Asia/Tashkent`,
  jurnal 7 kunlik. Redis: parol bilan, faqat `127.0.0.1`, 128 MB chegara, diskka yozmaydi.
- Xizmatlar to'xtasa, Windows ularni o'zi qayta yoqadi.
- Server **o'zgarmaydi**: SQLite'da ishlashda davom etadi. PostgreSQL'ga o'tish P7 da.
- Qayta ishga tushirilsa, qayta o'rnatmaydi, faqat tekshiradi. `--check` bilan holat ko'rsatiladi.

**`server_manager.py`:** `backend\.env` da PostgreSQL va Redis bo'lsa, `SERVER_WORKERS` (eng ko'pi 4) jarayon bilan ishga
tushadi. SQLite'da doim 1 jarayon. Tok o'chib yonganda PostgreSQL tayyor bo'lishini 180 soniyagacha kutadi.
`.env` har qayta ishga tushishda o'qiladi.

**`RESTARON_TEKSHIRISH.bat`:** PostgreSQL va Redis holati qo'shildi. Server PostgreSQL'ga sozlangan bo'lsa-yu, baza
javob bermasa, xato deb ko'rsatadi.

**`redis==5.2.1`** endi `backend/requirements.txt` da, yangilash uni o'zi o'rnatadi.

**Sinov (shu kompyuterda, xizmat yaratmasdan, `-NoService`):**
- 5432 da soxta PostgreSQL (AliPoster o'rnida), 5433 va 6380 band edi. Skript 5434 va 6381 ni tanladi.
- Soxta bazaga hech narsa qo'shilmadi.
- O'rnatish 37 soniya oldi.
- Redis parolsiz ulanishni rad etdi. Qayta ishga tushirish va `--check` to'g'ri ishladi.
- O'rnatilgan bazada server `--workers 2` bilan Windows'da ishladi:
  - bitta yetakchi, ikkala jarayon Redis kanalida;
  - yetakchi jarayon o'ldirildi, ikkinchisi 3,5 soniyada yetakchilikni oldi;
  - uvicorn o'lgan jarayonni qayta ko'tardi.
- Ildiz testlari: 90 o'tdi (5 ta yangi `server_manager` testi bilan).
- Yuklama va xotira o'lchovi egasining iltimosi bilan to'xtatildi (kompyuterda boshqa og'ir dasturlar ishlayotgan edi).
  O'lchov choyxonada o'rnatilgandan keyin qilinadi.

## P6 natijasi, 2-qism: avto-server va yangilash PostgreSQL'da (2026-12-06, egasi ruxsati bilan)

**Topilgan va tuzatilgan xato:** `backend\.env` da `SERVER_WORKERS=2` bo'lsa, ilova sozlamasi noma'lum qiymat deb
ishga tushmas edi. Bu sozlama endi ilovada bor (`SERVER_WORKERS`, sukut 1).

**`tools/windows_autostart.py`** (`RESTARON_AVTO_SERVER.bat`, `RESTARON_TEKSHIRISH.bat`):
- Bazaning turini `.env` dan aniqlaydi.
- PostgreSQL'da tekshiradi:
  - `asyncpg` va `psycopg2` kutubxonalari bor-yo'qligi, Redis bo'lsa `redis` ham;
  - asosiy jadvallar.
- Serverni to'xtatishdan oldin:
  - chek chiqayotganini PostgreSQL'dan kutadi;
  - zaxira oladi: `pg_dump` qilib, vaqtinchalik bazaga tiklab tekshiradi (`backups\autostart\restaron_….dump`).

**`tools/windows_update.py`** (`RESTARON_YANGILASH.bat`) PostgreSQL'da:
- yangi kod (va orqaga qaytish uchun eski kod) jonli bazaning tiklangan nusxasida (`restaron_smoke_…`) sinaladi;
- sinov paytida Redis o'chiq bo'ladi, shuning uchun sinov serveri ishlayotgan serverlarga xabar yubormaydi;
- menyu o'zgarmagani tekshiriladi;
- sinov nusxasi oxirida o'chiriladi. Faqat nomida `_smoke_` bor baza o'chiriladi;
- server to'xtatilgach, tiklab tekshirilgan zaxira olinadi (`database-before.dump`). Ishlayotgan baza hech qachon
  tiklanmaydi (avvalgidek).

**`tools/preupdate_backup.py`** (ZIP paket bilan yangilash): PostgreSQL'da to'plamga tiklab tekshirilgan dump kiradi.

Parol ekranga ham, jurnalga ham chiqmaydi: bola jarayonlar faqat baza nomi va fayl yo'lini qaytaradi.

**Testlar:** `tests/test_windows_postgres.py` da 7 ta yangi test, sinov PostgreSQL'ida. Ular tekshiradi:
- parol chiqmasligi;
- kutubxona yoki jadval yetishmasa to'xtashi;
- chek chiqishini kutish;
- zaxiraning tiklab tekshirilishi;
- bola jarayon orqali zaxira olinishi;
- sinov nusxasi Redis'siz ishlashi, menyu o'zgarsa ushlanishi va nusxa o'chirilishi;
- ZIP to'plam.

Eski SQLite testlari ham o'tdi (53 ta). Sinovdan keyin vaqtinchalik baza qolmadi.

Bu kompyuterda 8000 portni Docker Desktop band qilgan. Avto-server uni begona jarayon deb to'g'ri aniqladi va unga
tegmadi; testlarda bu tekshiruv chetlab o'tildi.

**To'liq to'plam (2026-12-06, egasi ruxsati bilan):** SQLite'da 799 o'tdi, 15 tasi o'tkazib yuborildi, xato yo'q.
PostgreSQL+Redis'da 800 o'tdi, 2 tasi yiqildi (`test_reports_o13.py`). Sabab testning o'zida edi: soat test fayli
yuklanganda bir marta olinardi. Yugurish 05:38 dan 11:15 gacha cho'zilgani uchun testlar bir soatdan keyin
ishladi va yangi buyurtma hisobot oralig'idan tashqarida qoldi. Soat endi har bir test boshida olinadi. Fayl
65 daqiqa oldin yuklangan holat ham sinaldi va o'tdi.

**Hali qilinmagan (P6 davomi):**
- Windows xizmati rejimini haqiqiy sinash (administrator ruxsati kerak).

## P7 natijasi, 1-qism: o'tish va oddiy qaytish vositasi (2026-12-06, egasi ruxsati bilan)

Egasi qarori: P7 ikki qismda. 1-qism — o'tish va oddiy qaytish. 2-qism — savdoni saqlab qaytaradigan teskari
ko'chirish (PostgreSQL → SQLite), alohida ruxsat bilan.

`tools/windows_database_switch.py` (`tools/windows_database_switch.ps1` administrator huquqi bilan ishga tushiradi,
chunki `restaron_baza.env` ni faqat administrator o'qiydi):

| Fayl | Nima qiladi |
|---|---|
| `RESTARON_POSTGRESQL_GA_OTISH.bat --check` | Faqat tekshiradi, hech narsa o'zgarmaydi; server ishlayversa ham bo'ladi. |
| `RESTARON_POSTGRESQL_GA_OTISH.bat` | O'tadi (qadamlar pastda). |
| `RESTARON_SQLITE_GA_QAYTISH.bat` | Oddiy qaytish. |

**O'tish qadamlari:**
1. Server to'xtatilmasdan oldin tekshiradi: server hozir SQLite'da; `restaron_baza.env` to'liq va manzillar shu
   kompyuterda; PostgreSQL bo'sh va javob beradi; Redis javob beradi; SQLite fayli PostgreSQL'ga sig'adi (P3
   `--check-only`). Muammo bo'lsa hech narsa o'zgarmaydi.
2. Eski jadval/ustunlarda ma'lumot bo'lsa, ro'yxatni ko'rsatib "Davom etasizmi? (ha/yo'q)" deb so'raydi. Ular
   ko'chirilmaydi, SQLite faylida qoladi.
3. Avto-server vazifasini o'chiradi, serverni to'xtatadi: chek chiqishi kutiladi, SQLite zaxirasi olinadi.
4. P3 bilan ko'chiradi: bitta tranzaksiya, jadvallar va savdo summalari solishtiriladi. Farq bo'lsa PostgreSQL bo'sh
   qoladi, `.env` o'zgarmaydi, server SQLite'da qayta yoqiladi.
5. `backend\.env` nusxasini va o'tish qaydini (`backups\p7\otish.json`) saqlaydi, keyin faqat 5 ta kalitni almashtiradi:
   `DATABASE_URL`, `SYNC_DATABASE_URL`, `REDIS_URL`, `PG_BIN_DIR`, `SERVER_WORKERS`. `POSTGRES_ADMIN_PASSWORD`
   o'tmaydi. `SQLITE_DB_PATH` izohga aylantiriladi (`# P7 o'chirdi: …`), chunki ilova uni PostgreSQL bilan
   qabul qilmaydi (2-qismda topilgan, pastda). Boshqa qatorlar o'zgarmaydi.
6. Yangi `.env` ilovaning o'z sozlama tekshiruvidan o'tkaziladi. O'tmasa, eski `.env` qaytariladi va server
   SQLite'da yoqiladi. Xabarda faqat sozlama nomi bo'ladi, qiymati (parol) chiqmaydi.
7. Avto-serverni yoqadi va tayyorligini kutadi.

Asl SQLite fayli hech qachon o'zgarmaydi. Ko'chirish hisoboti va jurnal `backups\p7\` da. Parol, ulanish manzili
va mijozning shaxsiy ma'lumoti ekranga, jurnalga va hisobotga chiqmaydi.

**Qaytish** (`RESTARON_SQLITE_GA_QAYTISH.bat`; 2-qism bilan to'ldirilgan, pastda). Server to'xtatilganda
PostgreSQL'ning tiklab tekshirilgan zaxirasi olinadi va PostgreSQL ma'lumoti o'chirilmaydi. Keyin o'tishdan
beri PostgreSQL'da ish bo'lgan-bo'lmagani tekshiriladi. Ish deganda buyurtma, taom qatori, qarz va to'lovi,
depozit, smena, chek arxivi, ombor hujjati, komissiya, taom yoki kategoriya o'zgarishi tushuniladi. Tekshiruv
server to'xtagandan keyin yana bir marta qilinadi.
- Ish bo'lmasa: shu kalitlar eski qiymatiga qaytadi va `SQLITE_DB_PATH` o'z joyida qayta ochiladi. `.env`
  o'tishdan oldingi holatiga aynan qaytadi va server SQLite'ning o'tish paytidagi holatida yoqiladi.
- Ish bo'lsa: hamma ma'lumot yangi SQLite fayliga ko'chiriladi (2-qism).
- `RESTARON_SQLITE_GA_QAYTISH.bat --discard-new-data`: ish bo'lsa ham o'tish paytidagi SQLite'ga qaytadi. Ish
  faqat PostgreSQL'da va uning zaxirasida qoladi.
- Qaytishdan keyin qayta o'tish: `RESTARON_POSTGRESQL_GA_OTISH.bat --reset-target`. Faqat qaytish qaydi va zaxirasi
  bo'lsa ishlaydi; RestAron rolining o'z obyektlarini o'chiradi (`DROP OWNED BY CURRENT_USER`), boshqa bazalarga tegmaydi.

**Testlar** (`tests/test_windows_database_switch.py`, 6 ta):
- `.env` da faqat nomlangan kalitlar o'zgaradi, qolgani va CRLF saqlanadi;
- `restaron_baza.env` to'liq bo'lmasa yoki manzil boshqa kompyuterda bo'lsa rad etiladi, admin paroli o'tmaydi;
- ko'chirish tasdiqlanmasa `.env` o'zgarmaydi va server qayta yoqiladi;
- qaydsiz qaytish rad etiladi; Redis tekshiruvi manzilni ko'rsatmaydi;
- sinov PostgreSQL'ida to'liq aylana, superuser bo'lmagan alohida rol bilan (choyxonadagidek):
  - tekshiruv hech narsani o'zgartirmaydi;
  - o'tish: summa bir xil, SQLite fayli o'zgarmadi, sir chiqmadi;
  - ikkinchi o'tish rad etiladi; qaytish ishlaydi;
  - `--reset-target` siz qayta o'tish rad etiladi, u bilan esa ishlaydi;
  - savdodan keyin qaytish (2-qism bilan yangilangan, pastda).

Sinovdan keyin rol va baza qolmadi. Avto-server vazifasi, serverni to'xtatish va kutish testlarda soxta: shu
kompyuterda hech narsa yoqilmadi yoki to'xtatilmadi.

## P7 natijasi, 2-qism: savdoni saqlab qaytish (2026-12-06, egasi ruxsati bilan)

**1-qismda topilgan va tuzatilgan xato:** `backend\.env` da `SQLITE_DB_PATH` bo'lsa-yu, `DATABASE_URL` PostgreSQL
bo'lsa, ilova ishga tushmaydi ("SQLITE_DB_PATH must match DATABASE_URL"). Choyxonaning `.env` ida bu kalit bor
(portativ paket yozadi). 1-qismdagi o'tishdan keyin server ishga tushmas edi. Testlar buni ushlamagan, chunki
ular serverni yoqmaydi. Endi:
- o'tishda bu kalit izohga aylantiriladi, qaytishda o'z joyida tiklanadi;
- har ikki yo'nalishda yangi `.env` ilovaning o'z sozlama tekshiruvidan (`Settings` + `resolve_runtime_paths`)
  o'tkaziladi.

**Teskari ko'chirish vositasi:** `backend/tools/postgres_to_sqlite.py` (alohida ham ishlaydi:
`python tools/postgres_to_sqlite.py --output yangi.db`).
1. Yangi SQLite fayli vaqtinchalik nom bilan, server ishga tushgandagidek joriy sxema bilan yaratiladi. Mavjud
   fayl hech qachon ustidan yozilmaydi.
2. Ilovaning hamma jadvali PostgreSQL'ning bitta `REPEATABLE READ` lahzasidan o'qiladi, shuning uchun nusxa
   izchil bo'ladi.
3. Faylni saqlashdan oldin isbot (P3 dagi o'sha hisoblar): har bir jadval uchun qatorlar soni, barcha qatorlar
   nazorat yig'indisi va son ustunlari yig'indisi; to'langan savdo turlari bo'yicha. SQLite yaxlitligi va
   bog'lanishlari ham tekshiriladi.
4. Bitta farq bo'lsa ham vaqtinchalik fayl o'chiriladi. Faqat isbotlangan nusxa so'ralgan nom bilan qoladi. Fayl
   bitta (`journal_mode=DELETE`), yonida `-wal` bo'lmaydi.

PostgreSQL faqat o'qiladi. Hisobotda faqat sonlar, summalar, jadval nomlari va ID'lar bo'ladi.

**Qaytish ish bo'lganda:**
1. Server to'xtaydi va PostgreSQL zaxirasi olinadi.
2. Ma'lumot `backend\restaron_qaytish_<vaqt>.db` ga ko'chiriladi va solishtiriladi (hisobot
   `backups\p7\teskari_<vaqt>.json`).
3. `.env` dagi `DATABASE_URL`, `SYNC_DATABASE_URL` va `SQLITE_DB_PATH` birgalikda shu faylga qaratiladi (ilova
   ularning mos kelishini talab qiladi).
4. Eski `restaron.db` (WAL fayllari bilan) umuman tegilmaydi.
5. Ko'chirish yoki sozlama tekshiruvi o'tmasa, `.env` o'zgarmaydi va server PostgreSQL'da qayta yoqiladi.
6. Keyin yana o'tish (`--reset-target`) yangi fayldan boshlanadi.

**Testlar** (`tests/test_windows_database_switch.py`, endi 9 ta):
- sinov PostgreSQL'ida to'liq aylana: o'tish → qaytish (`.env` bayt-ma-bayt avvalgidek) → qayta o'tish → savdo →
  qaytish yangi faylga. Yangi faylda 2 buyurtma va summalar to'g'ri; eski fayl o'zgarmadi; parol chiqmadi.
  Yana o'tish yangi fayldan, keyin `--discard-new-data`;
- teskari nusxada bitta jadval farq qilsa fayl qolmaydi; mavjud fayl ustidan yozilmaydi;
- ilova sozlama tekshiruvi sozlama nomini aytadi, parolni chiqarmaydi;
- yangi fayl yo'li eski fayl papkasida, `.env` uslubi (nisbiy yoki to'liq yo'l) saqlanadi.

Sinovdan keyin rol va baza qolmadi. Loyihaning o'z `.env` i va bazasiga tegilmadi.

**Haqiqiy server bilan izolyatsiya sinovi (2026-12-06, egasi ruxsati bilan).** Sinov alohida nusxada
o'tkazildi:
- loyihaning joriy `backend` va `tools` kodi;
- audit test bazasining nusxasi (30 jadval, 7 to'langan buyurtma, jami 658 900);
- `.env` da choyxonadagidek `SQLITE_DB_PATH`;
- sinov PostgreSQL'ida `CREATEDB` huquqli oddiy rol (o'rnatish skriptidagidek);
- alohida, parolli Redis.

Faqat Windows vazifasi soxta edi. Server `server_manager` dagi buyruq bilan ishga tushirildi.

| Qadam | Natija |
|---|---|
| Tekshiruv | O'tdi, hech narsa o'zgarmadi. |
| O'tish | Summalar bir xil; `SQLITE_DB_PATH` izohga aylandi; sozlama tekshiruvi o'tdi. |
| Server PostgreSQL+Redis'da | 2 jarayon xatosiz ishga tushdi; yetakchi qulf bitta; ikkala jarayon Redis kanaliga ulandi. |
| API orqali savdo | #R1-0017, 17 600 naqd. PostgreSQL'da: 8 ta to'langan, 676 500. |
| Qaytish | Haqiqiy `pg_dump` olindi va tiklab tekshirildi. Ish topildi (buyurtma 1, qator 2, chek 3). Yangi faylga ko'chirildi, summa bir xil. `.env` ning uchala yo'li yangi faylga qaratildi; Redis va PostgreSQL kalitlari olib tashlandi. |
| Server SQLite'da | 1 jarayon ishga tushdi; #17 joyida; yangi savdo #18 ham yozildi (9 ta, 694 100). Eski `restaron.db` o'zgarmagan (7 ta, 658 900). |

Kuzatuv: PostgreSQL vaqtida chiqmay qolgan oshxona cheklari (sinovda printer soxta edi) yangi faylga
"kutilmoqda" holatida o'tdi va qayta urinildi. Bu to'g'ri: ular hech qachon chiqmagan edi. Eski
cheklarni `PRINT_AUTO_RETRY_MAX_AGE_MINUTES` cheklaydi.

Sinovdan keyin nusxa, test bazasi, rol, Redis va sirlar o'chirildi.

**Hali qilinmagan:**
- Haqiqiy administrator oynasida BAT bilan sinov (Windows vazifasini o'chirish/yoqish qismi). Buni choyxonada
  yoki egasi ruxsati bilan qilish mumkin; shu kompyuterda `RestAron Server` vazifasiga tegilmadi.
- Windows xizmati rejimini haqiqiy sinash (P6 dan).

## Choyxona kompyuteriga o'tkazishdagi xavflar va himoya

| Xavf | Himoya |
|---|---|
| Ko'chirishda savdo yoki summa yo'qolishi | P3 solishtiruv hisoboti; farq bo'lsa o'tish to'xtatiladi. Eski `restaron.db` o'zgartirilmaydi. |
| Yangi tizim birinchi kunida xato | `RESTARON_SQLITE_GA_QAYTISH.bat` (P7): savdo bo'lmasa o'tish paytidagi `restaron.db` ga, savdo bo'lsa hamma ma'lumot tekshirilgan yangi SQLite fayliga qaytadi. Eski fayl va PostgreSQL ma'lumoti o'chirilmaydi. |
| Tok o'chishi | PostgreSQL Windows xizmati o'zi tiklanadi; server PostgreSQL tayyor bo'lishini kutadi. P6 da kompyuterni qayta yoqib sinaladi. |
| Xotira yetmasligi (8 GB) | PostgreSQL kichik sozlama bilan (taxminan 200–500 MB). P6 da xotira o'lchanadi. |
| Parol oshkor bo'lishi | Parol faqat `.env` da; PostgreSQL tashqi tarmoqqa ochilmaydi. |
| Zaxira ishlamay qolishi | P2 tugamaguncha o'tish yo'q; o'tgan kuni zaxira tiklab ko'riladi. |
| Xodimlar uchun o'zgarish | Ekranlar o'zgarmaydi; faqat server tomoni. |

## Hajm va tartib

- P1, P2, P3, P5 — pul, chek va ma'lumotga tegadigan qiyin qismlar (Opus); har biri alohida ruxsat bilan.
- Choyxonadagi joriy yangilash (AliPos ko'rinishi, telefon sinovi) bundan oldin tugashi kerak — ikki katta
  o'zgarishni bir kunda choyxonaga olib bormaymiz.
- Sinovlar faqat shu kompyuterda va alohida nusxalarda; ishlayotgan choyxona serveriga, domenga, Cloudflare'ga
  va haqiqiy printerga so'rov yuborilmaydi.
