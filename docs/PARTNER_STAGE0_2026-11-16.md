# Hisobotlar va ombor: 0-bosqich tekshiruvi

## Manba va lokal natija

- Paketdagi source commit: `871419668c7cb7ddb9eb689ac2a1e0000c98dd69`.
- GitHub connector shu commitni `johodevv/restaron` da topdi. ZIP bilan barcha fayllarning baytma-bayt tengligi tekshirilmagan.
- ZIP boshlang'ich lokal commiti: `c3445085f79223fb8d8c699093c9518295b89744`; branch: `codex/reporting-inventory`. Bu asl Git tarixining davomi emas. Integratsiya ZIP baselinega nisbatan patch orqali qilinadi.
- `py -3.12 -X utf8 partner_tools/setup_local.py`: muvaffaqiyatli. Alohida `backend/.venv_partner`, pip check, npm ci va Vite build o'tdi.
- `backend/.venv_partner/Scripts/python.exe -X utf8 partner_tools/start_local.py`: `http://127.0.0.1:8000`, startup complete. Printer worker bloklangani logda tasdiqlandi. Fizik printer sinovi bajarilmadi.
- Sinov bazasi va login: `scratch/partner_local_test/`. Parol bu hujjatga va Gitga kiritilmagan.
- Brauzer lokal originni ochishga ruxsat bermadi: “The user declined permission ... origin approval gate did not grant access”. Vizual tekshiruv va UI orqali login bajarilmadi. Boshqa brauzer yoki yashirin yo'l bilan aylanib o'tilmadi.
- `node --test frontend/tests/*.test.mjs`: **90 passed**, 0 failed.
- `backend/.venv_partner/Scripts/python.exe -m pytest backend/tests/test_stage6_reports.py backend/tests/test_stage4_report_dates.py backend/tests/test_timeutil_stats_13.py -q`: **25 passed**, 23.59s.
- To'liq 625 Python testi, migratsiya, yangi imkoniyatlar va real savdo tekshirilmagan. Mahsulot funksiyalari o'zgartirilmagan.

## 19 tur bo'yicha mavjud holat

Quyidagi holat kod tahliliga asoslangan; to'liq qabul qilingan funksiya degani emas.

| # | Hisobot | Koddagi asos va yetishmagan qism |
|---|---|---|
| 1 | Umumiy | ReportingService dashboard bor; barcha moliyaviy hodisalar bilan yagona yakun kerak |
| 2 | Buyurtmalar | Order/OrderItem bor; yagona hisobot va drill-down kerak |
| 3 | To'lovlar | payments-report, pagination, butun filtr yakuni va CSV bor; universal to'lov hodisalari oqimi kerak |
| 4 | Kunlar | revenue-chart bor; tushum/savdo/qarz alohida yakunlari kerak |
| 5 | Stollar | Stol, zona va buyurtma bog'lanishi bor; tarixiy bandlik hisoboti kerak |
| 6 | Taomlar | top-items bor; joriy MenuItem nomi ishlatiladi, distinct order yo'q, miqdor int qilinadi; qayta ishlash kerak |
| 7 | Xodimlar | waiter-performance va waiter-kpi-detail bor; tarixiy ism snapshoti yetishmaydi |
| 8 | To'lov turlari | Naqd/karta/Click/qarz/avans maydonlari va yakunlari bor; alohida hisobot kerak |
| 9 | Buyurtma turlari | order_type bor; guruhlangan hisobot kerak |
| 10 | Bekor qilish | Audit log va kitchen-cancellations bor; to'liq hodisa/mablag'/miqdor shartnomasi kerak |
| 11 | Qarzlar | Debt, DebtPaymentRecord va statistikalar bor; davr bosh/oxir qoldig'i kerak |
| 12 | Oldindan buyurtmalar | DepositMovement avans asosi bor; oldindan buyurtma jadvali va kiritish oqimi yo'q |
| 13 | Oldindan buyurtma vaqti | Rejalangan vaqt modeli va hisoboti yo'q |
| 14 | Xizmatlar | Buyurtmadagi xizmat/dastavka ustamasi bor; alohida xizmat katalogi va satrlari yo'q |
| 15 | Ingredientlar | Ingredient/retsept/sarf modellari yo'q |
| 16 | Kirimlar | Xarid va yetkazib beruvchi hujjatlari yo'q |
| 17 | Ingredient harakati | Ombor harakatlari va inventarizatsiya modeli yo'q |
| 18 | Kuryerlar | Delivery manzil/telefon bor; kuryer tayinlash va pul topshirish modeli yo'q |
| 19 | Smenalar | ShiftReportService, X/Z va arxiv bor; haqiqiy sanalgan kassa/farq va to'liq smena hayoti tekshirilishi kerak |

Asosiy dalillar: backend/app/services/reporting.py, core/payment_reports.py,
services/stats_support.py, services/shift_reports.py, models/order.py,
models/debt.py, models/deposit.py, models/receipt.py va frontend PaymentsReportTab.jsx.
Ikkala reference rasm ko'rildi. Ikkinchi rasmdagi 19 tur talab hujjatiga mos.

Hozirgi sana helperi YYYY-MM-DD qabul qiladi, ixtiyoriy soatni qabul qilmaydi.
PaymentsReportTab: bugun/kecha/shu oy va sana inputlari bor. CSV mavjud;
universal Excel/PDF eksporti va barcha hisobotlarning saqlangan nusxalari kerak.
OrderItem.name_snapshot, unit_price, total_price mavjud; kategoriya, standart
birlik va xodim snapshotlari yo'q. Shift preview taom nomini joriy menyudan oladi.
Eski closed_at yo'q bo'lsa ayrim hisobotlar created_at ga qaytadi; bu yangi
hisobotda aniq legacy ogohlantirishsiz yashirilmasligi kerak.

## Bosqichlar va qabul shartlari

1. **Davr va hisobot karkasi:** 24 soat/3 kun/7 kun/shu hafta/shu oy/o'tgan oy/ixtiyoriy vaqt; Asia/Tashkent, UTC saqlash, [start,end). Qabul: yarim tun va chegaradagi hodisalar bir marta hisoblanadi; ochiq/yopiq/qarz alohida.
2. **Savdo va guruhlar:** 1–11 hisobotlarning mavjud ma'lumot bilan bajariladigan qismi. Qabul: bitta taom bir buyurtmada bir necha satr bo'lsa distinct order=1; kg/litr/dona aralashmaydi; qarz qaytishi savdoni ko'paytirmaydi; eski nom o'zgarishsiz.
3. **Eksport va nusxalar:** CSV/XLSX/PDF, qayta ochish, filtr/saralash/drill-down. Qabul: eksport va jami butun filtr bilan teng; nusxa restartdan so'ng o'zgarmaydi; tuzatish yangi revision.
4. **Ombor oqimlari:** mahsulot/birlik, xarid-kirim, retsept versiyasi, boshlang'ich qoldiq, inventarizatsiya, chiqindi/tuzatish. Qabul: boshlang'ich+kirim-chiqim=yakun; takroriy hodisa ikki sarf yozmaydi; retsept o'zgarishi o'tmishni o'zgartirmaydi.
5. **Yetishmayotgan domenlar:** oldindan buyurtma/avans, xizmat va kuryer tayinlash/pul topshirish. Qabul: oldindan vaqt va status saqlanadi; avans va qaytarish alohida hodisa; kuryer hisob-kitobi tekshiriladi. Shundan keyin 12–18 hisobotlar to'liq ishlaydi.
6. **Integratsiya:** alohida patch, nusxadagi eski baza migratsiyasi va qaytarish rejasi, tenant/rol testlari, Python/frontend/build. Qabul: ma'lumot yo'qolmaydi, boshqa restoran ko'rinmaydi, umumiy fayllar egasi integratsiya qiladi.

## Taklif: API va ma'lumot shartnomasi (hali implementatsiya emas)

Mavjud `/api/v1/stats/*` manzillarini o'zgartirmasdan:

- `GET /api/v1/reports/{type}`: from/to RFC3339 offset bilan; timezone=Asia/Tashkent; waiter_id, category_id, order_type, payment_method, sort, cursor, limit (1..100).
- `GET /api/v1/reports/{type}/exports?format=csv|xlsx|pdf`: xuddi shu filtr va hisoblash versiyasi; katta eksport 413 bilan toraytiriladi yoki keyin alohida jobga o'tkaziladi.
- `POST /api/v1/report-snapshots`, `GET /api/v1/report-snapshots`, `GET /api/v1/report-snapshots/{id}`; tuzatish uchun yangi POST va supersedes_id. 201 va Location. GET savdoni o'zgartirmaydi.
- `GET/POST /api/v1/inventory/items`, `/receipts`, `/recipes`, `/counts`, `/waste-documents`; `GET /api/v1/inventory/movements`. Hujjat tasdiqlash holati alohida kelishiladi; tasdiqlangan hujjat reversaldan o'tadi, jimgina tahrirlanmaydi.

Namuna so'rov (sun'iy misol):

```text
GET /api/v1/reports/dishes?from=2026-11-14T19:00:00Z&to=2026-11-15T19:00:00Z&timezone=Asia%2FTashkent&sort=-sales_amount&limit=50
```

```json
{
  "data": [{"menu_item_id": 1, "name": "SINOV somsa", "unit": "piece", "quantity": "120", "orders_count": 35, "sales_amount": "1200000.00", "cancelled_quantity": "0", "returned_amount": "0.00"}],
  "totals": {"sales_amount": "1200000.00", "orders_count": 35},
  "meta": {"timezone": "Asia/Tashkent", "from": "2026-11-14T19:00:00Z", "to": "2026-11-15T19:00:00Z", "calculation_version": "1", "currency": "UZS", "data_status": "complete", "warnings": [], "next_cursor": null}
}
```

Pul decimal-string bo'lib uzatiladi, mavjud pul yordamchilari bilan hisoblanadi.
Miqdor Decimal aniqligida, birlik bo'yicha guruhlanadi. `orders_count` umumiy
yakunda ham distinct, guruhlar sonlarini qo'shib chiqarilmaydi. Noma'lum birlik
`null` va ogohlantirish; ma'lumot yo'q bo'lsa `data_status=not_recorded`, moliyaviy
natija `null`, tasdiqlangan 0 bilan aralashmaydi. Qisman eski tarix `partial`.

Snapshot POST tanasi:

```json
{"type":"dishes","from":"2026-11-14T19:00:00Z","to":"2026-11-15T19:00:00Z","timezone":"Asia/Tashkent","filters":{},"sort":"-sales_amount","supersedes_id":null}
```

Server yakun va satrlarni bir izchil DB snapshotdan o'zi hisoblaydi. Snapshot:
restaurant_id, type, davr, timezone, filtr/saralash, yaratuvchi snapshoti,
created_at, calculation_version, schema_version, warnings va o'zgarmas natija.
Client bergan summalarga ishonilmaydi. Sahifalar orasida o'zgarmas natija kerak
bo'lsa snapshot_id ishlatiladi; cursorning o'zi moliyaviy snapshot kafolati emas.

Yangi sxema takliflari: historical staff ID/name, table/zone, category/name/unit
snapshotlari; recipe version; PaymentEvent (checkout/debt repayment/deposit/refund),
InventoryMovement (source+unique event ID, quantity, unit, cost, reversal_of),
RecipeVersion/RecipeLine, PurchaseReceipt/Line, Count/WasteDocument,
Preorder, ServiceLine, CourierAssignment/Settlement. Har birida restoran egaligi.
Moliyaviy hodisalar bilan mavjud DebtPaymentRecord/DepositMovement bog'lanadi;
ular qayta pul sifatida takrorlanmaydi. Checkout savdo vaqtini, event kassaga
pul tushgan vaqtni belgilaydi; qarz qoldig'i alohida. Bu qoida biznes tasdig'ini kutadi.

401 login yo'q; 403 rol yetarli emas; 404 yozuv/restoran doirasidan tashqarida;
422 noto'g'ri vaqt/filtr; 409 versiya yoki idempotency ziddiyati; 413 katta eksport.
Yangi endpoint xatosi namunasi:

```json
{"error":{"code":"invalid_range","message":"Tugash boshlanishdan keyin bo'lishi kerak","details":[{"field":"to","code":"after_from"}]}}
```

Restoran scope serverdagi foydalanuvchidan olinadi; developer uchun tanlangan
restoran ham tekshiriladi. Ombor narxi/snapshot tasdiqlash admin huquqi bilan;
ofitsiant hisoboti faqat o'z doirasida. Yozishlar bir db sessiyada,
Idempotency-Key va manba hodisasi unique cheklovi bilan; ichki service commit qilmaydi.
Eski yozuvdagi yo'q snapshotlar joriy nom bilan tarixiy fakt sifatida to'ldirilmaydi.

## Integratsiya chegarasi

AdminDashboard.jsx, AdminNavigation.jsx, app/main.py, model eksportlari va
database.py migratsiyasi tahrirlanmagan. Keyingi bosqichda ularga kerakli
router/nav/model ulash va migratsiya alohida integratsiya patchida beriladi.
POS/kassa/xodim/printer egasiga snapshot va hodisa yoziladigan aynan shu
tranzaksiya bo'yicha interfeys taklif qilinadi. Hech narsa remote'ga yuborilmadi.

## Aniqlashtiriladigan biznes qoidalari

1. Sarf oshxonaga yuborishdami, tayyor bo'lgandami yoki yopishdami? Bekor qilingan taom xomashyoga qaytadimi yoki chiqindimi?
2. O'rtacha tannarx yoki FIFO? Qadoq konversiyalari qanday? Boshlang'ich qoldiqni kim kiritadi?
3. Kuryer, oldindan buyurtma, avans qaytarish va alohida xizmatlar amalda qanday yuritiladi?
4. Yakuniy nusxani kim yopadi, kim tuzatadi? Tuzatish yangi revision bo'lishini tasdiqlash kerak.
5. Eski yopilish vaqti/snapshot yo'qligi unknown sifatida qolsinmi? Taxminiy tarix kiritilmaydi.
6. O'chirilgan xodimning ochiq hisoblari kimga o'tadi? Tarixda ism saqlanadimi yoki anonim belgi kerakmi?
7. Bir bosishda qarz/aralash yopishda yetishmagan ma'lumot uchun qaysi oyna ochiladi? Bu POS egasi bilan birgalikdagi qaror.

Promptdagi navbat bo'yicha mahsulot kodini yozish alohida “boshlang”dan keyin.
Bu so'rov 0-bosqichni bajarish deb olindi. Yuqoridagi biznes qarorlarisiz
ularga bog'liq ombor va moliyaviy yozishlar implementatsiya qilinmaydi.
