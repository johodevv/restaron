# RestAron — tuzatish va qabul sinovlari holati

## Eng so‘nggi bosqich: to‘lov va worker — 2026-11-02

| O‘zgarish | Tekshirilgan natija |
|---|---|
| Printer navbatini tanlash | Katta matn/print_document har uyg‘onishda yuklanmaydi |
| Printer natijasini saqlash | Normal sikl 5→4 cursor; kech success/failure o‘zgargan job holatini ustidan yozmaydi |
| To‘lov konteksti va javobi | Sozlama/restoran bitta join; typed javob va replay barcha maydonlari mos |
| To‘lov yozuvlari | Arxiv/audit/customer job bir flush guruhida; xato/rollback/o‘sha kalit bilan retry o‘tdi |
| To‘liq Python regressiyasi | **547 passed**, 1 deprecation ogohlantirishi |
| TCP va Edge | 90 paid, 360 porsiya/job/arxiv, 5 445 000 so‘m mos; barcha hisob/xato tekshiruvlari o‘tdi; Edge 6 holat o‘tdi |
| Tezlik | Final checkout p95 3364–4255 ms; **A04 hali ochiq** |
| Tashqi shartlar | Printer ulanmagan (foydalanuvchi tasdig‘i); sessiya Administrator emas; boshqa kompyuterga ko‘chirish kechiktirilgan |

SQL/flush kamayishi barcha amallar tezlashgani degani emas. ReportLab accel
va 3 connection pool tajribalari barqaror yutuq bermadi; kod/runtime’dan
chiqarildi. Ishchi ma’lumotlarga sintetik savdo yozilmadi. Ushbu bosqich
joylashuvi va 24 soat readonly kuzatuvi aralash smena/haqiqiy reboot o‘rnini
bosmaydi. Batafsil: `CHECKOUT_QUEUE_REVIEW_2026-11-02.md`.
Joriy kod **258dd89** GitHubga yuborildi va manba serverda tekshirildi:
lokal/domen ready=true, POS va jonli ulanishlar o‘tdi; savdo va QR saqlandi.
24 soat readonly health kuzatuvi boshlandi, hali yakunlanmagan. Holat:
`scratch/20261102-source-24h-health.json`. Bu aralash smena sinovi emas.
Quyidagi bo‘limlar oldingi bosqichlar tarixidir; ularning eski test soni va
versiya qaydlari joriy natijadan alohida o‘qiladi.

## Printer va PDF yaxlitligi — 2026-11-02

| O‘zgarish / sinov | Natija |
|---|---|
| Printer jobni egallash | Oddiy sikl 6 dan 5 cursor operatsiyaga tushdi; buyurtma/restoran mosligi claim bilan atomik tekshiriladi |
| Parallel PDF shriftlari | 8 parallel birinchi chaqiruvda 16 o‘rniga 2 font yuklash; xatoda 8 o‘rniga 1 urinish |
| PDF arxivga yozish | Chala final fayl e’lon qilinmaydi; yozish/almashtirish xatosida oldingi PDF saqlanadi |
| Recovery bundle | Faqat arxivdagi ichki .receipt-*.pending staging fayllari chiqariladi; uploads saqlanadi |
| To‘liq Python regressiyasi | **540 passed**, 1 deprecation ogohlantirishi |
| Sintetik yuklama va Edge | 90 paid, 360 porsiya/job/arxiv, 5 445 000 so‘m mos; integrity=ok, FK/HTTP/klient fon xatosi=0; 6 rol/o‘lcham holati o‘tdi |

Yakuniy 30×3 sinovda checkout p95 2532–2790 ms. Barcha amallar ≤2 s
bo‘lgani tasdiqlanmadi; A04 ochiq. SQL qatnovi kamaygani barcha amallar
tezlashganini anglatmaydi. Fizik printer, zal tarmog‘i, smena/24 soat va
boshqa kompyuter tekshiruvi hali qoladi. Ushbu bosqichning manba serverga
qo‘llanishi `LOCAL_RELEASE_2026-11-02.md` va mahalliy release daliliga yoziladi.
Batafsil: `PRINTER_PDF_RELIABILITY_2026-11-02.md`.
Kod `fb33e3e` GitHubga yuborildi va manba serverga qo‘llandi: lokal/domen
ready=true, readonly POS va HTTP/native WebSocket o‘tdi. Savdo va stol/QR
nazorat summalari saqlangan. Quyidagi `3e3268b` qaydi oldingi release tarixidir.

## Manba serverga qo‘llash — 2026-11-02

Oxirgi tekshirilgan kod `3e3268b` va unga mos frontend manba kompyuterida
ishga tushirildi. Oldin /health connection refused va 0 loyiha jarayoni
kuzatilgan; to‘xtash sababi aniqlangan deb aytilmaydi. Tekshirilgan recovery
bundle/oldingi frontend/rollback kod saqlandi. Keyingi lokal va domen /health
healthy/ready=true, readonly POS 200, HTTP event welcome va WSS ping/pong o‘tdi.
Buyurtma, qator, qarz, depozit, chek arxivi, user va stol (QR tokenlari bilan)
nazorat summalari o‘zgarmagan. Fizik qurilma va boshqa Windows tekshiruvi emas.
Batafsil: `LOCAL_RELEASE_2026-11-02.md`, mahalliy dalil
`scratch/20261102-local-release.json`. Quyidagi oldingi tarqatilmagan degan
qaydlar o‘sha bosqich davriga tegishli; yangi kompyuterga ko‘chirish hanuz bajarilmagan.

## Offline va qayta ulanish — 2026-11-02

| Tuzatish / sinov | Natija |
|---|---|
| HTTP fallback resume va manual retry | Online/visible/pageshow va tugma ikkala transportni boshqaradi; kechikkan reader yangi oqimni buzmaydi |
| Offline ko‘rsatkichi | Ochiq oqim turganida ham offline hodisasi ulanish/timerlarni yopadi; sarlavha nofaol; online qaytganda qayta ochiladi |
| Frontend tekshiruvi | **87 passed**, ajratilgan production build manba fingerprintiga mos |
| HTTP fallback, 18 s offline | Online 289 ms; manual retry 285 ms; ikkala holatda o‘tkazib yuborilgan buyurtma avtomatik yangilandi |
| Native WebSocket, 18 s offline | Online 76 ms, o‘tkazib yuborilgan hisob yangilandi; native manual browser izolyatsiyasi tasdiqlanmagan, unit testi o‘tdi |
| 30 ofitsiant ×10 va backup | 300 paid, 1 200 porsiya, 18 150 000 so‘m, 1 200 done job/arxiv mos; integrity=ok, FK/HTTP/measurement/klient fon xatosi=0; navbat=0; backup current |

Yuklama sikllari 120,16 s va navbat drain 22,255 s; 24 soatlik sinov emas.
Native/HTTP tiklanish vaqtlari loopback bo‘yicha, fizik Wi-Fi kafolati emas.
Qolgan mezonlar: barcha API p95≤2 s, fizik printer, telefon uyqusi va zal
tarmog‘i, 24 soat/smena, boshqa Windows boot/tiklash. Ko‘chirish keyinga qoldirilgan.

Batafsil va testdagi ajratish cheklovlari: `REALTIME_RESUME_FIX_2026-11-02.md`.
Manba kompyuterda so‘nggi preflight `localhost:8000` connection refused,
RestAron supervisor/backend jarayonlari 0 va `RestAron Server` scheduled task
topilmaganini ko‘rsatdi. Bu to‘xtash sababi isbotlangani emas. Tekshirilgan
backup, build va scoped startup bilan tiklash natijasi mahalliy release daliliga yoziladi.

## Sessiya va POS hisoblash ishini kamaytirish — 2026-11-02

| O‘zgarish / sinov | Natija |
|---|---|
| Foydalanuvchi va token revocation bir SQLda | Auth 2 SELECTdan 1ga tushdi; har so‘rov bazadan tekshiriladi, cache yo‘q |
| Xavfsizlik holatini o‘zgartirish | Revoke, auth_version, nofaol user, rol/tasdiq o‘zgarsa keyingi mandatory va optional auth rad etadi; boshqa valid JTI saqlanadi |
| POS typed serializer | JSON mavjud endpointlar bilan teng; 100 stol uchun faqat serialization CPU mediani 5,809→0,356 ms |
| Haqiqiy Edge va HTTP readback | 375/1440 px, 6 rol/o‘lcham holati o‘tdi; egasi nomi va boshqa ofitsiant hisobini yashirish to‘g‘ri; 0 HTTP/sahifa/callback xatosi |
| To‘liq Python regressiyasi | **524 passed**, 1 Starlette/httpx deprecation ogohlantirishi |

TCP nazoratning har variantida 90 paid, 360 porsiya, 5 445 000 so‘m,
360 done job/arxiv mos. SQL yana 1 qatnovga kamaydi, lekin yangi variantda
create p95 1184–2540 ms, POS 1374–2010 ms va checkout 2097–2624 ms;
**barcha amallar ≤2 s bo‘lgani tasdiqlanmadi**. Bajarilgan ish serverga
tarqatilgan yoki boshqa kompyuterga o‘rnatilgan degani emas.

Batafsil sharoit/chegaralar: `AUTH_POS_PERFORMANCE_2026-11-02.md`.
Dalillar: `scratch/20261102-auth-pos-full.xml`,
`scratch/20261102-pos-serialization-measured.json`,
`scratch/qa_test_auth_pos_browser_20261102/browser_results.json`.

## SQL qatnovlarini kamaytirish — 2026-11-02

| O‘zgarish | Tekshiruv |
|---|---|
| Yangi idempotency yozuvi INSERT RETURNING bilan olinadi; ortiqcha SELECT yo‘q | Oldin query-budget testi 2 SELECT sabab yiqildi; keyin 1 SELECT; legacy replay, user/endpoint scope, request hash, pending 409 va rollback o‘tdi |
| Oshxona stansiyalari uchun joblar bir flush guruhida saqlanadi | Oldin [1,1,1], keyin [3]; har bir job ID/stansiya saqlangan, oxirgi stansiyadagi xatoda job/arxiv/sent_quantity/replay kaliti rollback bo‘lgan, o‘sha kalit bilan retry ishlagan |
| Stollar ro‘yxati allaqachon join qilingan ofitsiant ismini qayta ishlatadi | Takroriy users SELECT olib tashlandi; bo‘sh claim va expiry uchun fallback sinovlari o‘tdi |
| To‘liq regressiya | **514 passed**, 1 Starlette/httpx deprecation ogohlantirishi; `scratch/20261102-roundtrips-full.xml` |
| TCP yuklama | Har variant 30 ofitsiant ×3; 90 paid, 360 porsiya, 5 445 000 so‘m, 360 done job va 360 arxiv; FK/HTTP/klient fon xatosi 0 |
| Edge va real HTTP readback | 375/1440 px admin/kassir/ofitsiant 6 holati o‘tdi; faol stol egasi ismi to‘g‘ri, boshqa ofitsiant buyurtmasi yashirin, callback xatosi 0 |

Bir xil kontrol/variant 3 takrorning p95 oralig‘i, ms:

| Variant | Create | Add | Send | POS | Checkout |
|---|---:|---:|---:|---:|---:|
| c043484 kontrol | 1139–2152 | 1007–1800 | 1291–1864 | 1393–2153 | 1804–2639 |
| Barcha yangi SQL o‘zgarishlari | 1281–2325 | 1029–2019 | 1428–1976 | 1213–2125 | 1790–2514 |

Har yangi create/add/send/checkout uchun 1 tadan SQL qatnovi, POS uchun ham
1 qatnov kamaydi. Timing o‘zgaruvchan; barcha amallar tezlashdi yoki ≤2 s
mezoni bajarildi deb aytilmaydi. A04 ochiq qoladi. Keyingi ish: target serverda
profil va SQLite navbati bo‘yicha tezlikni yakunlash, haqiqiy printer va
uzoq smena/Wi-Fi qabul sinovlari. PostgreSQL serverida ushbu o‘zgarishlar
alohida integratsion sinovdan o‘tkazilmagan.

Dalillar: `scratch/20261102-roundtrips-before.log`,
`scratch/20261102-roundtrips-after-all.log`, `scratch/20261102-table-reads-before.log`,
`scratch/perf_test_20261102_c043484_control30/results.json`,
`scratch/perf_test_20261102_batched_names30/results.json`,
`scratch/qa_test_roundtrips_browser_20261102/browser_results.json`,
`scratch/20261102-roundtrips-readback.json`.
Ishchi serverga yoki boshqa kompyuterga ushbu bosqich tarqatilmadi.

## Windows ulanish resurslarini yopish — 2026-11-02

Foydalanuvchi o‘rnatishni keyinga qoldirib, tuzatishni davom ettirishni so‘radi.
Brauzer yopilishidagi Proactor WinError 10054 alohida nazoratda takrorlandi:
shutdown xatosidan keyin close/detach bajarilmagan. Windows Python 3.12 socket
transporti uchun startup mosligi qo‘shildi; boshqa protokol/close/shutdown
xatolari yashirilmaydi, pipe transporti va boshqa platformalar o‘zgarmaydi.

| Tekshiruv | Dalil / natija |
|---|---|
| Oldin/keyin callback regressiyasi | Oldin 3 failed / 2 passed; keyin kengaytirilgan 9 passed |
| Haqiqiy Edge, bir xil oqim | Oldin serverda 1 callback xatosi; keyin 3 takror / 18 holatda 0 callback, HTTP yoki sahifa xatosi |
| Qo‘shimcha Proactor TCP uzilish sinovi | 16 ataylab RST, kutilgan 16 stream reset; callback xatosi=0, socketlar yopiq, server active_count=0 |
| To‘liq Python regressiyasi | **504 passed**, bitta Starlette/httpx deprecation ogohlantirishi |

Bu aniq cleanup xatosi tuzatildi. Har qanday tarmoq uzilishi xatosiz bo‘ladi,
30 foydalanuvchida tezlik mezoni bajarildi yoki boshqa kompyuterda o‘rnatildi
degan da’vo yo‘q. A04 tezlik va haqiqiy qurilma/smena qabul shartlari ochiq.
Batafsil: `WINDOWS_TRANSPORT_FIX_2026-11-02.md` va
`scratch/20261102-transport-verification.json`, `scratch/20261102-transport-full.xml`.
Eski ko‘chirish ZIPi yangi tuzatishlarni avtomatik olmaydi; ko‘chirishdan oldin
eng so‘nggi kod va baza asosida qayta yig‘iladi.

## Navbatdagi tekshirilgan o‘zgarishlar — 2026-11-02

Foydalanuvchi siyosatni aniqlashtirdi: **cheklar arxivini faqat admin ko‘radi**.
A11 bo‘yicha savol yopildi. Arxiv ro‘yxati, alohida chek, PDF, reprint va
print-usb yo‘llari faqat `admin` roliga ruxsatli. Kassir, ofitsiant, oshpaz
va developer uchun ham arxivga istisno yo‘q. Kassir navigatsiyasidan arxiv
olib tashlandi; boshqaruv uning kassa hisobotiga ochiladi. Kassa hisobotidagi
arxiv cheki tugmasi ham faqat adminda ko‘rinadi.

| Tekshiruv | Natija |
|---|---|
| Avvalgi xatoni takrorlash | Ofitsiant/kassir uchun arxiv GET 200 qaytargani sabab yangi ruxsat testlari yiqildi |
| Tuzatishdan keyingi Python tekshiruvlari | **495 passed**, bitta Starlette/httpx deprecation ogohlantirishi |
| Frontend test va build | **81 passed**, ajratilgan production build muvaffaqiyatli |
| Haqiqiy Edge, 375/1440 px, admin/kassir/ofitsiant | 6 holat o‘tdi; admin arxivni ochdi; kassir/ofitsiantdan 0 ta arxiv so‘rovi; 0 HTTP/sahifa xatosi |
| Kassirning asosiy ishi | Checkout, kassa cheki navbati va joriy smena hisoboti arxiv huquqisiz ishladi |
| Tenant himoyasi | Admin boshqa restoran arxivini ko‘ra yoki chop eta olmadi; salbiy so‘rovlardan printer job yaralmadi |

Printer navbatiga INSERTdan keyingi ortiqcha refresh SELECT olib tashlandi.
Yangi test oldin 3 ta chek uchun 3 ta ortiqcha SELECTni ko‘rsatdi; keyin 0 ta.
Job ID, vaqt, holat va sozlamalar saqlanadi; rollback joblarni bekor qiladi.
Yangi sintetik TCP nazoratida har bir variantda 90 ta to‘langan buyurtma,
360 porsiya, 5 445 000 so‘m, 360 job/arxiv mos keldi, integrity=ok,
FK/HTTP/klient fon xatosi=0. Biroq **30 foydalanuvchida barcha p95 ≤2 s
mezoni hali bajarilmadi**; bu kichik optimizatsiya to‘liq tezlik tasdig‘i emas.

Brauzer konteksti yopilishida Windows Proactor `WinError 10054` callback
xatosi yana takrorlandi. U sahifadagi 0 xato bilan yashirilmaydi; keyingi
alohida tuzatish sifatida ochiq. Python 3.12 socket transportida shutdown
xatosidan so‘ng close/detach qismiga yetmasligi mahalliy stdlib manbasida
tekshirildi; hozircha transport kodi o‘zgartirilmadi.

A01 dagi runtime oldingi bosqichda amalda yangilandi: mahalliy `/health`
`healthy`, versiya `457acd4` qaytardi. Quyidagi eski bo‘limlardagi chiqarish
holatlari o‘sha tekshiruvlar davriga tegishli tarixiy qaydlardir.
Ushbu yangi o‘zgarishlar testdan o‘tgan manba va build holatida; masofadagi
kompyuterga o‘rnatilgan deb hisoblanmaydi. Foydalanuvchi avval AnyDesk orqali
ko‘chirishni, qolgan tuzatishlarni keyin yangi serverga yangilashni so‘radi.

Dalillar: `scratch/20261102-fixes-python.xml`, `scratch/20261102-fixes-python.log`,
`scratch/20261102-fixes-frontend.log`, `scratch/20261102-build.log`,
`scratch/qa_test_20261102_archive/browser_results.json`,
`scratch/perf_test_20261102_before30/results.json`,
`scratch/perf_test_20261102_after30/results.json`.

## Mustaqil audit bo‘yicha keyingi tuzatishlar — 2026-11-02

Bu bo‘lim 2026-11-01 mustaqil auditining A01–A12 bandlariga tegishli.
Quyidagi natijalar oldingi jadvallarning o‘rniga yangi tekshiruv dalillaridir;
**30 ofitsiant uchun ishlab chiqarishga tayyorlik tasdiqlanmadi**.

| Band | Tuzatish / dalil | Holat |
|---|---|---|
| A01 | Eski `.venv`da jwt yo‘qligi qayta ko‘rsatildi. Requirements’dan toza alohida runtime, offline wheel to‘plami va `pip check` tayyorlandi. To‘liq 487 Python testi shu yangi muhitda o‘tdi. | Ishchi runtime’ga qo‘llash va restart tasdig‘i quyida qayd etiladi |
| A02 | Ixtiyoriy raw diagnostika faqat admin/developerga ruxsatli. Bo‘sh, sample va o‘zgartirilgan matn bilan waiter/cashier ham chetlab o‘tolmaydi. Arxiv oynasi source receipt ID bilan `print-usb` yo‘lidan foydalanadi. | Tuzatildi, API va brauzerda sinovdan o‘tdi |
| A03 | Har ikki Windows WritePrinter yo‘lida qabul qilingan baytlar soni tekshiriladi. 42 baytdan 0/41/None qabul qilinsa job `uncertain`, printed_at=None; avtomatik takror yo‘q. | Soxta spoolerda tasdiqlandi; fizik printer sinovi qoladi |
| A05 | Receipt limit 1–200 va offset≥0. Manfiy/nol/katta limitlar 422. | Tuzatildi |
| A06 | Muvaffaqiyatli backup yo‘q bo‘lsa status=missing/stale=true va health warning_backup. Birinchi maintenance sikli endi ko‘pi bilan 60 soniyada boshlanadi. | Tuzatildi; mustaqil tashqi nusxa verified deb belgilanmaydi |
| A07 | Compressor kontent hashli yangi nomga yozadi, eski URL faylini o‘chirmaydi va mavjud hashli faylni almashtirmaydi. Bundle tekshiruvi snapshotdagi mahalliy rasm havolalarini ham tekshiradi. | Aynan snapshot→compression→copy interleaving regressiyasi o‘tdi |
| A08 | Standalone backup/restore readonly integrity bilan birga foreign_key_check’ni ham talab qiladi. Orphan bazalar rad etiladi. | Tuzatildi |
| A09 | Qayta o‘lchovda 4,43 GiB bo‘sh joy bor edi; backupdan keyin 4,07 GiB. Ish fayllari yoki tiklash nusxalari o‘chirilmadi, updaterning 2 GiB himoyasi pasaytirilmadi. | Hozirgi disk sharti bajarilgan; doimiy monitoring kerak |
| A10 | Login/create/reset/change sxemalarida 72 UTF-8 bayt chegarasi aniq tekshiriladi. Hash/verify ham jim truncation qilmaydi. Mavjud qisqa bcrypt hashlar saqlanadi. | ASCII, kirill va emoji chegaralari sinovdan o‘tdi |
| A12 | Kassir initial/refresh/event yo‘llarida calls GET yubormaydi; Chaqiruvlar tugmalari ko‘rsatilmaydi. | 375/768/1440 px Edge: 0 calls GET, 0 HTTP/brauzer xatosi |
| A11 | Foydalanuvchi javobi asosida arxiv faqat admin uchun yopildi; kassir/ofitsiant/developer ham kira olmaydi. | Yuqoridagi yangi regressiya va brauzer dalillari bilan tuzatildi |
| A04 | Commitdan keyingi xabar jo‘natish yozuvchi qulfini ushlab turmaydi; buyurtma ro‘yxatida bog‘lanishlar bitta join so‘roviga yig‘ildi. Atomic commit/idempotency/tenant himoyalari saqlangan. | Qisman yaxshilandi; ≤2 s mezoni hali bajarilmagan |

Yangi regressiyalar avval 16 failed / 4 passed natija bilan kamchiliklarni
takrorladi. Tuzatishlardan keyin to‘liq yangi runtime tekshiruvi: **487 passed,
0 failed**, bitta kutubxona deprecation ogohlantirishi. Frontend: **81 passed**.
Tayyor production build va kassirning haqiqiy login/refresh yo‘li tekshirildi;
arxivdan oshxona cheki USB tugmasi raw-print o‘rniga receipt IDga murojaat qildi.
Barcha yozuvchi UI/TCP sinovlari yangi sintetik bazada, printer transporti soxta.

Eski bazada 72 baytdan uzun parol yaratilgan bo‘lsa, uning asl oxiri bcrypt
hashdan tiklanmaydi: admin aniq limitga mos yangi parol o‘rnatishi kerak.
Rasm siqish endi eski URL fayllarini saqlaydi; bu sahifa vaznini kamaytiradi,
lekin asl rasmlarni diskdan avtomatik o‘chirish orqali joy tejashni va’da qilmaydi.

### Tezlik o‘lchovi, bir xil 30 ofitsiant ×3, millisekund

| Variant | Create p95 | Add p95 | Send p95 | POS p95 | Checkout p95 |
|---|---:|---:|---:|---:|---:|
| Boshlang‘ich | 1742–2206 | 1246–1986 | 1362–2014 | 1590–2134 | 2095–3732 |
| Commitdan keyin qulfni bo‘shatish | 1119–1842 | 1133–1300 | 1274–2030 | 1561–2106 | 1745–2561 |
| Shu + kamroq SQL qatnovi | 1110–1941 | 1111–1421 | 1258–1730 | 1423–1731 | 2099–2736 |

Har bir variantda 90 to‘langan hisob, 360 porsiya, 5 445 000 so‘m, 360 ta
soxta transportda tugallangan job va 360 arxiv mos keldi; HTTP/timeout/klient
fon xatosi 0, integrity=ok, FK xatosi 0. PDF parallelizmini cheklash uchinchi
gipotezasi barqaror tezlashish bermadi va chiqariladigan koddan olib tashlandi.
Yuqoridagi oraliqlar o‘lchovdagi o‘zgaruvchanlikni yashirmaydi; barcha amallar
uchun 2 soniyalik maqsad bajarilgan deb talqin qilinmasin.

Dalillar: `scratch/audit-fixes-full-pytest.xml`, `scratch/audit-fixes-build.log`,
`scratch/audit_fixes_test_browser/browser_results.json`,
`scratch/audit_fixes_test_baseline30/results.json`,
`scratch/audit_fixes_test_variant30/results.json`,
`scratch/audit_fixes_test_joined30/results.json`,
`scratch/audit_fixes_test_pdfbounded30/results.json`.
QA serverida brauzer konteksti yopilishida bir Windows Proactor WinError 10054
callback qaydi ham kuzatildi; brauzer sahifa xatosi 0 bo‘lishi server jurnalidagi
shu qaydni yo‘q deb hisoblash uchun ishlatilmadi. Sababi tuzatilgan deb da’vo yo‘q.

Keyingi qabul shartlari: A04ni profil asosida yakunlash, A11 siyosat javobi,
Windows transport qaydini alohida takrorlash, real printer va yangi Windows
kompyuterida boot/tiklash, uzoq smena/Wi-Fi sinovi. Bu cheklovlar ochiq qoladi.

Bu hujjat **yakuniy ishga tushirish ruxsati emas**. Tekshirilgan kod `codex/audit-improvements-20261101` tarmog‘ida; ishlab turgan serverning eski muhiti va `frontend/dist` almashtirilmadi. Haqiqiy savdo bazasiga sinov buyurtmasi yozilmadi. USB telefon sinovlari alohida baza va soxta printer transportida bajarildi.

| Bosqich | Bajarilgan ish | Hali tasdiqlanmagan qism |
|---|---|---|
| 0. Tiklash nusxasi | Kod, sozlama, baza va fayllar nusxasi; nazorat summasi va alohida tiklash tekshirildi | Mustaqil tashqi diskdagi nusxa |
| 1. Printer himoyasi | Asl buyurtma/stansiya, takroriy amal himoyasi, TAKROR belgisi va ofitsiant ogohlantirishi | Haqiqiy qog‘oz chiqishi va uzilib-qayta ulanish |
| 2. Xavfsizlik | Mos paketlar, so‘rov hajmi chegarasi, QR token, login chegarasi, restoran/rol chegaralari | Yangilangan muhitni yangi serverga o‘rnatish; test barcha zaiflik yo‘qligi kafolati emas |
| 3. Jonli yangilanish | Uzluksiz hodisalarda yangilanish to‘xtab qolishi tuzatildi; kassir va oshxona hodisalari tekshirildi | Haqiqiy zal Wi-Fi va uzoq uyqudan qaytish |
| 4. Sana va hisobot | Toshkent sanalari, eski javobdan himoya, to‘langan hisob KPI va restoran chegaralari | Yangi serverdagi smena bilan yakuniy pilot |
| 5–6. Tezlik | O‘lchovlar, cheklangan hisobot sahifalari, to‘liq CSV, bitta POS holati so‘rovi, kamroq SQL | 30 ofitsiantda barcha asosiy amallar p95 ≤2 s bo‘lishi |
| 7. Ko‘chirish va zaxira | Boshqa papkada ishlash, avtomatik papkalar, tekshirilgan zaxira/tiklash, nusxa holati va xavfsiz retention | Boshqa haqiqiy kompyuter, avtomatik xizmat yuklanishi, mustaqil disk |
| 8. Qabul sinovi | To‘liq regressiya, 20 parallel amal, jarayon uzilishi va qayta to‘lovdan himoya; mijozdagi bekor login ulanishi tuzatilib, yangi 570 buyurtmali sinov xatosiz tugadi | Tezlik mezoni va 24 soat aralash yuklama sababli **yakunlanmagan** |
| 9. Qurilmalar va chiqarish | Samsung’da buyurtma/yuborish/Tayyor/Yetkazib berdim; admin hisobot sahifasi va CSV; to‘lovdan keyin stol bo‘shashi | Printer tayyor emas; zal Wi-Fi, uyqudan avtomatik tiklanish, yangi server va 1–2 smenalik pilot |

| Oxirgi tekshiruv | Dalil |
|---|---|
| To‘liq Python testi | 456 passed: 394 backend + 62 o‘rnatish/yordamchi test; `scratch/stage8_all_python.txt` |
| 20 parallel holatlarning kengaytirilgan testi | 40 passed; bir xil amal kaliti miqdor/to‘lovni takrorlamadi, oshxonaga takror yuborish ortiqcha job yaratmadi |
| Keyingi yakuniy yordamchi testlar | 65 passed; keyingi yakuniy 4 ta maqsadli test fon xatosi va kechki oddiy xato muvaffaqiyat sifatida yashirilmasligini tekshiradi |
| Frontend | 81 passed; ajratilgan production build muvaffaqiyatli |
| Commitdan oldin/keyin server jarayonini uzish | Har ikki holatda qayta ishga tushirish va bir xil kalitli checkout ikki marta yuborilgach aynan bitta to‘lov: 49 500 so‘m, 4 job/arxiv; elektrni jismonan uzish sinalmadi |
| 10/30/50/100 ofitsiant, har biri 3 takror | Yangilangan vositada 570 to‘langan buyurtma; 2 280 porsiya; 34 485 000 so‘m; 2 280 tugallangan sinov job/arxiv; baza integrity=ok, FK xatosi=0; HTTP va fon xatolari 0; exit 0 |
| Zaxira bilan 30 ofitsiant ×10 | Tuzatishdan keyingi takror: 300 buyurtma; 1 200 porsiya; 18 150 000 so‘m; 1 200 job/arxiv; HTTP va fon xatolari 0; zaxira muvaffaqiyatli; taxminan 127 soniya, **24 soat emas** |
| Haqiqiy telefonning yakunlangan yo‘li | 1 porsiya SINOV Osh, 11 000 so‘m, 2 soxta printer vazifasi; «Tayyor» va «Yetkazib berdim» tekshirildi; kassir API to‘lovidan keyin telefon stolni bo‘sh ko‘rsatdi |

Dastlabki 570 va 300 buyurtmali sinovlar oxirida Windows Python mijozida `WinError 10054` chiqqan, garchi hisoblar mos bo‘lsa ham. Qo‘shimcha diagnostika faqat login uchun ishlatilgan ulanish serverda yopilganidan keyin mijozda 266 soniya saqlanib qolganini ko‘rsatdi. 135 soniyalik kichik nazoratda shu holat qayta xato berdi; login javobidan so‘ng ulanish darhol yopilgan holatda xato chiqmadi. Sinov vositasidagi ortiqcha ulanish tuzatildi. **Yangi 570 buyurtmali sinovda HTTP, o‘lchov va fon xatolari 0 ta.** Fon xatosi qaytsa, yangi vosita uni yashirmay natijani false qiladi. Ilovaning to‘lov kodi yoki server ulanish tartibi bu tuzatish uchun almashtirilmadi. Eski umumiy-pool diagnostikasidagi so‘rov vaqtida yuz bergan ReadError/RemoteProtocolError boshqa holat bo‘lib, uning sababi tasdiqlangan deb yozilmaydi.

Tezlik: jadval soniyalarda, uch takrordagi p95 oralig‘i. p95 — so‘rovlarning 95 foizi uchun chegara; eng sekin so‘rov va barcha telefonlardagi kutish kafolati emas. Windows loopback, haqiqiy login va worker ishlagan; fizik printer, telefon chizish va Wi-Fi vaqti kirmaydi.

| Bir vaqtdagi ofitsiant | Buyurtma yaratish | Taom qo‘shish | Oshxonaga yuborish | Ekran holati | To‘lov |
|---:|---:|---:|---:|---:|---:|
| 10 | 0.50–0.86 | 0.34–0.90 | 0.45–1.01 | 0.84–1.15 | 0.66–1.30 |
| 30 | 1.30–2.14 | 1.14–1.91 | 1.20–2.07 | 1.88–2.17 | 1.89–2.30 |
| 50 | 2.43–3.82 | 1.75–3.39 | 2.36–3.75 | 3.36–4.21 | 4.17–5.09 |
| 100 | 7.31–8.57 | 5.41–5.90 | 5.82–6.04 | 9.61–11.92 | 9.63–11.07 |

30 ofitsiant uchun belgilangan 2 soniyalik mezon hali to‘liq bajarilmadi. 100 foydalanuvchi bilan ma’lumotlar mos saqlangani shu yuklamada tez ishlash tasdig‘i emas. Yuklama vositasi to‘lovlarni ham parallel yuboradi; bu bitta kassirning navbat bilan ishlashi o‘lchovi emas.

| Oxirgi topilgan kamchilik | Tuzatish | Tekshirish |
|---|---|---|
| Disk hajmini o‘qish xatosida juda katta bo‘sh joy deb davom etish | 503 va aniq xato; tekshirilmagan joyga tayanib davom etmaydi | Oldin xato qaytarilgan reproduksiya, keyin test o‘tdi |
| Oldin yaratilgan, yaqinda chop etilgan jobni boshlanishda erta o‘chirish | Saqlash muddati printed_at asosida; yo‘q bo‘lsa created_at | Yangi tugallangan job saqlandi, muddati tugagani o‘chirildi, printing → uncertain saqlandi |
| Ofitsiantning asosiy stol/POS ekranidan «Tayyor»ga to‘g‘ridan-to‘g‘ri kira olmasligi | Sonli «Tayyor» tugmasi qo‘shildi | Haqiqiy Samsung’da tayyor taom va yetkazilganini tasdiqlash ishladi |
| Sinov vositasida bekor login ulanishi va fon xatosi umumiy natijaga kirmasligi | Keraksiz ulanishni darhol yopish; qaytsa xatoni yozish, asl traceback, false va nonzero exit | 135 soniyalik oldin/keyin nazorat, callback xatosi testi va yangi 570 buyurtmali yuklama o‘tdi |

| Keyingi ish | Tugashini nima tasdiqlaydi |
|---|---|
| Tarixiy so‘rov-vaqtidagi transport diagnostikasi | Oldingi umumiy-pool ReadError/RemoteProtocolError qayta yuz bersa alohida kuzatish; ularni tuzatilgan login ulanishi bilan aralashtirmaslik |
| 30 ofitsiant tezligini yakunlash | Mo‘ljallangan serverda bir xil sharoitdagi kamida 3 takror, hisoblar mos va asosiy API p95 ≤2 s; SQLite yetmasa alohida PostgreSQL sinovi va tekshirilgan ko‘chirish rejasi |
| Disk va mustaqil zaxira | Kamida updater talab qilgan 2 GiB haqiqiy bo‘sh joy; alohida disk/tarmoqdagi nusxadan tiklash. Hozir C: taxminan 1 GiB; himoya pasaytirilmagan |
| Haqiqiy printerlar | Eski 6 ta spool ishini egasi tekshiradi; navbat xavfsiz bo‘lgach SINOV cheki, to‘g‘ri stansiya, qog‘oz tugashi/uzilish/noaniqlik tekshiriladi. Eski ishlar o‘chirilmadi |
| Telefon va zal tarmog‘i | Sahifani qo‘lda yangilamasdan qulf/uyqu va Wi-Fi uzilib qaytishi tekshiriladi; fon sinovi hozircha tugallanmagan deb qayd etildi |
| Yangi kompyuter va uzoq sinov | Toza o‘rnatish, Windows qayta yoqilganda xizmat, 24 soat aralash yuklama/smena/zaxira, pul va resurslar tekshiruvi |
| Real ishga tushirish | Yuqoridagi ochiq mezonlardan keyin 1–2 nazoratli smena; oshxona cheki va kassani sanab solishtirish |

**Hozirgi qaror:** 30 ofitsiantli real choyxona uchun barcha ish tugadi deb topshirish mumkin emas. Dasturdagi ko‘p aniq kamchiliklar tuzatildi va avtomatik tekshirildi; qolgan mezonlar ham aniq yozilgan. «Umuman bug qolmagan» degan kafolat berilmadi. Yangi kodni ishchi serverga tarqatish bu tekshiruvlarda bajarilmadi.

Batafsil texnik dalillar: `STAGED_REMEDIATION_2026-11-01.md`, `PERFORMANCE_VERIFICATION_2026-11-01.md`, `SECURITY_VERIFICATION_2026-11-01.md`. Bir xil testning takror yurishi yangi mustaqil test sifatida qo‘shib sanalmagan. Hisobotdagi test va yuklama artefaktlari mahalliy `scratch` ichida saqlanadi.

Eski :18081/:18086 telefon sinov serverlari o‘lchovlardan keyin to‘xtatildi; sinov bazalari saqlandi. Hozirgi :18087 qoldirildi. Ishchi server/xizmat to‘xtatilmadi. Oxirgi vosita tekshiruvi oddiy xato bilan tugagan jarayonning avval yozilgan true natijasini ham rad etadi; yangi to‘rtinchi test va bitta buyurtmali TCP tekshiruvi o‘tdi. Katta yuklama fayllari bu oxirgi qo‘shimcha belgidan oldin olingan, hisob va xato tekshiruvlari to‘liq o‘tgan; tarixiy JSONlar qayta yozilmadi.

Arxivlangan eski sinov papkalarini o‘chirish avtomatik tekshiruvda `blocked by policy` bilan rad etilgan; batafsil sabab berilmagan. ZIP va asl papkalar saqlangan, o‘chirish boshqa yo‘l bilan qayta bajarilmadi.
