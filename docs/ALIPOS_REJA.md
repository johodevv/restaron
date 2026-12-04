# RestAron → AliPos uslubi: ish rejasi va bo'linishi

Sana: 2026-12-04. Ma'lumotnoma: `docs/ALIPOS_DIZAYN_MALUMOTNOMA.md` (AliPos wiki'dan yig'ilgan
ekranlar, tugmalar va hisobotlar). Manba: https://wiki.alipos.uz/uz/

## Maqsad
Choyxona xodimlari AliPos'ga o'rgangan. Ofitsiant ilovasi AliPos Waiter bilan **hamma joyda bir xil**
bo'ladi (nomi va logotipidan tashqari), hisobotlar bo'limi AliPos «Отчет» bilan bir xil bo'ladi.

## Egasining qarorlari (o'zgartirmang)
- PIN yo'q: kirish login + parol, lekin AliPos ko'rinishida.
- Kassa va to'lov ekrani o'zgarmaydi. Hisobni faqat admin va kassir yopadi; ofitsiantda «Закрыть заказ» yo'q.
- Lokal https manzil yo'q. Server o'chsa / internet yo'q bo'lsa — aniq xabar (1033/530, 502, telefon oflayn).
- Printer holati AliPos'dagidek (ESC/POS holat so'rovi, «Проверить связь», «Тестовая печать»).
- AliPos Waiter'dagi hamma narsa: mehmonlar, taom bo'yicha «С собой», stolda bir nechta buyurtma,
  «пречек»dan keyin bloklash + to'q sariq stol, tayyor izohlar.
- «На кухню» muvaffaqiyatli bo'lsa — stollar ro'yxatiga qaytish; xato yoki yangi taom yo'q bo'lsa — buyurtmada qolish.
- Hisobotlar: AliPos ro'yxati, ustunlari va ko'rinishi; bekor qilish sabablari AliPos'dagidek; tiklash YO'Q;
  ABC/XYZ va hafta kunlari bor; «Печатать» chek printeriga; nomlar tilga qarab AliPos atamalari;
  kassa tranzaksiyalari yo'q, «Финансы»da faqat «Кассовые смены»; «Расходы/Внесение» — smena yopilishidagi summalar.
- Printerlar: kassa (mijoz cheki) printeri USB orqali (Windows printer nomi), oshxona printerlari LAN orqali (IP).
- Bitta stolga har qanday ofitsiant kiradi va har qanday taomni o'zgartiradi; savdo taom qo'shgan ofitsiantga yoziladi.
- AliPos logotipi, nomi va fayllari (belgi, rasm, shrift) ko'chirilmaydi — o'xshash ochiq belgilar (lucide) ishlatiladi.

## Bo'linish
- **Opus (qiyin, arxitektura)** — O-qismlar. Har birini boshlashdan oldin egasidan ruxsat so'raladi.
- **Sonnet 5.5 (oson)** — S-qismlar. Har bir S-qism qaysi O-qismdan keyin boshlanishi yozilgan.

| # | Kim | Qism | Holat |
|---|---|---|---|
| O1 | Opus | Printer holati yadrosi: ESC/POS holat protokoli, 15 s so'rov, API, chek yuborishga ulash, simulyator, testlar | tayyor (2026-12-04, commit qilinmagan) |
| O2 | Opus | Aloqa holati yadrosi: xato turlarini aniqlash (502/530/oflayn), oxirgi aloqa vaqti, service worker xato sahifasi | tayyor (2026-12-04, commit qilinmagan) |
| O3 | Opus | `WaiterDashboard.jsx` ni hook/komponentlarga ajratish, yangi dizayn bayrog'i, «На кухню»dan keyin navigatsiya | tayyor (2026-12-04, commit qilinmagan) |
| O4 | Opus | Bekor qilish sabablari: model, admin API, yuborilgan taomni kamaytirish/o'chirish va buyurtmani bekor qilishda tekshiruv | tayyor (2026-12-04, commit qilinmagan) |
| O5 | Opus | Taom bo'yicha «С собой»: maydon, API, oshxona va mijoz chekida | tayyor (2026-12-04, commit qilinmagan) |
| O6 | Opus | «Пречек» bloki: holat, tahrirlashni taqiqlash, bekor qilish huquqi, stol holati API'da | tayyor |
| O7 | Opus | Mehmonlar: model, taomni mehmonga bog'lash, mehmonlar bo'yicha hisob (kassada) | tayyor |
| O8 | Opus | Stolda bir nechta buyurtma: «bitta stol — bitta hisob» qoidasini o'zgartirish, ko'chirish/birlashtirish/to'lov/hisobotlar | tayyor |
| O9 | Opus | Hisobotlar backend: «Итоговый» ma'lumotlari, ABC/XYZ, hafta kunlari, chek printeriga chop etish | tayyor |
| S1 | Sonnet | Admin: printerlar ro'yxatida «Состояние» ustuni, «Проверить связь», «Тестовая печать» (O1 dan keyin) | tayyor (2026-12-04) |
| S2 | Sonnet | Aloqa xabari satri dizayni va matnlari (uz/ru), xato sahifasi dizayni (O2 dan keyin) | tayyor (2026-12-04) |
| S3 | Sonnet | Telefon ilovasi: `manifest.webmanifest`, belgilar (192/512/180 PNG), `index.html` meta; service worker QO'SHMANG | |
| S4 | Sonnet | Maket: AliPos Waiter ekranlari va hisobotlar (HTML), egasi tasdiqlashi uchun | |
| S5 | Sonnet | Ofitsiant ekranlari AliPos ko'rinishida (O3 dan va S4 tasdiqlangandan keyin): stollar, menyu, taom oynasi, buyurtma, «⋯», «Рассчитать», «Смена», kirish ekrani | |
| S6 | Sonnet | Tayyor izohlar ro'yxati: admin sozlamasi va taom oynasidagi tanlov | |
| S7 | Sonnet | O4–O8 uchun ekranlar: sabab tanlash oynasi, «С собой» tugmasi, «Пречек» rangi, «Гость» yorliqlari, «1 заказ ▾» | |
| S8 | Sonnet | Hisobotlar ekranlari AliPos'dagidek (O9 dan keyin): ro'yxat, umumiy panel, «Итоговый» plitkalari, jadvallar | |
| S9 | Sonnet | Tarjimalar (uz/ru/en) va qo'llanma matnlari | |

## Sonnet uchun qoidalar
1. Pul, chek, oshxonaga yuborish va hisobot hisob-kitobiga tegmang. Faqat ko'rinish va O-qismlar bergan API.
2. Har bir o'zgarishdan keyin:
   - Bir marta: `cd backend && .venv\Scripts\python.exe -m pip install -r requirements-dev.txt pytest-timeout`
     (loyiha `.venv`ida pytest yo'q; tizimdagi Python'ning FastAPI'si eski, unda testlar yiqiladi)
   - `cd backend && set PYTHONPATH=C:\RestAron;C:\RestAron\backend && .venv\Scripts\python.exe -m pytest tests -q`
     (testlar vaqtinchalik bazada ishlaydi; `partner_tools` uchun PYTHONPATH kerak)
   - ildizdan: `backend\.venv\Scripts\python.exe -m pytest tests -q`
   - `cd frontend && node --test tests/*.mjs` va `npm run build`
3. Hech qachon shu kompyuterda `RESTARON_ISHGA_TUSHIR.bat` / `server_manager.py` ni ishga tushirmang:
   bu yerda haqiqiy Cloudflare tunnel sozlamasi bor. Lokal ko'rish uchun `.claude/launch.json` dagi
   `restaron-local` (faqat uvicorn, 127.0.0.1:8000).
4. Commit faqat o'zgargan fayllar bilan (qator oxiri farqi bor eski fayllarni qo'shmang). Push egasi
   ruxsatidan keyin, ikkala branchga: `codex/pos-reporting-integration` va
   `codex/audit-improvements-20261101` (choyxona shundan yangilanadi). Force push yo'q.
5. Tarjima: `frontend/src/utils/interfaceLabels.json` da `[uz, ru, en]` qatorlar.
6. AliPos fayllarini ko'chirmang; belgilar `lucide-react` dan.

## O-qismlar tugagach shu fayl yangilanadi
Har bir O-qism tugaganda: nima qilingani, API manzillari, maydonlar, qaysi fayllar va Sonnet uchun
aniq vazifa (S-qism) shu yerga yoziladi.

### O1 — Printer holati yadrosi (tayyor)
**Nima qilindi**
- `backend/app/core/printer_status.py` — ESC/POS holat so'rovi (DLE EOT 1–4), javob baytini ajratish,
  holat kodlari, model nomi (GS I), `StatusBook` (oxirgi holat, printer javob berishi-bermasligi, printer qulfi).
- `backend/app/core/printer_service.py` → `print_to_network_printer`: har bir chek BITTA ulanishda.
  Javob beradigan printer chekdan oldin so'raladi: qog'oz yo'q / qopqoq ochiq / xato bo'lsa chek
  yuborilmaydi, navbatda kutadi va printer tuzalgach o'zi chiqadi. Chekdan keyin yana so'raladi: chek
  davomida qog'oz tugasa — «aniq emas» (operator hal qiladi). Javob bermaydigan printer bir marta
  aniqlanadi va keyin eski (sinovdan o'tgan) usulda, savolsiz chop etiladi.
- `backend/app/core/printer_monitor.py` — fonda har `PRINTER_STATUS_POLL_SECONDS` (15) soniyada
  sozlangan printerlarni so'raydi; chek chiqarayotgan printerga tegmaydi; holat o'zgarsa admin/kassir/
  developer'ga websocket xabari yuboradi. `main.py` lifespan'da ishga tushadi va to'xtaydi.
- Sozlamalar (`config.py`, `.env.example`): `PRINTER_STATUS_POLL_SECONDS=15` (0 = o'chiq),
  `LAN_PRINT_CONFIRM_TIMEOUT=3.0`.
- Testlar: `tests/test_printer_status.py` (soxta ESC/POS printer bilan), `tests/test_lan_print_latency.py` qayta yozildi.

**API (prefiks `/api/v1/receipts`)**
- `GET /printers/status` — rollar: admin, cashier, developer (ofitsiantga 403). Printerga hech narsa
  yubormaydi, oxirgi tekshiruvni beradi. Javob: `{printers: [...], count}`; har bir qator:
  `slot` (`customer|kitchen1|kitchen2|bar`), `label`, `printer` (IP:port yoki Windows nomi yoki `null`),
  `transport` (`lan|usb|null`), `state`, `label_ru`, `detail` (o'zbekcha izoh), `blocking` (bool),
  `checked_at` (ISO UTC), `latency_ms`, `supports_status` (`true|false|null`), `model` (bo'lishi mumkin).
  `bar` bo'sh bo'lsa kassa printeri ko'rsatiladi (chek ham shunga ketadi).
- `POST /printers/check` `{printer: "192.168.1.50:9100"}` — «Проверить связь»: printerni hozir so'raydi
  (model nomi bilan), chek chiqarmaydi. Javob: `{printer, state, label_ru, detail, blocking, checked_at,
  latency_ms, supports_status, model?, transport}`. Printer ayni paytda chek chiqarayotgan bo'lsa
  5 s kutadi, keyin `409` («Printer hozir chek chiqaryapti…»).
- `POST /printers/test-print` `{printer}` — «Тестовая печать» (oldindan bor, o'zgarmadi).
- Websocket: `{type: 'printer_status', printer: '<IP:port>', status: {...yuqoridagi qator maydonlari}}`
  faqat holat o'zgarganda. Frontendda: `useWebSocket().addEventListener('printer_status', cb)`
  (qaytgan funksiya obunani bekor qiladi).

**Holat kodlari → AliPos matni** (`label_ru` backend beradi; uz/en uchun tarjima qo'shing)
| state | ru (AliPos) | uz | rang |
|---|---|---|---|
| ok | в порядке | Hammasi joyida | yashil |
| paper_near_end | бумага заканчивается | Qog'oz tugayapti | sariq |
| paper_out | нет бумаги | Qog'oz tugagan | qizil |
| cover_open | открыта крышка | Qopqoq ochiq | qizil |
| cutter_error | ошибка ножа | Chek kesgich xatosi | qizil |
| overheat | перегрев, ждём | Printer qizib ketdi, kuting | sariq |
| printer_error | ошибка принтера, перезапустите его | Printer xatosi, o'chirib yoqing | qizil |
| not_ready | не на линии | Printer tayyor emas | qizil |
| offline | нет связи | Printer bilan aloqa yo'q | qizil |
| no_status | нет данных | Printer holatini aytmaydi | kulrang |
| unknown | нет данных | Hali tekshirilmagan | kulrang |
| driver | Драйвер Windows | Windows drayveri orqali | kulrang |

**S1 — Sonnet vazifasi (endi boshlash mumkin)**
- Joy: `frontend/src/pages/admin/RestaurantSettingsTab.jsx` dagi printer sozlamalari bo'limi
  (hozir u yerda `/printers/installed`, `/printers/scan-network`, `/printers/codepage-test` bor).
  Kerak bo'lsa alohida `PrinterStatusPanel.jsx` komponentiga ajrating.
- AliPos «Принтеры» ro'yxati kabi jadval: Nomi (`label`), Manzil (`printer`), «Состояние» (rangli nuqta +
  `state` tarjimasi), model (bo'lsa), oxirgi tekshiruv vaqti (UZ vaqti), har qatorda «Проверить связь»
  (`POST /printers/check`) va «Тестовая печать» (`POST /printers/test-print`) tugmalari.
- Ochilganda `GET /printers/status`; keyin `printer_status` websocket xabari bilan qatorni yangilash;
  websocket uzilgan bo'lsa 15 s da bir `GET /printers/status`.
- `409` javobida tugma yonida «Printer band, birozdan keyin qayta bosing» matni; tugma bosilganda yuklanish
  belgisi; ikki marta bosishga yo'l qo'ymaslik.
- Kassir ekranida (POS) printer `blocking=true` bo'lsa kichik qizil ogohlantirish satri: «Oshxona printeri:
  qog'oz tugagan — cheklar navbatda kutyapti». Ofitsiantga ko'rsatilmaydi (API 403).
- Tarjimalar `interfaceLabels.json` ga (uz/ru/en). Backend'ga tegmang.
- Tekshirish: `node --test tests/*.mjs`, `npm run build`, backend testlari; lokal ko'rish `restaron-local`.

**S1 bajarildi (2026-12-04)**
- `components/PrinterStatusPanel.jsx` — admin «Printer va oshxona» bo'limida: har printer qatori, holat nuqtasi,
  model, tekshirilgan vaqt (UZ), «Aloqani tekshirish» va «Sinov chop etish». Panel 15 s da bir yangilanadi
  (vaqt eskirib qolmasligi uchun websocket ulangan bo'lsa ham).
- `components/PrinterAlertLine.jsx` — admin/kassir buyurtma ekranida `blocking=true` printer uchun qizil satr.
  Aloqasi yo'q (`offline`) printer `blocking` emas, shuning uchun satr chiqmaydi.
- `hooks/usePrinterStatus.js`, `utils/printerStatus.js`, test `frontend/tests/printerStatus.test.mjs`.

- Egasining qarori (2026-12-04): kassa USB, oshxona LAN. Maydonlarda noto'g'ri turdagi manzil yozilsa sariq
  ogohlantirish chiqadi (`components/PrinterConnectionWarning.jsx`, saqlash taqiqlanmaydi); oshxona maydonlaridan
  Windows printer tugmalari olib tashlandi. USB printer holati Windows drayveri xabariga bog'liq.

### O2 — Aloqa holati yadrosi (tayyor)
**Nima qilindi**
- `frontend/src/utils/connectionStatus.js` — aloqa kuzatuvchisi (`connectionMonitor`, bitta nusxa).
  Sababni aniqlaydi, «oxirgi aloqa» vaqtini saqlaydi (localStorage `restaron_last_contact`), aloqa uzilganda
  `/health/live` ni 5 s da (1 daqiqadan keyin 15 s da) so'raydi. RestAron'ning o'z JSON javoblari hech qachon
  «aloqa yo'q» deb hisoblanmaydi.
- `frontend/src/hooks/useConnectionStatus.js` — `useConnectionStatus()` holatni beradi,
  `checkConnectionNow()` hozir tekshiradi.
- `api.js` har javobda kuzatuvchiga xabar beradi; Cloudflare xatolarida aniq matn (`err.reason` bilan).
  Websocket/HTTP-stream har kelgan xabarda «aloqa bor» deydi; kanal 3 s tiklanmasa tekshiruv so'raydi;
  server qaytganini kuzatuvchi ko'rsa kanal backoff kutmasdan darhol qayta ulanadi.
- `frontend/src/components/ConnectionBanner.jsx` — xodimlar ekrani va kirish sahifasi tepasidagi satr
  (`App.jsx`). Ofitsiantdagi eski sariq satr olib tashlandi (shu satr uning o'rnida).
  Tartib: «qayta ulanmoqda» → qizil/sariq satr (1,5 s dan keyin) → «Aloqa tiklandi» (3 s, server va jonli kanal
  ikkalasi tiklangach) → hech narsa. Ofitsiant/oshpaz «Administratorga xabar bering.» ko'radi.
- `frontend/public/sw.js` (service worker) + `frontend/public/offline.html`. Faqat sahifa ochishni (GET navigatsiya)
  ushlaydi: avval tarmoq; Cloudflare xatosi (530/52x/502…) yoki tarmoq xatosida keshdagi `offline.html`
  ko'rsatiladi. API, rasmlar, `/assets` ga tegmaydi. Sahifa o'zi 10 s da tekshiradi va server javob berishi bilan
  dasturni qayta ochadi (2 daqiqada ko'pi bilan 3 marta). Ko'rish: `/offline.html?reason=server_offline&status=530`.
- Backend `main.py`: `/sw.js` va `/offline.html` keshsiz (`no-store`) beriladi; test `tests/test_page_guard_files.py`.
- Service worker faqat production build'da va https/localhost'da ro'yxatdan o'tadi. **O'chirish kaliti:**
  `VITE_SERVICE_WORKER=off` bilan build — o'rnatilganlarni ham olib tashlaydi (faqat `sw.js` ni o'chirish yetmaydi).

**Sabablar** (`state.reason`)
| reason | qachon | rang |
|---|---|---|
| device_offline | telefonda/kompyuterda internet yo'q | sariq |
| server_offline | Cloudflare 530/521/522/523/525/526 (1033: server PC o'chiq yoki internetsiz) | qizil |
| server_app_down | 502/520 yoki JSON bo'lmagan 503 (PC yoniq, RestAron ishlamayapti) | qizil |
| server_slow | 504/524 | qizil |
| lan_unreachable | lokal manzil (192.168.x / localhost) javob bermaydi | qizil |
| server_unreachable | Cloudflare javob beradi, server — yo'q | qizil |

Holat: `{status: 'ok'|'down', reason, since, lastContactAt, checking, restoredAt}`.

**Sinov (2026-12-04, lokal, soxta Cloudflare proksi bilan):** 530 → qizil satr va `offline.html`
(«Server kompyuteri bilan aloqa yo'q», 530); 502 → «RestAron dasturi ishlamayapti»; tarmoq uzilishi (lokal) →
`lan_unreachable`; tiklanganda sahifa o'zi ochildi va «Aloqa tiklandi» chiqdi; ofitsiant rus tilida
«Сообщите администратору.» ko'rdi. Frontend testlari 142/142, backend 706, root 85.

**S2 — Sonnet vazifasi (endi boshlash mumkin)**
- `ConnectionBanner.jsx` va `offline.html` ni AliPos «Нет связи» ko'rinishida qayta bezash. Mantiqqa tegmang:
  `CONNECTION_MESSAGES` kalitlari, `data-testid="connection-banner"`, `data-reason`, ko'rsatish kechikishlari
  va «Qayta urinish» tugmasi qolsin.
- Ofitsiant sarlavhasiga kichik wifi belgisi: `useConnectionStatus()` — `ok` yashil, `down` qizil (bosilsa
  `checkConnectionNow()`).
- Matnlarni o'zgartirsangiz `interfaceLabels.json` dagi qatorlarni ham (uz/ru/en) yangilang;
  `offline.html` ichidagi matnlar jadvali alohida (uz/oz/ru/en) — u ham.
- Tekshirish: `cd frontend && node --test tests/*.test.mjs` (ayniqsa `connectionBanner`, `serviceWorker`),
  `npm run build`, backend testlari.

**S2 bajarildi (2026-12-04)**
- `ConnectionBanner.jsx`: AliPos «Нет связи» ko'rinishi — dumaloq belgi, «Aloqa yo'q» sarlavhasi, oq tugma
  (telefonda faqat belgi). Mantiq, kalitlar va kechikishlar o'zgarmadi.
- `offline.html`: dumaloq belgi va «Aloqa yo'q» yorlig'i (uz/oz/ru/en).
- Yangi `components/ConnectionIndicator.jsx`: ofitsiant va kassa sarlavhasida wifi belgisi (yashil/qizil,
  bosilsa tekshiradi).

**S3 eslatma:** service worker allaqachon bor (`public/sw.js`). S3 faqat `manifest.webmanifest`, belgilar va
`index.html` meta qo'shadi; `sw.js` ga yangi kesh qoidalari QO'SHMANG.

### O3 — Ofitsiant ekranini ajratish, dizayn bayrog'i, «На кухню»dan keyin (tayyor)
**Nima qilindi** (xatti-harakat o'zgarmadi, faqat bitta yangi qoida — pastda)
- `frontend/src/pages/waiter/WaiterDashboard.jsx` endi 20 qator: `useWaiterPos(props)` → dizayn tanlash →
  `ClassicWaiterView` yoki `AliposWaiterView`. Admin kassasi (`POSView`) ham shu komponent — u doim classic.
- Mantiq `pages/waiter/pos/` da:
  - `useWaiterPos.js` — hamma holat va amallar; ekran oladigan `pos` obyektini qaytaradi.
  - `usePosData.js` — stollar, menyu, ochiq buyurtmalar, chaqiruvlar, tayyor taomlar, yangilash.
  - `useKitchenSend.js` — «На кухню», printer navbatini kuzatish, keyin stollarga qaytish.
  - `useTableTransfer.js` — ko'chirish / hisoblarni qo'shish / stollarni almashtirish.
  - `useAccountFee.js` — admin: xizmat foizi va dastavka ustamasi.
- Ko'rinish `pages/waiter/classic/` da (hozirgi dizayn, bir xil ko'rinadi): `ClassicWaiterView`, `WaiterTopBar`,
  `CallsScreen`, `ReadyScreen`, `OrderScreen` (`OrderPanel` + `MenuPanel`), `PosDialogs` (`WeightDialog`, `TransferDialog`).
  Ekranlardagi ichki mantiq `pos` amallariga ko'chirildi: `goToTables`, `retryQueue`, `discardQueue`,
  `reloadActiveOrder`, `changeOrderType`, `openTransfer`, `openWeightEditor`, `setWeightInput`, `editQuantity`,
  `openCheckout`, `selectCategory`, `startCounterOrderDraft`, `pickCounterOrder`, `pickTableFromBrowser`.
- Ishlatilmagan `waiterKpi` va `getTableOccupiedInfo` olib tashlandi.
- **Dizayn bayrog'i** (`pages/waiter/waiterDesign.js`): qurilmada bir marta `?design=alipos` (yoki `?design=classic`)
  bilan ochilsa eslab qoladi (localStorage `restaron_waiter_design`). Standart — `classic`. Faqat ofitsiantga ta'sir qiladi.
  `pages/waiter/alipos/AliposWaiterView.jsx` hozircha classic ekranni `data-waiter-design="alipos"` bilan ko'rsatadi.
- **«На кухню»dan keyin** (`pages/waiter/waiterNavigation.js` → `shouldReturnToTables`): ofitsiant, stol buyurtmasi va
  oshxonaga kamida bitta chek/ekran ketgan bo'lsa — stollar ro'yxatiga qaytadi. Yangi taom yo'q, chek chiqmagan
  saqlash yoki xato bo'lsa — buyurtmada qoladi. Admin kassasi hech qachon sakramaydi.
  Ofitsiantga muvaffaqiyat xabari chiqmaydi (eski qoida: ofitsiantga faqat ogohlantirish/xato/«tayyor»), printer
  muammosi bo'lsa ogohlantirish stol nomi bilan chiqadi.
- Testlar: `frontend/tests/waiterScreens.test.mjs` — qaytish qoidasi, dizayn bayrog'i, va `classic/`, `alipos/`
  fayllari serverga o'zi so'rov yubormasligi (api.js, fetch, navbat taqiqlangan).

**Sinov (2026-12-04, lokal nusxa + printer simulyatori):** ofitsiant: stol ochish, taom qo'shish, yuborish → stollarga
qaytdi, chek simulyatorda; yangi taom yo'q → buyurtmada qoldi (qayta chiqarish savoli o'zgarmagan); baliq oynasi
1,5 kg → 180 000; ko'chirish oynasi; yangi taomni o'chirish; `?design=alipos/classic`. Admin: yuborishdan keyin
buyurtmada qoldi («✅ … qabul qilindi»), «To'lov» oynasi to'g'ri summa bilan ochildi (to'lanmadi), «С собой» →
«Yangi buyurtma» → mijoz oynasi, «Tayyor»/«Chaqiruvlar». Konsolda xato yo'q. Frontend testlari 145/145, build o'tdi.

**S5 — Sonnet vazifasi (S4 maketi tasdiqlangandan keyin)**
- Yangi ekranlar faqat `frontend/src/pages/waiter/alipos/` ichida. `AliposWaiterView({ pos })` dan boshlang;
  hamma ma'lumot va amal `pos` dan (`pos/useWaiterPos.js` oxiridagi `return` ro'yxati). `classic/` ga tegmang —
  admin kassasi va hali o'tmagan ofitsiantlar undan foydalanadi.
- Serverga so'rov, `api.js`, navbat, oshxona/to'lov endpointlari — taqiqlangan (test tekshiradi). Yangi amal kerak
  bo'lsa — Opus'dan so'rang (yangi amal `useWaiterPos` ga qo'shiladi).
- Ekranlar: stollar (Мои/Все/Свободные, zona), menyu (kategoriya plitkalari, qidiruv, «Готово» satri), taom oynasi,
  buyurtma (yangi/yuborilgan qatorlar, «На кухню (n)», «+ Меню»), «⋯» oynasi, «Рассчитать» (faqat ko'rish va
  пречек; «Закрыть заказ» yo'q), «Смена». Mehmonlar, «С собой», пречек bloki, bir nechta buyurtma — O4–O8 dan keyin (S7).
- «На кухню» uchun `pos.handleSendToKitchen(false)` ni chaqiring; qaytish qoidasi hook ichida, ekranda takrorlamang.
- Buyurtmadan yuborilmagan taom bilan chiqishda «qolish / yubormasdan chiqish / yuborish» savoli — ekran ishi:
  `pos.freshCount > 0` bo'lsa so'rang; «yuborish» → `handleSendToKitchen(false)`, «chiqish» → `setBrowsingTables(true)`.
- Sinash: telefonda `?design=alipos`, qaytarish `?design=classic`. `node --test tests/*.test.mjs`, `npm run build`.

### O4 — Bekor qilish sabablari (tayyor)
**Qoida:** oshxonaga yuborilgan taomni kamaytirish/o'chirish va buyurtmani bekor qilish — faqat ro'yxatdagi sabab bilan.
Kim qila oladi — o'zgarmadi (yuborilgan taom: ofitsiant, admin, dasturchi; yuborilgan taomli buyurtmani bekor qilish: admin).
Yuborilmagan taomga sabab so'ralmaydi.
- Model `CancelReason` (`backend/app/models/cancel_reason.py`, jadval `cancel_reasons`, `create_all` yaratadi):
  nom, `write_off` (taom tayyor bo'lgan — hisobdan chiqarish), `comment_required`, `is_active`, `sort_order`.
  O'chirilmaydi, faqat o'chiriladi (`is_active=false`) — eski bekor qilishlar sababini yo'qotmaydi.
- Standart 6 ta sabab restoran ro'yxati birinchi marta o'qilganda qo'shiladi (`app/core/cancel_reasons.py`):
  Mehmon fikrini o'zgartirdi · Ofitsiant xatosi · Taom tugagan (stop-list) · Uzoq tayyorlandi (hisobdan chiqarish) ·
  Taom sifatsiz yoki buzilgan (hisobdan chiqarish) · Boshqa (izoh majburiy, kamida 3 belgi).
- API `/api/v1/cancel-reasons/`: `GET` — ofitsiant, kassir, admin, dasturchi (faol sabablar; admin `?include_inactive=true`);
  `POST`, `PATCH /{id}`, `DELETE /{id}` — admin/dasturchi; bir xil nom — 409; har o'zgarish audit `cancel_reason_changed`.
- Tekshiruv (`resolve_cancel_reason`) o'zgarishdan OLDIN: sabab yo'q, o'chirilgan yoki boshqa restoranniki — 422, hech narsa
  o'zgarmaydi. Qabul qiladi: `PATCH …/delta` va `…/quantity` tanasida `reason_id`, `reason_comment`;
  `DELETE …/items/{id}?reason_id=…&reason_comment=…`; `PATCH /orders/{id}/status` `{status:'cancelled', reason_id, note}`.
- Audit yozuviga qo'shiladi: `reason_id`, `reason`, `write_off`, `comment`, `amount` (bekor qilingan qism summasi).
  `order_cancelled` — yana `items` (taom, miqdor, yuborilgan miqdor, summa) va stol. «Bekor qilishlar» hisobotida
  «Sabab», «Hisobdan chiqarish», «Izoh», «Summa» ustunlari (ekran va Excel).
- Hozirgi (classic) ofitsiant ekrani: `classic/CancelReasonDialog.jsx` — «−», 🗑 va «Miqdor» oynasi yuborilgan miqdordan
  kamaytirsa avval sabab oynasi chiqadi; tanlanmaguncha hisob o'zgarmaydi; «Boshqa» tanlansa izoh maydoni ochilib fokus oladi.
  Hook: `pos.cancelReasons`, `pos.cancelRequest` (`item`, `cutQuantity`, `amount`), `pos.confirmCancelReason({reason_id,
  reason_comment})`, `pos.closeCancelReason()`, `pos.loadCancelReasons()`. Navbat sababli kamaytirishni boshqasi bilan
  birlashtirmaydi (`utils/posMutationQueue.js`).
- Testlar: `backend/tests/test_cancel_reasons_o4.py` (14 ta). Eski testlar uchun `env` yordamchisi yuborilgan taom
  kamaytirilganda sinov sababini o'zi qo'shadi (`reason=None` — yubormaydi). Frontend: navbat testi.
- **Qolgan bo'shliq:** admin «Hisob» oynasidagi «hisobdan olib tashlash» (`POST /tables/{id}/remove-items`,
  `remove_kitchen_bill_item`) hali sabab so'ramaydi — alohida qism sifatida qilinadi.

**Sinov (2026-12-04, lokal nusxa + printer simulyatori):** ofitsiant, stolda 3 Non + 1 Choy yuborilgan: «−» → oyna,
«Uzoq tayyorlandi» → 2 ta, 5 000 hisobdan chiqarildi; 🗑 Choy → «Orqaga» (o'zgarmadi) → «Boshqa» + izoh → o'chdi;
«Miqdor» 0,5 → oyna «× 1.5 · 7 500» → «Ofitsiant xatosi» → 0,5. Audit va «Bekor qilishlar» hisobotida sabab, izoh,
summa to'g'ri. Konsolda xato yo'q. Backend 720/720, frontend 146/146, build o'tdi.

**S7 — Sonnet vazifasi (sabablar qismi)**
- AliPos ekranida sabab oynasi: `pos.cancelRequest` bo'lsa ko'rsating, ro'yxat `pos.cancelReasons`,
  tasdiq `pos.confirmCancelReason({ reason_id, reason_comment })`, yopish `pos.closeCancelReason()`. Serverga o'zi so'rov yubormasin.
- «⋯» → «Отменить заказ» (faqat admin): Opus'dan `useWaiterPos` ga amal so'rang
  (`PATCH /orders/{id}/status` `{status:'cancelled', reason_id, note}`).
- Admin sozlamalarida «Причины отмены» ekrani: ro'yxat, qo'shish, nomini/«hisobdan chiqarish»/«izoh majburiy»ni
  o'zgartirish, o'chirish (`/cancel-reasons/` API).

### O5 — Taom bo'yicha «С собой» (tayyor)
**Qoida:** bitta taomni «С собой» (olib ketish) deb belgilash mumkin. Narx o'zgarmaydi; xizmat haqi — pastdagi sozlama bo'yicha.
Belgi oshxonaga yuborilguncha o'zgaradi; yuborilgandan keyin — yo'q (409: yangi taom qo'shib, eskisini sabab bilan bekor qiling).
- Ustun `order_items.is_takeaway` (model `OrderItem`); eski bazaga server ishga tushganda qo'shiladi
  (`app/core/database.py` ustunlar ro'yxati). Lokal nusxada tekshirildi.
- API: `OrderItemCreate.is_takeaway` (`waiter-create`, `add-items`, mijoz buyurtmasi); javobda `is_takeaway`;
  `PATCH /orders/{id}/items/{item}/takeaway` `{is_takeaway}` — ofitsiant, kassir, admin, dasturchi; buyurtma versiyasi oshadi.
- Bir xil taom «С собой» va stolda — har doim alohida qator (server, ekran navbati, «Hisob» oynasi, cheklarda birlashmaydi).
- Oshxona cheki: taom ostida alohida qator `>> С СОБОЙ <<` (oddiy va chiroyli chek). Mijoz cheki: nom yonida «(с собой)».
  Cheklar arxivida (`items_json`) `takeaway` saqlanadi — qayta chiqarishda ham ko'rinadi.
- Ekranlar (hozirgi classic): menyu tepasida «Olib ketish» tugmasi (yoqilganda qo'shilgan taomlar «С собой»; boshqa
  buyurtmaga o'tilganda o'chadi), buyurtma qatorida «Olib ketish» belgisi (yuborilmagan bo'lsa bosib o'zgartiriladi).
  Oshpaz ekrani va admin «Hisob» oynasida ham belgi. Hook: `pos.takeawayMode`, `pos.setTakeawayMode`,
  `pos.toggleItemTakeaway(item)`; `pos.handleAddItem(menu, qty, takeaway?)`.
- Testlar: `backend/tests/test_takeaway_o5.py` (6 ta), frontend navbat testi.
- **Egasining qarori (2026-12-04):** «С собой» taomga xizmat haqi standart bo'yicha OLINMAYDI; admin sozlamada yoqishi mumkin.
  - Sozlama `restaurant_settings.service_fee_takeaway_items` (Boshqaruv → Restoran sozlamalari → «Xizmat va kassa» →
    ««С собой» taomlarga ham xizmat haqi»). Buyurtma ochilganda `orders.service_fee_takeaway_items` ga yoziladi —
    foiz kabi, ochiq hisoblar sozlama o'zgarganda qayta hisoblanmaydi.
  - Hisob: `app/core/order_fees.py` `order_fee_amount` — foiz «С собой» qatorlarsiz summadan olinadi; qo'lda yozilgan
    qat'iy summa va dastavka o'zgarmaydi. Qatorlar yuklanmagan bo'lsa xato beradi (jim ortiqcha olmaydi).
    Ekrandagi oldindan hisob `utils/posTotals.js` ham shunday. Qator belgisi o'zgarsa summa qayta hisoblanadi.
  - Chekda «Обслуживание 10 %» yonidagi summa foizdan kam ko'rinishi mumkin (chunki «С собой» kirmagan).
  - Testlar: `test_takeaway_o5.py` (+3: standart, sozlama faqat yangi buyurtmaga, to'lov hisobdagidek), `posTotals.test.mjs`.
  - Sinov: AudZal 1 — taomlar 20 000 (5 000 «С собой»), xizmat 1 500, jami 21 500; admin sozlamasi saqlandi.
    Backend 729/729, frontend 148/148.

**Sinov (2026-12-04, lokal nusxa + printer simulyatori):** ofitsiant AudZal 1: 2 Non (stol) + «Olib ketish» yoqib 1 Non →
ikki qator; qator belgisini yoqib-o'chirish ishladi; yuborildi → oshxona chekida 1 ta Non ostida «>> С СОБОЙ <<».
Eski bazaga ustun ishga tushganda qo'shildi. Oshpaz ekrani brauzerda ochib ko'rilmadi (faqat kod). Backend 726/726,
frontend 147/147, build o'tdi.

**S7 — Sonnet vazifasi («С собой» qismi)**
- Menyuda yuqori o'ng «С собой» tugmasi: `pos.takeawayMode` / `pos.setTakeawayMode`.
- Taom oynasida «С собой» tugmasi: shu taom uchun `pos.handleAddItem(menu, qty, true)`.
- Buyurtmada «С собой» yorlig'i (tab): `activeOrder.items.filter(i => i.is_takeaway)`; qatorda belgi,
  yuborilmagan qatorda `pos.toggleItemTakeaway(item)`.

### O6 — «Пречек» bloki (tayyor)

- **Egasining qarori (2026-12-04):** пречекни faqat **admin va kassir** bekor qiladi (dasturchi roli ham); har bekor
  qilish audit jurnaliga `precheck_cancelled` bo'lib yoziladi (buyurtma, stol, summa, пречек vaqti). Ofitsiant — 403.
- Holat: `orders.precheck_at` (birinchi chop etilgan vaqt, qayta chop etilsa o'zgarmaydi) va `orders.precheck_locked`.
  Sozlama `restaurant_settings.lock_after_precheck` (standart yoqilgan; «Xizmat va kassa» → «Пречекдан keyin hisobni
  qulflash»). O'chiq bo'lsa пречек vaqti belgilanadi (stol to'q sariq), lekin hisob qulflanmaydi.
- Qulflash: `POST /orders/{id}/print-bill` va `POST /tables/{id}/print-bill` (stoldagi hamma ochiq buyurtma).
  Yadro: `app/core/precheck.py` (`ensure_not_prechecked`, `mark_prechecked`, `clear_precheck`).
- Qulflangan hisobda 409 («Пречек chiqarilgan…»): taom qo'shish, soni/«−»/«+», o'chirish, porsiya, og'irlik/narx,
  «С собой» belgisi, xizmat haqi (buyurtma va stol), stoldan taom olib tashlash, hisoblarni birlashtirish (ikki tomon),
  mijoz QR orqali qo'shimcha buyurtma. Ruxsat: izoh, qayta chop etish, oshxonaga yuborish, to'lov.
- Bekor qilish: `POST /orders/{id}/precheck/cancel`, `POST /tables/{id}/precheck/cancel` (`app/services/precheck_service.py`).
  To'langan/yopilgan buyurtmada 409.
- API: `OrderResponse` va `TableResponse` da `precheck_at`, `precheck_locked`; WebSocket `precheck_changed`
  (`order_id`, `table_id`, `precheck_locked`, `precheck_at`) va `order_updated`.
- Ekran (vaqtincha, klassik): stol kartasi to'q sariq + «Пречек 🔒» belgisi; buyurtma ustida banner, admin/kassirda
  «Пречекни bekor qilish» tugmasi; qulflangan hisobni o'zgartirishga urinilsa ogohlantirish. Hook: `pos.cancelPrecheck`,
  `pos.cancellingPrecheck`; `activeOrder.precheck_locked` / `precheck_at`.
- Testlar: `backend/tests/test_precheck_o6.py` (5 ta).

**Sinov (2026-12-04, lokal nusxa + printer simulyatori):** admin AudZal 1 kartasidan chek chiqardi → karta to'q sariq,
«Пречек 🔒»; stol ochilganda banner; taom qo'shish rad etildi (ogohlantirish); «Пречекни bekor qilish» → banner yo'qoldi,
«+» ishladi (jami 27 000); auditda `precheck_cancelled` (summa 21 500); chek simulyatorga yetdi; sozlama ko'rinadi.
Ofitsiant ekrani brauzerda alohida ochib ko'rilmadi (ruxsatlar backend testlarida). Backend 734/734, frontend 148/148, build o'tdi.

**S7 — Sonnet vazifasi («Пречек» qismi)**
- Stol kartasi: `table.precheck_at` bo'lsa AliPos kabi to'q sariq; `table.precheck_locked` — qulf belgisi.
- Buyurtma ekrani: `activeOrder.precheck_locked` bo'lsa menyu va qator tugmalari o'chirilgan ko'rinishda; admin/kassirda
  (`pos.isPrivileged`) «Отменить пречек» → `pos.cancelPrecheck()`; tugma `pos.cancellingPrecheck` paytida o'chiq.
- `precheck_changed` hodisasi hook ichida ishlanadi — ekran faqat maydonlarni o'qiydi.

### O7 — Mehmonlar «Гость N» (tayyor)

- **Egasining qarori (2026-12-04):** «AliPos'da qanday bo'lsa shunday», oshxona chekidagi mehmon sozlamada o'zgaradi.
  AliPos wiki bo'yicha: mehmon — bitta buyurtma ichidagi guruh; «+» mehmon qo'shadi, yangi taom tanlangan mehmonga
  tushadi; kassir taomni boshqa mehmonga o'tkazadi («Разделение блюд»). Pul bo'linmaydi — bitta hisob, bitta to'lov.
- **O8 ga qoldi:** «Разделить заказ по гостям» (har mehmon alohida hisob/to'lov) va «Перенести гостя на другой стол» —
  ikkalasi alohida buyurtma yaratadi, ya'ni stolda bir nechta buyurtma kerak. Qatorni qisman bo'lish («=» teng bo'lish)
  ham yo'q — butun qator o'tadi (oshxona tarixi buzilmasligi uchun).
- Maydonlar: `orders.guest_count` (1 dan), `order_items.guest_number` (1 dan), sozlama
  `restaurant_settings.kitchen_ticket_show_guests` (standart yoqilgan; «Xizmat va kassa» → «Oshxona chekida mehmonlar»).
  Eski bazaga ustunlar ishga tushganda qo'shiladi. Yadro: `app/core/guests.py`.
- API:
  - `waiter-create` / `add-items` qatorida `guest_number` (1–50); kerak bo'lsa `guest_count` o'zi oshadi.
    Bir xil taom turli mehmonlarda alohida qator.
  - `PATCH /orders/{id}/guests` `{guest_count}` — hamma xodim; taomi bor mehmonni olib tashlab bo'lmaydi (409).
  - `PATCH /orders/{id}/items/{item}/guest` `{guest_number}` — admin/kassir; yuborilgan taom ham o'tadi.
  - Ikkalasi пречек qulfida 409, versiyani oshiradi, `order_updated` yuboradi.
  - `OrderResponse.guest_count`, `OrderItemResponse.guest_number`, `BillItemSummary.guest_number` (hisobda qatorlar
    mehmon bo'yicha alohida).
  - Stollarni birlashtirish: qo'shilgan stol taomlari keyingi mehmonlar bo'ladi (AliPos «Гость 2 #6 / Stol #2» kabi).
- Oshxona cheki: buyurtmada 2+ mehmon va sozlama yoqiq bo'lsa taomlar «--- ГОСТЬ N ---» ostida guruhlanadi
  (oddiy va dizaynli chek). Mijoz пречеки o'zgarmadi (AliPos'da mehmon bo'yicha пречек yozilmagan).
- Ekran (vaqtincha, klassik): buyurtma ustida «Hammasi / Mehmon N · summa / Olib ketish / +» tablar; qatorda mehmon
  belgisi, admin/kassirda tanlov (o'tkazish); menyuda «Yangi taomlar: Mehmon N»; kassa «Hisob» oynasida mehmon summalari.
  Hook: `pos.guestCount`, `pos.activeGuest`, `pos.guestTab`, `pos.pickGuest(tab)`, `pos.addGuest()`,
  `pos.moveItemGuest(item, n)`; `pos.handleAddItem(menu, qty, takeaway?, guest?)`. Navbat (`posMutationQueue.js`)
  qatorni taom + «С собой» + mehmon bo'yicha ajratadi (`sameLineKind`).
- Testlar: `backend/tests/test_guests_o7.py` (10 ta).

**Sinov (2026-12-04, lokal nusxa + printer simulyatori):** admin AudZal 1: «+» → «Mehmon 2», menyuda «Yangi taomlar:
Mehmon 2»; Non qo'shildi → «Mehmon 2 · 5 000»; yuborilgan qator tanlov orqali Mehmon 2 ga o'tdi (10 000 / 20 000);
«Buyurtmani tasdiqlash» → oshxona chekida «--- ГОСТЬ 1 ---» 1 та, «--- ГОСТЬ 2 ---» 2 та. Ofitsiant ekrani alohida
ochilmadi (ruxsatlar backend testlarida). Backend 744/744, frontend 148/148, build o'tdi.

**S7 — Sonnet vazifasi («Гость» qismi)**
- AliPos kabi tablar «Все sum / Гость N / С собой / +»: `pos.guestTab`, `pos.pickGuest`, `pos.addGuest`, `pos.guestCount`;
  summalar `activeOrder.items` dan (`guest_number`, `is_takeaway`).
- «Все» ko'rinishida guruh sarlavhasi «ГОСТЬ N  sum»; menyu sarlavhasida «ГОСТЬ N» (`pos.activeGuest`).
- Kassir uchun «Разделение блюд» oynasi: qatorni tanlab mehmonga o'tkazish → `pos.moveItemGuest(item, n)`.

### O8 — Stolda bir nechta buyurtma (tayyor)

- **Egasining qarorlari (2026-12-04):** hammasi birdan; «Новый заказ на стол» — hamma xodim; stolda bir nechta buyurtma
  bo'lsa mijoz QR taomi birinchi (asosiy) buyurtmaga tushadi; huquqlar AliPos standarti — «Разделить заказ по гостям»
  admin va kassir, «Перенести гостя на другой стол» admin, kassir va ofitsiant.
- Qoida o'zgardi: eski bazadagi `ux_orders_one_open_per_table` unikal indeksi ishga tushganda o'chiriladi;
  stolga kirishda va buyurtma ochishda «bir nechta hisob» 409 xatosi olib tashlandi.
- API:
  - `POST /orders/waiter-create` `new_order: true` — band stolda alohida yangi buyurtma. `new_order` siz taom
    birinchi (asosiy, eng kichik id) buyurtmaga qo'shiladi (avvalgidek).
  - `GET /orders/table/{id}/active` — stoldagi hamma ochiq buyurtma; `POST /tables/{id}/open` ham `orders` ro'yxatini beradi.
  - `POST /orders/{id}/split-guests` `{guest_numbers}` — admin/kassir; tanlangan mehmonlar shu stolda yangi buyurtma
    bo'ladi (mehmonlar 1 dan qayta raqamlanadi). Kamida bitta mehmon qolishi shart.
  - `POST /orders/{id}/move-table` `{table_id, guest_numbers?}` — admin/kassir/ofitsiant (boshqa ofitsiantning hisobida
    faqat egasi yoki admin/kassir). `guest_numbers` bo'lsa — mehmon boshqa stolga alohida buyurtma bo'lib o'tadi;
    bo'lmasa — butun buyurtma ko'chadi. Maqsad stol bo'sh yoki band bo'lishi mumkin (band bo'lsa yana bitta buyurtma);
    bron va ta'mirdagi stol yo'q. Eski stolda buyurtma qolmasa u bo'shaydi.
  - Bo'lish va ko'chirish: пречек qulfida, chegirma yoki avans bo'lsa 409. Taomlar oshxona tarixi bilan ko'chadi;
    ikkala buyurtma qayta hisoblanadi (xizmat haqi foizi, «С собой» qoidasi va ofitsiant ulushi nusxalanadi).
    Audit: `order_split_guests`, `order_guest_moved`, `order_moved_table` (summa bilan).
- To'lov va пречек: har buyurtma alohida (`/orders/{id}/print-bill`, `/orders/{id}/checkout`). Пречек faqat o'z buyurtmasini
  qulflaydi. Stol oxirgi buyurtma yopilganda bo'shaydi. `POST /tables/{id}/checkout` bir nechta buyurtmada 409
  («har birini alohida yoping»). Stol zakalati (deposit) birinchi yopilgan buyurtmaga avans bo'lib tushadi.
- O'zgarmadi: stollarni birlashtirish (merge) va almashtirish (swap) — har stolda bitta buyurtma bo'lsa ishlaydi;
  stol bo'yicha «Ko'chirish» (transfer) ham bitta buyurtmada. Bir nechta bo'lsa har buyurtma «Boshqa stolga» bilan
  ko'chiriladi. Hisobotlar buyurtma bo'yicha bo'lgani uchun o'zgartirish talab qilmadi («По столам» stol bo'yicha yig'adi).
- Ekran (vaqtincha, klassik): stol kartasida «N ta buyurtma»; buyurtma ustida «#R1-0004 · summa ▾» tanlov va
  «+ Yangi buyurtma»; mehmon tabida «Mehmon N — alohida hisob» (admin/kassir) va «Mehmon N → boshqa stol»;
  «Hammasi» tabida «Buyurtmani boshqa stolga». Hook: `pos.tableOrders`, `pos.selectTableOrder(id)`,
  `pos.startNewTableOrder()`, `pos.newOrderMode`, `pos.splitGuestToNewOrder(n)`, `pos.moveOrderToTable(tableId, guest?)`.
- Testlar: `backend/tests/test_table_orders_o8.py` (7 ta); `test_pos_table_swap.py` eski indeksni sinovdan keyin o'chiradi.

**Sinov (2026-12-04, lokal nusxa):** admin AudZal 1 (#R1-0003, 32 500): «+ Yangi buyurtma» → Non → #R1-0004 (5 500),
tanlov paydo bo'ldi; #R1-0003 ga qaytib «Mehmon 2 — alohida hisob» → #R1-0005 (22 000, mehmon 1 bo'ldi);
uni «Buyurtmani boshqa stolga» → AudZal 2. Bazada 10 500 + 22 000 = 32 500 (summa yo'qolmadi), audit yozuvlari bor,
eski indeks yo'q; kartada «2 ta buyurtma · 16 000», AudZal 2 — 22 000. Ofitsiant ekrani alohida ochilmadi.
Backend 751/751, frontend 148/148, build o'tdi.

**S7 — Sonnet vazifasi («1 заказ ▾» qismi)**
- Buyurtma sarlavhasida AliPos kabi «N заказ ▾» ro'yxati (`pos.tableOrders`, `pos.selectTableOrder`), «⋯» menyusida
  «Новый заказ на стол» (`pos.startNewTableOrder`), «Перенести на другой стол» (`pos.moveOrderToTable(tableId)`).
- Kassir «Разделить заказ по гостям» oynasi: mehmonlarni tanlash → `pos.splitGuestToNewOrder(n)`; «Перенести гостя» →
  bo'sh stollar to'ri, `pos.moveOrderToTable(tableId, n)`.
- Stol kartasi: `table.open_orders_count > 1` belgisi.

### O9 — Hisobotlar backend (tayyor)

- **Egasining qarorlari:** hisobotlar AliPos ro'yxati, ustunlari va ko'rinishida; «Печатать» chek printeriga; nomlar
  interfeys tilida, AliPos atamalari bilan; naqd operatsiyalar yo'q — «Финансы»da faqat «Кассовые смены»;
  «Внесение/Расходы» — smena yopilganda kiritilgan `other_cash_in` / `other_cash_out`.
- Yangi fayl: `backend/app/services/report_final.py`.
- API (hammasi admin/kassir/developer):
  - `GET /stats/report-catalog` — har hisobotda `titles: {uz, ru, en}` (AliPos nomlari: «Итоговый», «Заказы», «Оплаты»,
    «По дням», «По дням недели», «Блюда», «ABC/XYZ анализ», «Кассовые смены» ...). `shifts` o'zbekcha nomi
    «Kassa smenalari» bo'ldi.
  - `GET /stats/report-final?restaurant_id&mode=shift|filter&from_at&to_at&order_type=all|table|takeaway|delivery` —
    «Итоговый». `mode=shift` («По последней смене») — oxirgi yopilgan Z-hisobotdan hozirgacha (ochiq smena);
    `mode=filter` («По фильтру») — davr kerak. Javob: `tiles` (open_orders_count/amount, cash/card/click/debt_amount,
    orders_count, sales_amount, average_check, cash_in_amount «Внесение», cash_out_amount «Расходы», service_amount,
    delivery_amount, discount_amount, cancelled_count/amount), `payments` (buyurtma, vaqt, tur, usul, summa),
    `top_dishes` (5 ta, summa bo'yicha), `order_types`, `warnings` (ma'lumot yetishmasa), `notes` (izoh).
    «Внесение/Расходы» smena yopilganda kiritiladi, shuning uchun ochiq smenada 0; buyurtma turiga ajratilmaydi.
    «Отмены» summasi — O4 audit yozuvlaridagi `amount`.
  - `GET /stats/reports/abc-xyz` — taomlar: `sales_share`, `cumulative_share`, `abc` (jamlangan ulush 80% gacha A,
    95% gacha B, qolgani C), `variation` va `xyz` (kunlik miqdor o'zgaruvchanligi 10% gacha X, 25% gacha Y, ko'pi Z),
    `group` (masalan «AX»). 7 kundan qisqa davrda ogohlantirish.
  - `GET /stats/reports/weekdays` — doim Dushanba..Yakshanba (saralanmaydi): `weekday` (1–7), `orders_count`,
    `sales_amount`, `average_check`, `days_count` (davrdagi shunday kunlar soni), `average_per_day`.
  - «Печатать»: `POST /stats/reports/{type}/print` (har katalog hisoboti, o'sha so'rov parametrlari) va
    `POST /stats/report-final/print` (o'sha parametrlar). Matn ruscha AliPos atamalari bilan, qog'oz kengligiga
    sig'adi; navbatga `ticket_type="kassa"`, mijoz cheki printeriga (`printer_customer_name`). Javob `{job_id, printer}`.
  - Eksport (`/export`) yangi ustunlarni ham beradi.
- Testlar: `backend/tests/test_reports_o9.py` (7 ta); `test_report_catalog.py` da hisobotlar soni 24.

**Sinov (2026-12-04, lokal nusxa, printer simulyatori):** katalogda ruscha nomlar; ochiq smenada 4 ta ochiq buyurtma
57 250, bittasi (22 000) naqd yopilgach — tushum 22 000, ochiqlar 35 250, «Отмены» 18 500; ABC/XYZ «AudNon» AZ;
«Итоговый» va ABC/XYZ chop etildi, ikkala ish «done», simulyator qabul qildi, matn 22 belgilik qog'ozga sig'di.
Backend 758/758, frontend 148/148.

**S8 — Sonnet vazifasi (hisobotlar ekranlari)**
- Hisobotlar ro'yxati AliPos'dagidek guruhlar bilan; nom `titles[til]` dan (`ru` — AliPos atamasi).
- «Итоговый» sahifasi: «По последней смене | По фильтру» almashtirgich, buyurtma turi filtri, `tiles` plitkalari,
  «Оплаты заказов», «Топ 5 блюд», «Типы заказов» jadvallari; `warnings` sariq, `notes` kulrang.
- Har hisobotda «Печатать» tugmasi → tegishli `.../print` so'rovi, javobdagi printer nomini ko'rsatish.
- «ABC/XYZ анализ»: guruh belgisi (AX ... CZ) rangli; «По дням недели»: 7 qator, tartib o'zgarmaydi.
- «Финансы» bo'limida faqat «Кассовые смены».
