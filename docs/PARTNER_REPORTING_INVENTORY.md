# Hisobotlar va ombor: yetkazish va tekshiruv

> **Integratsiyadan keyingi holat (2026-11-17):** quyidagi partner topshirish tarixidan keyin POS checkout hook birlashtirildi. `inventory_checkout_policy=off|warn|block` qo‘llanadi, standart `off`; ombor boshqaruvi foydalanuvchi talabiga ko‘ra interfeysda yashirilgan. Eski patchlarni qayta qo‘llamang. Brauzer regressiyasi va 634 backend / 100 frontend / 85 operatsion test o‘tdi. Avvalgi supervisor testidagi xato amaldagi operatsion run bilan qayta tekshirildi va o‘tdi. Hozirgi natijalar, tezlik mezonidagi qolgan cheklov va joyida printer sinovi [ishga tushirish hisobotida](LAUNCH_READINESS_2026-11-17.md). Pastdagi oldingi topshirish natijalari tarixiy dalil bo‘lib qoladi; ular hozirgi versiya holati emas.

## Kelishilgan doira

2026-11-17 dagi javoblar 4_OCHIQ_SAVOLLAR.md dagi tegishli savollarni aniqlashtirdi:

- Sarf hisob yopilganda yoziladi.
- Bekor qilingan sarf xomashyoga qaytariladi; qaytarish asl hujjatdagi miqdor va qiymatni teskari yozadi.
- Tannarx harakatlanuvchi o‘rtacha xarid qiymati bilan hisoblanadi. FIFO ishlatilmaydi.
- Boshlang‘ich qoldiqni admin kiritadi. Nol qoldiq ham alohida tasdiqlanadi.
- Yozish va tuzatishlar admin/developer roliga tegishli. Kassir ombor narxi yoki uning saqlangan hisobotini ko‘rmaydi.
- Kuryer oflayn yuritiladi. Oldindan buyurtma hozir kerak emas. Katalogda bu uchta yo‘nalish `not_used`, sun’iy nol natija emas.

Avvalgi talablar davom etadi: sinov faqat ajratilgan bazada, jonli domen/printerga murojaat yo‘q; umumiy fayllar tahrirlanmaydi; API xatolari `detail` formatida; noma’lum tarix qayta yaratilmaydi.

## Amaldagi qismlar

Integratsiyadan keyingi menyu: **Xulosa → Ofitsiantlar KPI → Batafsil hisobotlar → Cheklar arxivi → Taom bekor qilishlar → Qarzlar**. Bo‘limlar tepada qotib turadi, mazmun ichida skroll ishlaydi. Mijoz so‘roviga ko‘ra **Ombor va retseptlar** boshqaruvi interfeysdan olib tashlangan; ombor API va tarix o‘chirilmagan. Kassirning mavjud rol chegaralari saqlanadi.

2026-11-17 qulayliklar: bitta umumiy sana-soat filtri barcha olti bo‘limda saqlanadi; Xulosa oldingi davr bilan taqqoslanadi; nol yoki noma’lum oldingi summa uchun foiz uydirilmaydi. Savdo va real pul tushumi alohida. Hozirgi ochiq hisoblar joriy holat deb belgilanadi. Taom/kategoriya satridan tegishli buyurtmalar modalda sahifalanadi. Hisobot turlari guruhlangan, CSV/Excel/PDF bitta yuklash menyusida. Ichki katalog 22 tur; mijoz tanloviga ko‘ra 3 ombor va 3 ishlatilmaydigan yo‘nalish tanlash ro‘yxatida yashirilgan, eski API/snapshotlar ishlashda davom etadi.

Yangi **Kategoriyalar**, **Zonalar**, **Chegirmalar** hisobotlari qo‘shildi. Kategoriya yangi OrderItem yaratilganda `category_name_snapshot`ga yoziladi, yakuniy chek JSONiga ko‘chadi. Eski satrlar joriy kategoriya bilan to‘ldirilmaydi; alohida noma’lum guruhda ko‘rsatiladi. Kategoriya/taom summalari satr narxidan; xizmat va umumiy chegirma ularga taqsimlanmaydi. Hisoblash versiyasi 3; eski saqlangan nusxalar o‘zgarishsiz qoladi.

Yopilgan Z-smenada kassa bir marta sanaladi: boshlang‘ich naqd + smenada qayd etilgan naqd harakat + qayd etilmagan qo‘shimcha kirim − qo‘shimcha chiqim = kutilgan naqd. Sanalgan − kutilgan = farq. Sanoq muallifi/vaqti va audit atomik saqlanadi; parallel ikkinchi sanoq 409. X-hisobot va ochiq smena qabul qilinmaydi. Bu qo‘shimcha kirim/chiqim — avtomatik xarajatlar daftari emas; dasturda allaqachon hisoblangan avans/to‘lov takror kiritilmaydi.

Migratsiya faqat nullable ustunlar qo‘shadi (`order_items`, `shift_reports`), tarixni qayta yozmaydi. Yangilashdan oldin zaxira olinadi. Kodni qaytarishda qo‘shilgan ustunlar va yangi sanoq/snapshotlar saqlanadi; ustunlar o‘chirilmaydi va keyingi savdolar mavjud bazaga eski zaxira ustidan yozilmaydi. Lokal sinov nusxasi zaxiralandi; choyxonadagi domen/printerga tegilmadi.

| Tur | Manba va cheklov |
|---|---|
| Umumiy | Yopilgan savdo, real pul hodisalari, yangi qarz, chegirma va ustama alohida. Refundning yo‘q tarixi `null`. |
| Buyurtmalar | Yopilgan buyurtma va yakuniy chek snapshotlari; konkret tarixiy buyurtma tafsilotini ochish. |
| To‘lovlar | Checkout naqd/karta/Click, qarz qaytishi va avansning real kassaga ta’siri alohida hodisalar. Kassir ismi faqat audit dalili bo‘lsa. |
| Kunlar | Yopilish vaqti Asia/Tashkent kuni bo‘yicha guruhlanadi. |
| Stollar | Tarixiy chekdagi stol/zona. Bandlik hodisalari bo‘lmagan tarixdan davomiylik chiqarilmaydi. |
| Taomlar | Chekdagi nom/birlik/miqdor/narx, distinct order soni, saralash. Kg/litr/dona alohida. |
| Xodimlar | Chekdagi tarixiy ism, buyurtmalar, savdo, o‘rtacha chek va xizmat ulushi. |
| To‘lov turlari | Pul hodisalari usul bo‘yicha; qarz qaytishi savdo sifatida takrorlanmaydi. |
| Buyurtma turlari | Zalda, С собой, Доставка. |
| Bekor qilishlar | Mavjud auditdagi vaqt, sabab/miqdor va tarixiy xodim dalili. Yo‘q tafsilot to‘ldirilmaydi. |
| Qarzlar | Boshlang‘ich + yangi − qaytgan = yakun. Oldingi qaytarish tarixi to‘liq bo‘lmasa qoldiq noma’lum. |
| Oldindan buyurtmalar | Foydalanuvchi qarori bo‘yicha hozir ishlatilmaydi. |
| Oldindan buyurtma vaqti | Foydalanuvchi qarori bo‘yicha hozir ishlatilmaydi. |
| Xizmatlar | Buyurtmaga yozilgan xizmat va yetkazish ustamalari; mavjud bo‘lmagan alohida xizmatlar uydirilmaydi. |
| Ingredientlar | Retsept bo‘yicha yozilgan sarf, chiqindi, qoldiq va qiymat. Mustaqil o‘lchanmagan real oshxona sarfi noma’lum. |
| Kirimlar | Mahsulot, birlik, miqdor, xarid qiymati, yetkazib beruvchi va hujjat muallifi. |
| Ingredient harakati | Davr boshidagi ledger yig‘indisi + davr kirimi − chiqimi = davr oxiri. Oldingi tarix SQLda jamlanadi. |
| Kuryerlar | Kuryer oflayn ishlashi sabab hozir ishlatilmaydi. |
| Smenalar | Mavjud X/Z snapshotlari. X va Z bir-biriga qo‘shilib qayta savdo deb olinmaydi. Sanalgan kassa/farq yozilmagan bo‘lsa noma’lum. |

Bugun va oxirgi 24 soat farqlanadi. 3/7 kun, shu hafta, shu oy, o‘tgan oy, soniyagacha ixtiyoriy oraliq mavjud. Shu hafta/oy hozirgacha; barcha intervallar [boshlanish,tugash).

Hisobot jadvali sahifalanadi; jami va eksport butun filtrga tegishli. CSV/XLSX/PDF eksportlarida davr, vaqt zonasi, versiya, ogohlantirish va jami bor. XLSX kataklari formulani bajarmaydigan matn; juda uzun katak jimgina kesilmaydi, CSV tanlash so‘raladi. PDF Unicode shrift bilan, uzun yozuvlar sahifaga oqadi.

## Tarix va saqlangan nusxalar

Yakuniy ReceiptArchive birlamchi tarixiy dalil. Bo‘lmasa OrderItem.name_snapshot va yozilgan narxlar ishlatiladi; tarixiy birlik noma’lum bo‘lsa `quantity=null`. Joriy menyu/xodim/kategoriya eski tarixga o‘rniga qo‘yilmaydi. Taomga umumiy chegirma/xizmat taxminiy taqsimlanmaydi. Yetishmagan pul summasi nolga almashtirilmaydi.

ReportSnapshot jadvali davr, filtr/saralash, yaratuvchining tarixiy ismi, vaqt zonasi, hisoblash versiyasi va natijani saqlaydi. GET natijani qayta hisoblamaydi. Admin tuzatishni yangi `supersedes_id` li nusxa sifatida yaratadi; eski nusxa o‘zgarmaydi. Kassir ombor snapshotini ID orqali ham, eksport orqali ham ocha olmaydi.

## Ombor shartnomasi

InventoryItem asosiy birligi kg/l/dona va 6 kasr aniqligidagi qoldiq/qiymatni saqlaydi. g→kg, ml→l konversiyalari aniq; mos kelmagan birlik va noma’lum qadoq konversiyasi qabul qilinmaydi.

InventoryDocument/InventoryMovement o‘zgarmas ledger. Opening/receipt/waste/count/reversal hujjatlari mavjud. Opening bir marta yoziladi; tuzatish yangi hujjat yoki reversal bilan. Sanash miqdori yakuniy fizik qoldiqni anglatadi, farq o‘rtacha tannarxda yoziladi. Nol qoldiqdan noma’lum tannarx bilan ortiqcha qiymat yaratilmaydi; narxli kirim kerak. Yetarli qoldiqsiz sarf yoki qiymatsiz manfiy qoldiq 409.

Hujjatdagi narx tanlangan birlik uchun: 2000 g × 10 so‘m/g = 2 kg va 20000 so‘m. O‘rtacha tannarx umumiy qoldiq qiymati / asosiy birlik qoldig‘i. Birliklar jami bitta son qilib qo‘shilmaydi.

Retsept har safar yangi RecipeVersion. Sarf asl recipe_version_id bilan yoziladi. Retsept o‘zgarishi eski sarfni o‘zgartirmaydi. `event_key` takroriy so‘rovni qaytaradi; ayni kalitda boshqa tana 409; restaurant lock parallel yozishlarni ketma-ket qiladi. Bir hujjatning barcha satrlari bir db sessiyada; ichki service commit qilmaydi. Reversal ikki marta yozilmaydi va asl miqdor/qiymatni qaytaradi.

## Muhim: checkout ulanishi alohida

**Asosiy ishchi nusxada avtomatik POS sarfi hali ulanmagan**, chunki order_payments.py boshqa dasturchiga tegishli. UI avtomatik sarf faol emasligini ko‘rsatadi.

`deliverables/inventory-checkout-integration.patch` OrderPaymentService.checkout_order ichida ayni to‘lov tranzaksiyasiga InventoryService.consume_checkout chaqiruvini qo‘shadi. Owner bu patchni ko‘rib qo‘llashi kerak. Birinchi checkout sarf yozadi, replay qayta yozmaydi; qoldiq yetmasa to‘lov, qarz, chek va sarf birga rollback bo‘ladi. Retsepti yo‘q taomga sarf uydirilmaydi. To‘lovdan oldin bekor qilingan taom hali sarflanmagan bo‘ladi. To‘lovdan keyingi ombor qaytarishi adminning asl sarf hujjatini qaytarishi bilan bajariladi; bu alohida moliyaviy refund yaratmaydi. Qisman to‘langan chekni taom bo‘yicha moliyaviy qaytarish bu modulga kiritilmagan.

Integration patch umumiy faylga qo‘llanmagan. Sinov uning chaqiruvini xotiradagi checkout klassiga ulab, haqiqiy lokal API tranzaksiyasida bajaradi. Bir vaqtning o‘zida POS ownerning checkout o‘zgarishlari bo‘lsa patchni qo‘lda moslashtirish kerak; ko‘r-ko‘rona qo‘llanmaydi.

## API

- GET /api/v1/stats/report-catalog — 19 tur.
- GET /api/v1/stats/reports/{type}?restaurant_id=&from_at=&to_at=&sort=&offset=&limit=
- GET /api/v1/stats/reports/{type}/export?format=csv|xlsx|pdf — barcha filtrlangan satrlar.
- GET /api/v1/stats/report-orders/{id} — tarixiy chek/taom tafsiloti, printerga yubormaydi.
- POST /api/v1/stats/report-snapshots — admin yangi nusxa/tuzatish yaratadi.
- GET /api/v1/stats/report-snapshots, /{id}, /{id}/export
- GET/POST /api/v1/stats/inventory/items, /documents, /recipes
- GET /api/v1/stats/inventory/menu-items, /status

Restoran doirasi serverdagi userdan olinadi; developer tanlagan restoran bilan ishlaydi. Barcha yozishlar admin/developer. Xatolar 400/401/403/404/409/413/422 va mavjud `detail` tanasida. Parametrlar Pydantic/FastAPI bilan validatsiya qilinadi. 50000 satrdan katta savdo/eksport yoki davr harakatlari 413; eski ombor boshlang‘ichi SQL agregat bilan olinadi. Xatoda yashirin qisman hisobot berilmaydi.

## Migratsiya va qaytarish

Yangi 5 jadval: report_snapshots, inventory_items, inventory_documents, inventory_movements, inventory_recipe_versions. Mavjud jadval ustuni/FK/eksportlari o‘zgartirilmagan. stats importi orqali modellar metadata’da startupdan oldin ro‘yxatga olinadi; mavjud create_tables yangi jadvallarni yaratadi. Qadimgi savdolarga sarf yoki snapshot backfill qilinmaydi.

`partner_tools/migrate_reporting_copy.py` source SQLite bazani faqat o‘qib, scratch ichida yangi backup nusxa yaratadi va faqat qo‘shimcha jadvallarni qo‘shadi; integrity_check va foreign_key_check bajaradi. Mavjud fayl ustiga yozmaydi. Sinov eski sales yozuvi va source fayl baytlari o‘zgarmaganini tekshiradi. Alohida lokal partner_test.db nusxasida ham bajarildi; jonli baza berilmagan va tekshirilmagan.

Tarqatish tartibi: owner to‘xtatilgan tizimdan backup oladi; source patchni tekshiradi; nusxada migratsiya/roll-forwardni sinaydi; checkout integration patchni birlashtiradi; keyin mavjud release jarayoni bilan chiqaradi. Bu chat deploy bajarmadi.

Rollback: yangi route/UI va checkout hookni eski releasega qaytarish mumkin. Yangi ledger/snapshot jadvallari o‘chirilmaydi, saqlanadi. Yangi hujjatlar yozilganidan keyin eski backupni tiklash ularni yo‘qotishi mumkin; bunday restore avtomatik bajarilmaydi. Omborda tuzatish reversal orqali, tasdiqlangan tarix ustiga yozish orqali emas.

## Testlar va ochiq cheklovlar

Test dalillari scratch/partner_local_test/*tests.log va *coverage.log da. Yangi xizmatlar coverage o‘lchovida SQLAlchemy greenletlari hisobga olinishi uchun `coverage run --concurrency=greenlet,thread` ishlatiladi; avvalgi oddiy tracer natijasi to‘liq async yo‘llarni o‘lchamagan.

- To‘liq regressiya runi: 657 passed, 1 failed, 1 skipped; xato oldingi o‘zgarmagan Windows supervisor testida (`orphan child survived`). Bu run keyingi qo‘shimcha qoldiq va noma’lum pul testlaridan oldin boshlangan.
- Qayta davom ettirishdan keyingi focused run: **62 passed**, 47.85s. Yangi xizmatlar statement coverage **92%**: inventory 85%, inventory_reports 94%, report_catalog 94%, report_exports 100%, reporting_periods 98%. Hisobot faqat shu besh xizmat moduliga tegishli, butun repo qamrovi deb talqin qilinmaydi.
- Frontend yakuniy run: **98 passed**, 0 failed; Vite build muvaffaqiyatli (6.12s). API transporti, noto‘g‘ri HTML eksporti, eski 401 javobi yangi loginni o‘chirmasligi, interfeys renderi va davr testlari bor.
- Qoldiqni nolga tushiradigan qaytarish yashirin qiymat qoldig‘ini o‘chirib yubormasligi, haddan katta qiymatning 500 emas 400 bilan qaytishi va checkout uchun ajratilgan amal kalitlari ham testdan o‘tdi.
- Davom ettirishdan keyingi yakuniy to‘liq regressiya: **660 passed, 1 failed, 1 skipped**, 547.56s. Xato: tests/test_windows_autostart.py::SupervisorTests::test_supervisor_crash_cleans_descendants_and_releases_lock — orphan child survived. Bu test va server_manager.py o‘zgartirilmagan. Uning sababi va tuzatishi hali ochiq; butun repo yashil yoki bugsiz deb e’lon qilinmaydi. Testlar nol tarmoq/printer transporti bo‘lgan ajratilgan pytest bazalarida.
- Module documentation auditi UTF-8 rejimida o‘tdi: mahalliy Markdown linklari topilgan doirada to‘g‘ri. Alohida frontend AGENTS/context topilmagani haqida warning bor; yangi komponent ota loyiha qoidalari va bu hujjatdagi mavjud modul kelishuviga tayanadi. Fayl borligining o‘zi semantik tekshiruv dalili deb olinmadi.
- Sinov PDF Poppler bilan rasmga aylantirib tekshirildi; XLSX openpyxl bilan ochildi va `=SUM(...)` katagi `s` (matn) ekanligi tekshirildi.
- Brauzerga foydalanuvchi ruxsati olingan, lekin saqlangan origin/managed policy blokladi. Keyin ruxsat sozlamasi o‘zgargani tasdiqlanmagani uchun cheklov aylanib o‘tilmadi. Haqiqiy brauzer E2E, responsive ko‘rinish va foydalanuvchining barcha qo‘l amallari tasdiqlanmagan. Render/transport testlari buning o‘rnini bosmaydi.
- Haqiqiy printer, jonli domen va haqiqiy eski mijoz bazasi tekshirilmagan.
- Boshqa ownerning POS/xodim/printer vazifalari bu patchga kiritilmagan.

ZIP baseline c3445085f79223fb8d8c699093c9518295b89744; paketning asl source commiti 871419668c7cb7ddb9eb689ac2a1e0000c98dd69. Branch codex/reporting-inventory. Git/patchga .env, login/parol, bazalar, PDF sinovlari va loglar kiritilmaydi.


## Topshirish holati

2026-11-17: bu doiradagi implementatsiya va patchlar tayyor. ZIP baseline nusxasiga source patch amalda qo‘llanib tekshirildi; keyingi checkout integratsiya patchi ham git apply --check dan o‘tdi. Umumiy fayllar bilan hash/diff mosligi tekshirildi. Yakuniy ZIP faqat source patchlar, commit/baseline identifikatorlari va topshirish hujjatlarini o‘z ichiga oladi; lokal baza, login, .env, test loglari yoki build natijalari yuborilmaydi.

Qolgan tashqi ishlar: POS owner checkout integration patchini birlashtiradi; brauzer origin cheklovi ochilgach UI/E2E sinovi qilinadi; Windows supervisorning avvalgi test xatosi o‘z owneri bilan alohida hal qilinadi. Bular bajarilgan deb ko‘rsatilmaydi. Jonli tarqatish amalga oshirilmagan.
