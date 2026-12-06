# RestAron → AliPos uslubi: ish rejasi va bo'linishi

Sana: 2026-12-04. Ma'lumotnoma: `docs/ALIPOS_DIZAYN_MALUMOTNOMA.md` (AliPos wiki'dan yig'ilgan
ekranlar, tugmalar va hisobotlar). Manba: https://wiki.alipos.uz/uz/

## Maqsad
Choyxona xodimlari AliPos'ga o'rgangan. Ofitsiant ilovasi AliPos Waiter bilan **hamma joyda bir xil**
bo'ladi (nomi va logotipidan tashqari), hisobotlar bo'limi AliPos «Отчет» bilan bir xil bo'ladi.

## Egasining qarorlari (o'zgartirmang)
- PIN yo'q: kirish login + parol, lekin AliPos ko'rinishida.
- To'lov ekrani o'zgarmaydi (kassaning buyurtma olish qismi o'zgaradi — pastda). Hisobni faqat admin va kassir yopadi; ofitsiantda «Закрыть заказ» yo'q.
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
- Dastur nomi **JavaPos** (egasining logotipi: `docs/brand/javapos-logo.webp`, belgi `javapos-mark.png`). U xodimlar
  tomonida (admin, kassa, ofitsiant, kirish oynasi, telefon ilovasi belgisi) AliPoster logotipi turadigan joylarda.
  Mijoz ko'radigan qismda (QR menyu, mijoz sahifasi, mijoz cheki) — Dunyo Choyxonasi logotipi va nomi.
- 3 ta rang, foydalanuvchi tanlaydi (maketda: binafsha — standart, yashil, ko'k).
- Adminning buyurtma olish qismi AliPoster kassasidagidek (stollar va buyurtma ekrani); hisobotlar AliPoster bilan
  bir xil. To'lov oynasi o'zgarmaydi.
- AliPos logotipi, nomi va fayllari (belgi, rasm, shrift) ko'chirilmaydi — o'xshash ochiq belgilar (lucide) ishlatiladi.

## Bo'linish
- **Opus (qiyin, arxitektura)** — O-qismlar. Har birini boshlashdan oldin egasidan ruxsat so'raladi.
- **Sonnet 5.5 (oson)** — S-qismlar. Har bir S-qism qaysi O-qismdan keyin boshlanishi yozilgan.

| # | Kim | Qism | Holat |
|---|---|---|---|
| O1 | Opus | Printer holati yadrosi: ESC/POS holat protokoli, 15 s so'rov, API, chek yuborishga ulash, simulyator, testlar | tayyor (2026-12-04) |
| O2 | Opus | Aloqa holati yadrosi: xato turlarini aniqlash (502/530/oflayn), oxirgi aloqa vaqti, service worker xato sahifasi | tayyor (2026-12-04) |
| O3 | Opus | `WaiterDashboard.jsx` ni hook/komponentlarga ajratish, yangi dizayn bayrog'i, «На кухню»dan keyin navigatsiya | tayyor (2026-12-04) |
| O4 | Opus | Bekor qilish sabablari: model, admin API, yuborilgan taomni kamaytirish/o'chirish va buyurtmani bekor qilishda tekshiruv | tayyor (2026-12-04) |
| O5 | Opus | Taom bo'yicha «С собой»: maydon, API, oshxona va mijoz chekida | tayyor (2026-12-04) |
| O6 | Opus | «Пречек» bloki: holat, tahrirlashni taqiqlash, bekor qilish huquqi, stol holati API'da | tayyor |
| O7 | Opus | Mehmonlar: model, taomni mehmonga bog'lash, mehmonlar bo'yicha hisob (kassada) | tayyor |
| O8 | Opus | Stolda bir nechta buyurtma: «bitta stol — bitta hisob» qoidasini o'zgartirish, ko'chirish/birlashtirish/to'lov/hisobotlar | tayyor |
| O9 | Opus | Hisobotlar backend: «Итоговый» ma'lumotlari, ABC/XYZ, hafta kunlari, chek printeriga chop etish | tayyor |
| S1 | Sonnet | Admin: printerlar ro'yxatida «Состояние» ustuni, «Проверить связь», «Тестовая печать» (O1 dan keyin) | tayyor (2026-12-04) |
| S2 | Sonnet | Aloqa xabari satri dizayni va matnlari (uz/ru), xato sahifasi dizayni (O2 dan keyin) | tayyor (2026-12-04) |
| S3 | Sonnet | Telefon ilovasi: `manifest.webmanifest`, belgilar (192/512/180 PNG), `index.html` meta; service worker QO'SHMANG | tayyor (2026-12-04) |
| S4 | Sonnet | Maket: AliPos Waiter ekranlari, admin kassasi va hisobotlar (HTML) | tayyor, egasi tasdiqladi (2026-12-04) |

## Tasdiqlangan reja (2026-12-04): qolgan 16 qism
Egasi maketni (`docs/maket/alipos_maket.html`) ko'rib tasdiqladi: **qiyin ishlar — Opus, oson ishlar — Sonnet.**
Maketda ko'rsatilganidek: AliPoster'ning yangi (oq-binafsha) ko'rinishi; ofitsiant пречек chiqara oladi; ofitsiantda
butun buyurtmani bekor qilish yo'q; taom bosilganda avval oyna ochiladi.

Qismlar shu tartibda bajariladi. Model almashganda egasiga aytiladi (ilovada model tanlanadi).

| Tartib | Qism | Kim | Nima qilinadi | Nimadan keyin | Holat |
|---|---|---|---|---|---|
| **1-bosqich: JavaPos** |||||||
| 1 | B1 | Sonnet | Xodimlar tomonida JavaPos nomi va logotipi: yuqori panel, kirish oynasi, sahifa sarlavhasi, telefon ilovasi belgisi va nomi. Mijoz sahifalari va cheklar — Dunyo Choyxonasi | — | tayyor (2026-12-04) |
| 2 | B2 | Sonnet | 3 rang (binafsha — standart, yashil, ko'k): xodimlar uchun rang o'zgaruvchilari va tanlash oynasi. Mijoz ko'rinishi va to'lov oynasi o'zgarmaydi. Yorug'/tungi almashtirgich yangi ekranlar bilan (S5a, S10, S8) | B1 | tayyor (2026-12-04) |
| **2-bosqich: Ofitsiant (telefon)** |||||||
| 3 | O10 | Opus | Ofitsiant uchun yetishmaydigan mantiq: taomga izoh (`special_note` hook va navbatdan o'tadi, qatorlar izoh bo'yicha ajraladi), tayyor izohlarni saqlash va API, ofitsiant пречек amali | — | tayyor (2026-12-04) |
| 4 | S5a | Sonnet | Kirish oynasi, stollar (Мои/Все/Свободные, zonalar), «Смена», chaqiruv va tayyor taomlar; yorug'/tungi almashtirgich | B2 | tayyor (2026-12-04) |
| 5 | S5b | Sonnet | Menyu, taom oynasi (soni/summa/og'irlik), buyurtma, «⋯», «Рассчитать», stol ko'chirish, chiqishdagi savol | S5a, O10 | tayyor (2026-12-05) |
| 6 | S7 | Sonnet | Sabab tanlash, «С собой», пречек qulfi, mehmonlar, stolda bir nechta buyurtma (O4–O8 eslatmalari) | S5b | tayyor (2026-12-05) |
| 7 | S6 | Sonnet | Tayyor izohlar: admin sozlamasi va taom oynasidagi tanlov | O10, S5b | tayyor (2026-12-05) |
| **3-bosqich: Admin kassasi** |||||||
| 8 | O11 | Opus | Kassaning yangi ko'rinishi uchun asos (dizayn bayrog'i, `pos` amallari): stol kartasidan bekor qilish (sabab bilan), ofitsiantni almashtirish (`POST /tables/{id}/assignment`), yuborilmagan qator izohini o'zgartirish, mehmonlar soni, «Избранное» | O10 | tayyor (2026-12-05) |
| 9 | O12 | Opus | Pulga tegadigan yangi amallar: buyurtma ichida skidka, oldindan to'lov, stollarni ajratish (to'lov oynasi o'zgarmaydi) | O11 | tayyor (2026-12-05) |
| 10 | S10 | Sonnet | Kassa «Столы» ekrani: chap panel, zonalar, filtrlar, 4 tugmali stol kartasi, pastki satr | O11, B2 | tayyor (2026-12-05) |
| 11 | S11 | Sonnet | Kassa buyurtma ekrani: mehmonlar bo'yicha ro'yxat, jami, qator tugmalari, kategoriyalar, «Избранное», «Ещё», «Скидка и действия», «Оплатить» → hozirgi to'lov oynasi | S10, O12 | tayyor (2026-12-05) |
| **4-bosqich: Hisobotlar** |||||||
| 12 | O13 | Opus | Server: smena raqami bo'yicha tanlash, «Гостей», «По заказам»da smena raqami, to'lov usuli, holat (bekor qilinganlar bilan) | — | tayyor (2026-12-05) |
| 13 | O14 | Opus | Server: AliPoster «по дням недели» (taomlar, vaqt oralig'i), ABC/XYZ sozlamalari (kategoriya, kun/hafta, chegaralar) | O13 | tayyor (2026-12-05) |
| 14 | S8 | Sonnet | Hisobot ro'yxati nomlari AliPoster'dagidek va ekranlar: «Итоговый», jadvallar, ABC/XYZ, «Кассовые смены», «Печатать» | O14, B2 | tayyor (2026-12-05) |
| **5-bosqich: Yakun** |||||||
| 15 | S9 | Sonnet | Tarjimalar (uz/ru/en) va qo'llanma matnlari | hammasi | tayyor (2026-12-05) |
| 16 | S12 | Sonnet | To'liq tekshiruv (alohida nusxa, printer simulyatori); egasi telefonda sinaydi; tasdiqdan keyin yangi ko'rinish standart bo'ladi; ish vaqtidan tashqarida choyxonani yangilash va haqiqiy printerda tekshirish | S9 | lokal tekshiruv bajarildi, 2 xato tuzatildi (2026-12-05); telefon sinovi qoldi |

**Har qism oxirida:** testlar va build, alohida nusxada brauzer tekshiruvi, shu faylga yozuv, commit/push uchun egasidan
ruxsat. Opus qismini boshlashdan oldin ham ruxsat so'raladi. Pul, chek va oshxonaga yuborish mantiqini faqat Opus
o'zgartiradi.

**Qilinmaydi (ma'lumot yo'q):** foyda va tannarx, bonus, kuryer, oldindan buyurtma va ingredient hisobotlari.

**Ma'lumotnoma rasmlari:** wiki.alipos.uz `kassa-novyy-dizayn/*` va `kassa-poshagovo/otchety-kassy`.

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

**S3 bajarildi (2026-12-04)**
- `public/manifest.webmanifest`: nomi «Dunyo Choyxonasi» (belgi ostida «Dunyo»), to'liq ekran (`standalone`),
  ochilish manzili `/login` — kirgan xodim o'z paneliga, kirmagan xodim kirish oynasiga tushadi.
- Belgilar choyxonaning o'z logotipidan (`dunyo-logo.png`): `icon-192.png`, `icon-512.png`,
  `icon-maskable-512.png` (Android), `apple-touch-icon.png` 180×180 (iPhone).
- `index.html`: manifest, iPhone belgisi va ilova meta qatorlari. `sw.js` o'zgarmadi, backend o'zgarmadi.
- O'rnatish: Android Chrome — ⋮ → «Ilovani o'rnatish» / «Bosh ekranga qo'shish»; iPhone Safari —
  «Ulashish» → «На экран Домой» (ilovada qayta bir marta login so'raladi).
- Haqiqiy telefonda sinalmagan. Android'da to'liq ilova bo'lib o'rnatilishi uchun https (domen) kerak;
  lokal http manzilda oddiy yorliq bo'ladi. Test: `frontend/tests/phoneApp.test.mjs`.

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

### B1 — JavaPos nomi va logotipi (tayyor)

- `src/utils/brand.js`: xodim (kirgan yoki `/login`da) — JavaPos: sahifa sarlavhasi, tab belgisi, telefon ilovasi
  (manifest faqat shu tomonda ulanadi), iPhone belgisi. Mijoz — Dunyo Choyxonasi, manifestsiz.
- Yuqori panel va kirish oynasi: `components/JavaPosMark.jsx` (oq katakda belgi). Mijoz paneli va bosh sahifa
  o'zgarmadi.
- Belgilar `docs/brand/javapos-mark.png` dan kesilgan: `public/javapos-*.png`, `icon-192/512/maskable-512.png`.
- Xodim xabarlaridagi dastur nomi «RestAron» → «JavaPos» (aloqa xabarlari, xato sahifasi, hisobot fayli nomi).
- O'zgarmadi: cheklar, `RESTARON_*.bat` fayl nomlari va ularning yozuvlari, server ichidagi nomlar.
- Sinov (lokal nusxa): kirish oynasi, admin paneli, mijoz bosh sahifasi, QR stol sahifasi, xato sahifasi.
  Haqiqiy telefonda sinalmagan.

### O10 — ofitsiant: taomga izoh, tayyor izohlar, пречек (tayyor)

Ekranlar uchun (S5b, S6) `pos` dan:
- `pos.handleAddItem(menuItem, quantity, takeaway, guest, note)` — 5-qiymat taom izohi. Izoh tozalanadi (bo'sh joylar,
  255 belgi; bo'sh — izohsiz). Boshqa izohli bir xil taom alohida qator bo'ladi (server ham shunday birlashtiradi),
  izoh oshxona chekiga chiqadi. Izohsiz «+» oldingidek.
- `pos.dishComments` (tayyor izohlar, `{id, text, category_id}`), `pos.dishCommentsFor(menuItem)` (shu taom
  kategoriyasiga va hammaga), `pos.loadDishComments()`. Bir nechta izohni ekran `, ` bilan qo'shib uzatadi.
- `pos.canPrintPrecheck`, `pos.unsentDishCount`, `pos.handlePrintBill()` — ofitsiant пречеки. Ofitsiant uchun hamma
  taom oshxonaga yuborilgan bo'lishi kerak (пречек hisobni qulflaydi, yuborilmagan taom hisobda qolib, oshxonaga
  bormasligi mumkin edi). Admin/kassir uchun avvalgidek. Qayta bosish bir marta chop etadi (Idempotency-Key).

Server:
- `dish_comments` jadvali (`models/dish_comment.py`), `GET/POST /dish-comments/`, `PATCH/DELETE /dish-comments/{id}`.
  O'qish — barcha xodim; o'zgartirish — admin/developer, audit `dish_comment_changed`. O'chirish ro'yxatdan oladi.
  Birinchi o'qishda 6 ta standart izoh yoziladi (`core/dish_comments.py`). `category_id` boshqa restoranniki
  bo'lsa — 422. Izoh 2–60 belgi.
- Testlar: `tests/test_dish_comments_o10.py` (7 ta), `frontend/tests/posMutationQueue.test.mjs` (+3).
- Yuborilmagan qator izohini keyin o'zgartirish — O11 da.

### B2 — 3 ta tanlanadigan rang (tayyor)

- Rang yuqori paneldagi palitra tugmasidan tanlanadi, shu qurilmada saqlanadi (`restaron_staff_color`, standart
  binafsha). Xodim tomonida `data-theme="javapos"` + `data-accent`; mijoz tomonida restoran temalari o'zgarmagan.
- Palitralar `src/index.css` boshida (`--jp-*`). Eski ekranlardagi umumiy ko'k-kulrang ranglar va asosiy yashil
  tugmalar shu o'zgaruvchilarga o'tdi (`index.css`, `TablesTab.css`). «Tayyor», «bo'sh», «aloqa bor» belgilari
  yashil qoldi. To'lov oynasi (`.dunyo-checkout`) eski ranglarida.
- Eski ekranlar faqat tungi ko'rinishga yozilgan. Yorug' rejim va almashtirgich yangi ekranlarda (S5a dan boshlab).
- Sinov (lokal nusxa): kirish oynasi, kassa stollari va buyurtma (3 rang), «Stollar va QR», hisobot, boshqaruv,
  to'lov oynasi (ranglari o'zgarmagan), 375 px telefon, mijoz QR sahifasi (o'zgarmagan).

### S5a — ofitsiant: kirish, stollar, bildirishnomalar, «Смена» (tayyor)

Faqat `?design=alipos` yoqilgan qurilmada; `classic` ko'rinish va admin kassasi o'zgarmagan.
- Kirish oynasi (`pages/auth/AliposLoginView.jsx`; kirish mantiqi `Login.jsx` da): server aloqasi, til, tungi rejim.
- Stollar: Мои / Все / Свободные, bitta ro'yxatda zonalar bo'yicha, raqam bo'yicha qidirish. Mening stolim — tanlangan
  rangda, boshqa ofitsiantniki — och rangda, «Пречек» — to'q sariq; summa, ochiq vaqt, «2 ta buyurtma» belgisi.
  Qo'ng'iroq belgisi — chaqiruvlar va tayyor taomlar soni.
- Bildirishnomalar: «Вызовы» (Принято) va «Готовые» (Подано).
- «Смена»: menda ochiq summa, stollarim, zalda band; server aloqasi, tungi rejim, «Столы списком», ovoz, til,
  dastur rangi, profil, «Выйти». Yuqori umumiy panel bu ko'rinishda yashirilgan.
- Ranglar `pages/waiter/alipos/alipos.css` da (`--ap-*`, faqat `.ap` ichida); yorug' (standart) / tungi shu qurilmada
  saqlanadi (`restaron_staff_mode`), ro'yxat ko'rinishi — `restaron_table_list`.
- Sinov (lokal nusxa, sinov ofitsianti, 375 px): kirish oynasi, stollar, filtrlar, qidiruv, mehmon chaqiruvi va
  «Принято», «Смена», tungi + ko'k + ro'yxat, brauzer «orqaga», stol ochib qaytish, `?design=classic`.
  Haqiqiy telefonda sinalmagan. Testlar: backend 765, root 85, frontend 172; build o'tdi.

### S5b — ofitsiant: menyu, taom oynasi, buyurtma (tayyor)

Faqat `?design=alipos` qurilmasida. Server, narx hisobi va oshxonaga yuborish o'zgarmagan — ekranlar `pos`
amallarini chaqiradi.
- Band stol hisobda, bo'sh stol menyuda ochiladi. Menyu: Butun menyu / Sevimlilar / Taomlar / Ichimliklar,
  bo'lim plitkalari, qidiruv, rasmlar almashtirgichi (`restaron_menu_photos`, «Смена» da ham), «Stop», yangi soni,
  pastda «Tayyor».
- Taom oynasi: Miqdor / Summa, − son +, tez 0,5·1·2·3·5. Tortiladigan taom avval qo'shiladi, keyin o'zining
  oynasi: Summa / Og'irlik va ekran klaviaturasi.
- Buyurtma: yangi qatorda «− n +», yuborilganida son va vaqt; qatorni bosish — miqdor, narx/og'irlik, o'chirish
  yoki bekor qilish; buyurtma izohi; «+ Menyu», «Oshxonaga (n)» yoki «Hisoblash».
- «⋯»: boshqa stolga ko'chirish (bo'shiga ko'chirish yoki yangi jami ko'rsatib birlashtirish), izoh, пречек,
  begunokni qayta chiqarish. «Hisoblash»: summalar va «Пречек chiqarish»; hisobni yopish yo'q.
- Yuborilmagan taom bilan «orqaga»: yuborish / qolish / yubormasdan chiqish.
- Fayllar `pages/waiter/alipos/`: `MenuScreen`, `OrderScreen`, `OrderSheets`, `Sheet`, `QuantityPicker`,
  `orderModel.js`.
- Bekor qilish sababi, «С собой», mehmon tablari va stoldagi bir nechta buyurtma S7 da qo'shildi (pastda).
- **Ma'lum cheklov:** telefonning o'z «orqaga» tugmasi buyurtmadan stollarga savolsiz qaytaradi (taomlar
  buyurtmada saqlanib qoladi, oshxonaga ketmaydi). Savol qo'yish uchun hook o'zgarishi kerak (Opus).
- Sinov (lokal nusxa, sinov ofitsianti, 375 px, printer o'chiq): bo'sh va band stol, qidiruv, 2 porsiya va
  1,45 kg baliq qo'shish, yuborish, chiqishdagi savol, «⋯», bo'sh stolga ko'chirish, пречек va qulf, bir nechta
  buyurtmali stol, bekor qilish oynasi, izoh, «orqaga/oldinga», rus tili + tungi, `?design=classic`.
  Bitta hisobli band stolga birlashtirish ham sinaldi (jami to'g'ri); ikki hisobli stolga birlashtirishni server
  rad etadi (qoida shunday). Haqiqiy telefonda sinalmagan. Testlar: frontend 178, root 85; build o'tdi.

### S7 — ofitsiant: sabab, «С собой», пречек, mehmonlar, bir nechta buyurtma (tayyor)

Server, narx hisobi va oshxonaga yuborish o'zgarmagan — ekranlar `pos` amallarini chaqiradi. Ofitsiant ekranlari
faqat `?design=alipos` qurilmasida; sozlama sahifasi admin panelida hammaga ko'rinadi.
- **Bekor qilish sababi:** yangi ko'rinishdagi oyna — sabablar ro'yxati, «Hisobdan chiqariladi» belgisi, majburiy
  yoki ixtiyoriy izoh, «Orqaga» / «Bekor qilish · summa». Telefonning «orqaga» tugmasi oynani yopadi.
- **«С собой»:** menyu sarlavhasidagi tugma; taom oynasida, og'irlik oynasida va yuborilmagan qator oynasida
  almashtirgich; qatorda belgi.
- **Mehmonlar:** «Hammasi / Mehmon N / Olib ketish / +» tablari summalar bilan; menyu sarlavhasida tanlangan mehmon.
- **Пречек:** qulflangan hisobda «Bekor qilishni administrator yoki kassir qiladi» yozuvi.
- **Bir nechta buyurtma:** sarlavhada «N buyurtma» ro'yxati; «⋯» da «Stolga yangi buyurtma»,
  «Boshqa stolga ko'chirish» (stolda bitta hisob — eski ko'chirish/birlashtirish oynasi; bir nechta — shu hisobning
  o'zi ko'chadi), «Mehmonni boshqa stolga ko'chirish» (kamida ikki mehmonda taom bo'lsa). Boshqa ofitsiantning
  stolida ko'chirish tugmalari yashirin.
- **Admin:** «Restoran sozlamalari» → «Bekor qilish sabablari»: qo'shish, nomini o'zgartirish, «Hisobdan
  chiqariladi», «Izoh majburiy», ro'yxatdan olish va qaytarish. O'zgarishlar darhol saqlanadi.
- **Kiritilmadi (admin/kassir amallari, S10):** пречекni bekor qilish, taomni boshqa mehmonga o'tkazish
  («Разделение блюд»), hisobni mehmonlar bo'yicha ajratish, butun buyurtmani bekor qilish.
- Fayllar: `pages/waiter/alipos/TableOrderSheets.jsx` (yangi), `OrderScreen`, `OrderSheets`, `MenuScreen`, `Sheet`,
  `orderModel.js`; `pages/admin/CancelReasonsSettings.jsx` (yangi).
- **Ma'lum cheklov:** telefonning «orqaga» tugmasi buyurtmadan stollarga savolsiz qaytaradi (S5b dagidek); chek
  ko'rinishi oynasi hozircha eski (tungi).
- Sinov (lokal nusxa, printer o'chiq, 375 px sinov ofitsianti; sozlama — 1280 px sinov admini): mehmon tablari,
  «С собой» (menyu, taom, qator, 1,5 kg baliq), yuborilgan taomni majburiy izoh bilan bekor qilish, mehmonni va
  butun hisobni ko'chirish (summalar to'g'ri), stolda yangi buyurtma va ular orasida almashish, пречек qulfi,
  rus tili + tungi; sabablarda qo'shish, takror nom rad etilishi, o'zgartirish, olish va qaytarish. Haqiqiy
  telefonda sinalmagan. Testlar: frontend 181, root 85; build o'tdi (backend o'zgarmagan).

### S6 — tayyor izohlar: admin sozlamasi va taom oynasi (tayyor)

Server va hook o'zgarmagan (O10 API va `pos` amallari).
- **Taom oynasi** (`?design=alipos`): shu taomga tegishli tayyor izohlar tugmalar bo'lib chiqadi, bir nechtasini
  tanlash mumkin; «Boshqa…» — o'z matni. Izoh ro'yxat tartibida `, ` bilan qo'shiladi; 255 belgidan uzun bo'lsa
  qo'shib bo'lmaydi. Ro'yxat har ochilishda qayta o'qiladi. Qisqa ekranda «Qo'shish» tugmasi pastda turadi.
  Izoh qatorda va qator oynasida ko'rinadi, oshxona chekiga chiqadi.
- Tugmalar admin yozgan matnning o'zi (tarjima qilinmaydi) — oshxonaga aynan shu matn ketadi.
- **Admin:** «Restoran sozlamalari» → «Tayyor izohlar»: qo'shish, matnni o'zgartirish, «Barcha taomlar» yoki bitta
  kategoriya, ro'yxatdan olish va qaytarish. O'zgarishlar darhol saqlanadi.
- **Ma'lum cheklov:** tortiladigan taomga izoh berib bo'lmaydi (u bosilishi bilan qo'shiladi, tasdiqlangan maketda
  ham izoh yo'q) va qo'shilgan qator izohini o'zgartirib bo'lmaydi — ikkalasi O11 dagi «yuborilmagan qator izohini
  o'zgartirish» amalidan keyin qo'shiladi. Klassik ofitsiant ekranida izoh tanlash yo'q.
- Fayllar: `pages/waiter/alipos/MenuScreen.jsx`, `OrderScreen.jsx`, `orderModel.js` (`dishNote`);
  `pages/admin/DishCommentsSettings.jsx` (yangi).
- Sinov (lokal nusxa, printer o'chiq): sinov admini 1280 px — qo'shish, kategoriyaga bog'lash, takror rad etilishi,
  matn va kategoriyani o'zgartirish, olish; sinov ofitsianti 375 va 360×600 px — ikki tayyor izoh + o'z matni,
  izohsiz o'sha taom alohida qator, oshxona cheki navbatida izoh bor, kategoriya bo'yicha ko'rinish, rus tili.
  Haqiqiy telefon va printerda sinalmagan. Testlar: frontend 183, root 85; build o'tdi.

### O11 — kassa uchun asos: dizayn bayrog'i va `pos` amallari (tayyor)

Kassaning ko'rinishi o'zgarmadi — bu S10/S11 chizadigan ekranlar uchun poydevor.
- **Dizayn bayrog'i:** admin/kassir qurilmasida bir marta `?till=alipos` (yoki `?till=classic`) ochilsa eslab
  qolinadi (`restaron_till_design`); ofitsiantning `?design=` bayrog'idan alohida. Hozircha
  `pages/waiter/till/AliposTillView.jsx` klassik kassani ko'rsatadi — S10 shu faylning ichini almashtiradi.
- **Server:** `PATCH /orders/{id}/items/{item}/note {special_note}` — oshxonaga hali yuborilmagan qator izohi
  (bo'shliqlar tozalanadi, ≤255, bo'sh = izohni olib tashlash). Yuborilgan qator 409, пречекdan keyin 409, yopilgan
  hisob 400; versiya oshadi va hamma ekranga `order_updated` boradi. Bir xil izohli qatorlar qo'shilib ketmaydi.
  Boshqa ofitsiantning stolida yordamchi ofitsiant ham o'zgartira oladi (taom amallari qatori).
  Pul yozilgan hisobni (avans, naqd/karta/click/qarz summasi) bekor qilish endi 409 — pul izsiz yo'qolmasin.
- **`pos` amallari** (`pages/waiter/pos/useWaiterPos.js`):
  - `cancelOrder(order, {reason_id, reason_comment})` — butun hisobni bekor qilish, faqat admin/kassir; sabab
    majburiy (`cancelReasons`, `loadCancelReasons`); `cancelTableOrder(table, reason)` — stol kartasidan (stolda
    bitta hisob bo'lsa); `cancellingOrderId`. Oshxonaga yuborilgan taomli hisobni server faqat admin/developerga
    beradi (kassirga 403 — o'zgarmagan qoida).
  - `loadAssignmentWaiters()` → `assignmentWaiters`; `changeTableWaiter(waiterId | null, table?)` — stol va undagi
    barcha ochiq hisoblar boshqa ofitsiantga; `changingWaiter`.
  - `editItemNote(item, text)` — yuborilmagan qator izohi (tayyor izoh matnlari bilan birga ishlatiladi).
  - `setGuestCount(n)` — «Количество гостей», 1–50; taomi bor mehmonni olib tashlashni server rad etadi.
  - `favoriteItems` — «Избранное» = admin belgilagan `is_featured` taomlar (menyu tartibida).
- **S10/S11 uchun:** bu amallar faqat kassa ekranida chaqiriladi — ofitsiant ekranlarida `cancelOrder` va
  `changeTableWaiter` ishlatilmasligini test tekshiradi. Bekor qilish oynasi S7 dagi `CancelSheet` ga o'xshash
  (sabab ro'yxati, majburiy izoh), lekin bitta taom emas, butun hisob uchun.
- **Ochiq qoldi:** ofitsiant AliPos ekranida qator izohini tahrirlash tugmasi hali yo'q (S6 cheklovi) — amal
  tayyor, tugmani keyingi kichik qismda qo'shish mumkin.
- Fayllar: `backend/app/schemas/order.py` (`UpdateItemNoteRequest`), `routers/orders.py`, `services/order_items.py`,
  `services/order_status.py`, `core/table_assignment.py`; `frontend/src/pages/waiter/waiterDesign.js`,
  `WaiterDashboard.jsx`, `till/AliposTillView.jsx` (yangi), `pos/useWaiterPos.js`.
- Sinov: `backend/tests/test_till_actions_o11.py` (6), `frontend/tests/tillActions.test.mjs` (7),
  `waiterScreens.test.mjs` (+1). Lokal nusxada admin `?till=alipos` bilan kassa ochildi, bayroq saqlandi,
  ofitsiant bayrog'iga tegmadi. Testlar: backend 771, frontend 191, root 85; build o'tdi.

### O12 — pulga tegadigan amallar: chegirma, oldindan to'lov, stollarni ajratish (tayyor)

Hammasi faqat admin/kassir (ofitsiantga 403), yopilgan hisobda 400. To'lov oynasi o'zgarmadi.
- **«Скидка»** `PUT /orders/{id}/discount {percent}` yoki `{amount}` (bittasi; 0 — olib tashlash).
  - Foiz taomlar summasidan olinadi va taom qo'shilsa/kamaysa o'zi qayta hisoblanadi (`orders.discount_percent` —
    yangi ustun, ishga tushganda qo'shiladi). Summa qo'lda bo'lsa, hisob kamayganda chegirma hisobdan oshmaydi.
  - Kassir — `MAX_CASHIER_DISCOUNT_PERCENT` (10 %) gacha, admin — cheklovsiz; hisobdan katta summa 400; bo'sh hisob 409;
    пречекdan keyin 409; avans hisobdan ko'p bo'lib qolsa 409. Audit: `order_discount_set` (oldin/keyin).
  - To'lov oynasi chegirmani buyurtmadan oladi (avvalgidek). Admin bergan katta chegirmani kassir o'zgartirmasa,
    yopishda kassir chegarasi tekshirilmaydi; oynada summa o'zgartirilsa foiz o'chadi va oyna qoidalari ishlaydi.
- **«Добавить предоплату»** `PUT /orders/{id}/prepayment {amount}` — stol avansining yangi summasi (naqd).
  - Bron avansi bilan bitta daftar (`deposit_movements`, `received`/`refund` + `order_id`), shuning uchun kassa,
    smena va hisobotlar uni allaqachon hisoblaydi, yopishda esa avans ayriladi (`advance_amount`). 0 — qaytarish.
  - Faqat stoldagi buyurtma, stolda bitta ochiq hisob bo'lsa (avans stolga yoziladi); hisobdan oshsa 409.
    Пречекdan keyin ham mumkin (hisob summasi o'zgarmaydi). Audit: `order_prepayment_set`.
  - **Cheklov:** faqat naqd — karta/click bilan oldindan to'lov uchun daftarga to'lov turi va hisobotlarga
    o'zgarish kerak bo'ladi (egasi so'rasa alohida qism).
- **«Разделить столы»** `POST /orders/{id}/unmerge {source_order_id?}` — «Объединить столы»ni bekor qilish:
  oxirgi qo'shilgan stolning mehmonlari (qo'shilgandan keyin buyurtma qilgan taomlari bilan) o'z stoliga alohida
  hisob bo'lib qaytadi, mehmonlar 1 dan raqamlanadi, ofitsianti tiklanadi. Qaysi mehmonlar ekani birlashtirish
  audit yozuvidagi taomlardan aniqlanadi. Chegirma yoki stol avansi bo'lsa 409 (avval to'g'rilanadi), пречекdan keyin
  409, takror bosilsa 409. Audit: `table_accounts_unmerged`.
- **`pos` amallari:** `setOrderDiscount({percent} | {amount})`, `setOrderPrepayment(amount)`, `unmergeTables()`,
  `savingMoney`. Ofitsiant ekranlarida chaqirilmasligini test tekshiradi.
- **S11 uchun:** «Скидка и действия» oynasi: «Скидка» (foiz tugmalari + summa), «Обслуживание» (mavjud
  `openAccountFee`), «Добавить предоплату» (hozirgi avans `activeOrder.advance_amount`), «Перенести гостя»
  (`moveOrderToTable`), «Объединить столы» (mavjud `openTransfer` → birlashtirish), «Разделить столы»
  (`unmergeTables`), «Разделить заказ по гостям» (`splitGuestToNewOrder`). Chegirma bor bo'lsa mehmonni ko'chirish
  va bo'lish 409 beradi — ekranda avval chegirmani olib tashlashni ayting.
- Fayllar: `backend/app/services/order_adjustments.py` (yangi), `order_split.py` (`unmerge_tables`),
  `order_pricing.py`, `order_payments.py`, `routers/orders.py`, `schemas/order.py`, `models/order.py`,
  `core/database.py`; `frontend/src/pages/waiter/pos/useWaiterPos.js`.
- Sinov: `backend/tests/test_money_actions_o12.py` (9), `frontend/tests/tillActions.test.mjs` (+3). Lokal nusxada
  AudZal 7 (#R1-0009, 22 000): 10 % chegirma → 20 000, 5 000 avans → to'lov oynasida «Avans ayrildi: 5 000»,
  chegirma maydonida 2 000, qolgan to'lov 15 000; oyna to'lovsiz yopildi, chegirma va avans qaytarildi.
  Testlar: backend 780, frontend 194, root 85; build o'tdi.

### S10 — kassa «Столы» ekrani (tayyor)

Faqat `?till=alipos` da ko'rinadi; klassik kassa o'zgarmadi. Serverga yangi so'rov yo'q — hamma amal `pos` dan.
- **Chap panel:** «Столы», «С собой», «Доставка», «Смена», «Chaqiruvlar» (soni bilan; kassirga faqat tayyor
  taomlar), aloqa holati, yorug'/tungi. Tor ekranda (≤640 px) panel pastga tushadi, yorug'/tungi faqat «Смена»da.
- **Ekran:** zona tugmalari (band/jami; qayta bosilsa hamma zona), filtrlar Hammasi/Ochiq/Meniki/Bo'shlar (soni
  bilan), stol raqami bo'yicha qidiruv, zona satrida band soni va ochiq summa, pastda «Band x/y» va rang izohi.
- **Stol kartasi:** ofitsiant (bir nechta hisob bo'lsa soni), ochilgan vaqti, summa, qoldiq, пречек (to'q sariq).
  Tugmalar: bekor qilish (sabab va majburiy izoh), hisob chekini chiqarish, ko'chirish/qo'shish/almashtirish,
  ✓ naqd yopish. **✓ avval summani ko'rsatib so'raydi** (klassik kartadagi tugma darhol yopadi). Stolda bir
  nechta hisob bo'lsa bekor qilish va ✓ «stolni ochib tanlang» deydi.
- Kassir oshxonaga yuborilgan taomli hisobni bekor qila olmaydi (server rad etadi, oyna ochiq qoladi).
- **Maketdan farqi:** kartada buyurtma raqami o'rniga ofitsiant ismi (stollar API'sida raqam yo'q); maketdagi
  «Зал» va sozlash tugmasi qo'yilmadi (alohida amali yo'q, yuqori admin paneli qoldi).
- **S11 gacha:** stol ichidagi buyurtma ekrani, «С собой» va «Доставка» ro'yxatlari klassik ko'rinishda
  (`AliposTillView.jsx` ularga `ClassicWaiterView` beradi). S11 buyurtma ekranini shu yerda almashtiradi va
  O11/O12 `pos` amallaridan foydalanadi. (Bajarildi — pastdagi S11.)
- Fayllar: `frontend/src/pages/waiter/till/` — `AliposTillView.jsx`, `TillRail.jsx`, `TillTables.jsx`,
  `TillDialogs.jsx`, `TillShift.jsx`, `tillModel.js`, `till.css`; `utils/interfaceLabels.json`.
- Sinov: `frontend/tests/tillScreens.test.mjs` (6); frontend 200, build o'tdi (backend o'zgarmadi). Lokal nusxada:
  zonalar va filtrlar, bekor qilish, ✓ naqd yopish, ko'chirish oynasi, «С собой»dan qaytish, «Смена», bildirishnomalar,
  tungi rejim, 375 px (uz/ru). Chek tugmasi brauzerda bosilmadi (haqiqiy printerga so'rov yuborilmaydi).

### S11 — kassa buyurtma ekrani (tayyor)

Faqat `?till=alipos` da (admin panelidagi kassa); klassik kassa va to'lov oynasi o'zgarmadi. Serverga yangi so'rov
yo'q, summalarni ekran hisoblamaydi — hammasi `pos` va server javobidan. Panel tashqarisida ochilgan kassa klassik
qoladi.
- **Chap ustun:** stol nomi, buyurtma raqami (stolda bir nechta hisob bo'lsa ro'yxat), vaqt, mehmonlar, ofitsiant;
  taomlar mehmonlar bo'yicha (sarlavha bosilsa yangi taomlar shu mehmonga), oshxonadagilarida olov belgisi; taomlar,
  xizmat (yoki dastavka), chegirma, avans, «To‘lash qoldi», «Jami hisob».
- **Tanlangan qator tugmalari:** + − , miqdor/summa (tortiladigan taomda narx va og'irlik), izoh (tayyor izohlar
  bilan), «С собой», boshqa mehmonga, o'chirish. Oshxonaga yuborilgan taomda izoh va «С собой» o'chiq; kamaytirish
  va o'chirish rolga qarab, sabab oynasi bilan.
- **Menyu:** rangli kategoriya kartalari → taomlar (bir bosishda 1 ta qo'shiladi), qidiruv, rasmlar; o'ngda
  «Избранное» (admin «Tavsiya etiladi» deb belgilagan taomlar), tor ekranda yulduz tugmasi.
- **«Ещё»:** oshxonaga izoh, mehmonlar soni, ofitsiantni almashtirish, olib ketish rejimi, mijoz ma'lumotlari
  («С собой»/dastavkada). **«Скидка и действия»:** chegirma (foiz/summa), xizmat foizi, avans, mehmonni yoki
  buyurtmani ko'chirish, stollarni ajratish, hisobni bo'lish. Oyna faqat amal muvaffaqiyatli bo'lsa yopiladi.
- **Pastki satr:** Orqaga (yuborilmagan taom bo'lsa so'raydi), «+ Mehmon», «Ещё», «Oshxonaga» (yangilar soni),
  «To‘lash» → hozirgi to'lov oynasi. Avans bo'lsa tugmada serverdagi qoldiq turadi.
- **«С собой» / «Доставка»:** buyurtmalar kartalari, qidiruv, yangi buyurtma.
- Tor ekran: ≤1100 px «Избранное» ustuni yashirinadi; ≤760 px bitta ustun, «Taomlar / Buyurtma» almashtirgichi.
- **Maketdan farqi:** «Комментарий к чеку» qo'yilmadi (`pos` da buni saqlaydigan amal yo'q — Opus ishi); izoh taom
  qo'shilgach qator tugmasi bilan yoziladi; yettinchi qator tugmasi «С собой»; пречек sarlavhadagi printer tugmasi
  yoki «Jami hisob ›» oynasidan; ko'chirish/qo'shish/almashtirish oynasi klassik qoldi.
- Fayllar: `frontend/src/pages/waiter/till/` — `TillOrder.jsx`, `TillOrderSide.jsx`, `TillMenu.jsx`,
  `TillOrderSheets.jsx`, `TillCounterList.jsx`, `tillOrderModel.js`, `AliposTillView.jsx`, `till.css`;
  `utils/interfaceLabels.json`.
- Sinov: `frontend/tests/tillOrder.test.mjs` (6); frontend 206, root 85, build o'tdi (backend o'zgarmadi). Lokal
  nusxada (printerlar faqat 127.0.0.1): taom qo'shish, mehmonlar, qator tugmalari, chegirma/avans/xizmat,
  mehmonlar soni, ofitsiant, oshxonaga yuborish, sabab oynasi, пречек va uni bekor qilish, to'lov oynasi ochilishi
  (to'lov qilinmadi), «С собой» yangi buyurtma, tortiladigan taom, «Избранное», 1280/1000/375 px, ruscha, tungi
  rejim. Brauzerda sinalmadi: dastavka buyurtmasi, hisobni bo'lish va ko'chirishni oxirigacha bajarish.

**S4 — maket (2026-12-04, egasi tasdiqladi)**
- Fayl: `docs/maket/alipos_maket.html` — 16 ta telefon ekrani, mijoz qismi, 4 ta admin kassa ekrani, 6 ta hisobot;
  3 rang va yorug‘/tungi almashtirgich. Brauzerda ochiladi, serverga ulanmaydi, ismlar va summalar namuna.
- S5/S6 uchun diqqat (O10 da hal qilindi, pastdagi O10 bo‘limiga qarang): taomga izoh (`special_note`) API'da bor, lekin `pos.handleAddItem` uni qabul qilmaydi —
  taom oynasidagi izoh va tayyor izohlar uchun hook va navbatga o‘zgarish kerak (Opus; navbat qatorlarni izoh
  bo‘yicha ham ajratishi kerak). «Избранное» = `is_featured`. Printer holati ofitsiantga yopiq (403), «Смена»da
  faqat server aloqasi ko‘rsatiladi.

**S5 — Sonnet vazifasi (rejada S5a va S5b; ko‘rinish tasdiqlangan maketdagidek)**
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

### O13 — smenalar, «Гостей», «По заказам» (tayyor)

- **Smena raqami** Z-hisobotdan olinadi (yangi jadval yo'q): yopilgan smena — Z-hisobotning `shift_number`i va
  `opened_at`..`closed_at`; ochiq smena — oxirgi Z yopilgandan hozirgacha, raqami «Z soni + 1» (kassa keyingi Z
  hisobotga aynan shu raqamni beradi). Kassir ismi smena yopilgandagi audit yozuvidan (bugungi ism qo'shilmaydi).
  Yangi fayl: `backend/app/services/report_shifts.py`.
- `GET /stats/report-shifts?restaurant_id&limit=60` — «По сменам» tanlovi uchun: avval ochiq smena, keyin yopilganlar
  (yangisi birinchi). Har birida `number`, `opened_at`, `closed_at` (ochiqda `null`), `is_open`, `cashier`, `id`.
- `GET /stats/report-final?...&mode=shift&shift_number=N` (va `.../print`) — tanlangan smena. `shift_number`siz —
  ochiq smena (avvalgidek). Noma'lum raqam — 404. Javobda yangi `shift` (smena kartasi: raqam, ochilgan/yopilgan,
  kassir, ochiqmi; «По фильтру»da `null`) va `tiles.guests_count` («Гостей» — to'langan buyurtmalardagi mehmonlar
  soni). Yopilgan smenada «Внесение/Расходы» o'sha Z-hisobotdan. «Открытые заказы» doim hozirgi holat (tarixi yo'q) —
  `notes`da yoziladi. Chekda «Смена №N» va «Гостей» qatori.
- `GET /stats/reports/orders` («По заказам») qatorlariga qo'shildi: `shift_number` (to'langan — yopilgan vaqti,
  bekor qilingan — bekor qilingan vaqti bo'yicha; birinchi ma'lum smenadan oldingisi `null`), `closed_at`
  («Дата окончания»), `payment_method` (`cash|card|click|debt|mixed`), `status` (`paid|cancelled`), `guests_count`.
  **Bekor qilingan buyurtmalar** ham qator bo'lib keladi: `status='cancelled'`, `sales_amount=null`,
  `cancelled_amount` (bekor qilingan paytdagi summa), `cancelled_by`, `reason`, `items`. Faqat butun buyurtma
  bekor qilinganlari (`order_cancelled`); birlashtirilib yopilgan hisob va taomlari bittalab olib tashlangan hisob
  kirmaydi (ular «По отменам»da). `totals`: `orders_count` va `sales_amount` faqat to'langanlar; yangi
  `cancelled_count`, `cancelled_amount`, `debt_count`, `guests_count`. Eksport va «Печатать» yangi ustunlar bilan
  (chekda «[Отменён]»). «Кассовые смены» qatorlarida `shift_number`. Hisoblash versiyasi 6.
- Testlar: `backend/tests/test_reports_o13.py` (3 ta); backend 783, root 85 (frontend o'zgarmadi).
- Sinov (lokal nusxa, printerlar faqat 127.0.0.1): ochiq smena №1 → Z-hisobot yopildi → ro'yxatda №2 ochiq va №1
  yopiq (kassir bilan); «Итоговый» №1 bo'yicha Z-hisobot summasi bilan bir xil (1 buyurtma, 11 000); «По заказам»da
  bekor qilingan buyurtma sababi va smena raqami bilan, birinchi smenadan oldingi buyurtmada smena yo'q.

**S8 uchun (O13 dan):** «Итоговый»da «По сменам | По периоду»; «По сменам»da `report-shifts` ro'yxatidan smena
tanlash (standart — ochiq smena), smena kartasi `shift`dan, «Гостей» plitkasi `tiles.guests_count`. «По заказам»
ustunlari: Тип (`order_type`), Номер заказа, Номер смены, Создано, Дата окончания, Итого (bekor qilinganda
`cancelled_amount` chizilgan holda), Способ оплаты, Статус («Оплачен» / «Отменён»; `debt_amount` bo'lsa «В долг»
belgisi). Pastda: Кол-во заказов = `orders_count + cancelled_count`, Отменено = `cancelled_count`, Долг =
`debt_count`, Общая сумма = `sales_amount`. «Кассовые смены»da ochiq smena qatori `report-shifts`ning birinchi
yozuvidan.

### O14 — «Продукты по дням недели» va ABC/XYZ sozlamalari (tayyor)

- **Manba:** AliPos wiki (`kassa-poshagovo/otchety-kassy#analitika`) bu ikki hisobotni qisqa tasvirlaydi:
  «Отчет по продуктам по дням недели» — «Категория», «День недели», sana; vaqt oraliqlari bo'yicha o'rtacha sotuv.
  ABC/XYZ — «Категории», «Вариация» («День»), chegaralar «A: 80, B: 15, C: 5» (tushum foizida, «Изменить»).
  Qolgan tafsilotlar wiki'da yo'q — quyidagicha belgilandi.
- Yangi fayl: `backend/app/services/report_analysis.py`. Sozlamalar barcha katalog hisobotlarining `GET`, `/export`
  va `/print` so'rovlarida (bilmagan hisobot e'tiborsiz qoldiradi): `category` (bir necha marta — tarixiy kategoriya
  nomi), `weekday` (1 dushanba … 7 yakshanba), `interval_hours` (1/2/3/4/6, standart 1), `variation` (`day|week`),
  `abc_a` / `abc_b` (standart 80 / 15; C — qolgani), `xyz_x` / `xyz_y` (standart 10 / 25). Noto'g'ri qiymat — 422.
- **Yangi hisobot `weekday-dishes`** («Продукты по дням недели», katalogda 25-hisobot): qatorlar — taomlar
  (`name`, `category`, `quantity` jami porsiya, `average_per_day`, `sales_amount`, `orders_count`), ustunlar —
  `intervals` ro'yxatidagi vaqt oraliqlari (masalan «12:00–13:00»; qatorda shu nomli kalit). Katakda — davrdagi
  shunday kunlarda (tanlangan hafta kuni yoki hamma kunlar) o'rtacha nechta porsiya sotilgani. Vaqt — taom
  buyurtmaga qo'shilgan vaqt (eski satrda buyurtma vaqti); davr — to'langan buyurtmalar yopilgan vaqti. Tortiladigan
  taomda porsiya soni (kg emas). Javobda `days_count`, `weekday_name`, `settings`; `totals`da har oraliq bo'yicha
  hammasi, `average_per_day`, `orders_count`, `item_sales_amount`.
- **ABC/XYZ:** `category` bo'yicha tanlov, `variation=week` — XYZ haftalik miqdordan (4 haftadan qisqa davrda
  ogohlantirish), chegaralar sozlamadan. Javobda `settings` (`abc_c` bilan), qatorlarda yangi `category`.
  Standart qiymatlarda natija avvalgidek.
- «По блюдам» ham `category` bo'yicha tanlanadi, qatorlarda `category`. Kategoriya tanlanganda `totals` faqat
  tanlangan taomlarni o'z ichiga olgan buyurtmalardan (`orders_count`, `item_sales_amount`).
- «Печатать»: sozlamalar sarlavha ostida (A/B/C, X/Y, kun/hafta, hafta kuni, kategoriyalar); «Продукты по дням
  недели»da har taom ostida sotuv bo'lgan oraliqlar. Eksportda «Kategoriya» va oraliq ustunlari. Hisoblash versiyasi 7.
- Testlar: `backend/tests/test_reports_o14.py` (2 ta); `test_report_catalog.py`da hisobotlar soni 25. Backend 785,
  root 85 (frontend o'zgarmadi).
- Sinov (lokal nusxa): «Продукты по дням недели» 30 kunga va bitta hafta kuniga 2 soatlik oraliq bilan; ABC/XYZ
  70/20/10 va haftalik «Вариация», mavjud bo'lmagan kategoriya — bo'sh natija; A + B > 100 — 422.

**S8 uchun (O14 dan):** «Продукты по дням недели»: «Категория» (ko'p tanlov, `category`), «День недели»
(Hammasi / Пн…Вс), «Интервал» (1/2/3/4/6 soat), «От/До»; jadval — taom × `intervals`, pastda `totals`.
«ABC/XYZ анализ»: «Категории», «Вариация» (День / Неделя), «Изменить» oynasida A/B (C avtomatik) va X/Y;
standartlar 80/15/5 va 10/25. Kategoriya nomlari menyu kategoriyalari ro'yxatidan.

**S8 — Sonnet vazifasi (hisobotlar ekranlari)**
- O13 va O14 dan keyin boshlanadi; ko‘rinish tasdiqlangan maketdagidek.
- Hisobotlar ro'yxati AliPos'dagidek guruhlar bilan; nom `titles[til]` dan (`ru` — AliPos atamasi).
- «Итоговый» sahifasi: «По последней смене | По фильтру» almashtirgich, buyurtma turi filtri, `tiles` plitkalari,
  «Оплаты заказов», «Топ 5 блюд», «Типы заказов» jadvallari; `warnings` sariq, `notes` kulrang.
- Har hisobotda «Печатать» tugmasi → tegishli `.../print` so'rovi, javobdagi printer nomini ko'rsatish.
- «ABC/XYZ анализ»: guruh belgisi (AX ... CZ) rangli; «По дням недели»: 7 qator, tartib o'zgarmaydi.
- «Финансы» bo'limida faqat «Кассовые смены».

**Bajarildi (2026-12-05).** Yangi hisobotlar `?till=alipos` bayrog'i bilan admin «Отчёты» bo'limida chiqadi;
bayroqsiz klassik hisobotlar o'zgarmagan. Backend o'zgarmadi — ekranlar O13/O14 bergan javoblarni ko'rsatadi,
summa va foizlarni server hisoblaydi (ekranda faqat «Оплаты заказов» ulushi foizda).
- Fayllar: `frontend/src/pages/admin/reports/alipos/` (ro'yxat, `FinalReport`, `TableReport`, `ShiftsReport`,
  sozlamalar, `reports.css`); `AdminDashboard.jsx`ga ulandi.
- Chapda AliPos ro'yxati (tor ekranda bitta tanlash ro'yxati), yorug'/tungi tugmasi. Oxirida «Прочее»:
  «Сводка и сохранённые копии» (klassik, saqlangan nusxalar bilan), eski to'lovlar ro'yxati, KPI, cheklar arxivi,
  taom bekor qilishlar, qarzlar — rol bo'yicha avvalgidek.
- «Итоговый»: «По сменам | По периоду», smena tanlash, buyurtma turi, plitkalar, uch jadval, yopilgan buyurtmalar
  ro'yxati va chek oynasi; «Печатать». Jadval hisobotlari: «От/До» + «Сгенерировать», Excel, PDF, «Печатать»,
  kategoriya / hafta kuni / interval / variatsiya / A-B-X-Y chegaralari. «Кассовые смены»: ochiq smena birinchi,
  yopiqlarida «Пересчёт кассы».
- Mijoz so'rovi uchun yangi tarjimalar `interfaceLabels.json`da (O13/O14 server ogohlantirishlari bilan). ABC
  chegaralari yozilgan ogohlantirish (raqamli matn) hali faqat o'zbekcha — S9.
- Testlar: `frontend/tests/aliposReports.test.mjs` (10 ta); frontend 216, root 85, build o'tdi.
- Sinov (lokal nusxa, printer faqat 127.0.0.1): yopiq va ochiq smena «Итоговый»da; «По заказам», Excel javobi,
  chek oynasi, «Печатать»; «Продукты по дням недели» 3 soatlik oraliqda; kategoriya tanlovi va chegaralar oynasi;
  «Кассовые смены» va kassani sanash oynasi (saqlanmadi); ruscha, tungi rejim, 375px; klassik rejim o'zgarmagan.
  Haqiqiy printer va haqiqiy telefonda tekshirilmagan.

### S9 — tarjimalar va qo'llanma (tayyor, 2026-12-05)

- Yangi amallarning server xabarlari (skidka, stollarni ajratish, smenalar, hisobot sozlamalari, tayyor izohlar)
  ruscha va inglizcha. Raqam yoki mehmon nomi bor xabarlar (`posLabels.js` dagi `patterns`) ham tarjima qilinadi,
  jumladan ABC/XYZ ogohlantirishi.
- O'zbekcha server matnlaridagi ruscha so'zlar almashtirildi: «Olib ketish», «Mehmon N», «Variatsiya», «Kassaga
  kirim va xarajatlar», «Ochiq buyurtmalar». Hisob va qoidalar o'zgarmagan, faqat matn.
- Xodimlar uchun qo'llanma: `docs/YANGI_KORINISH_QOLLANMA.md`.
- Tarjima qilinmagan: eski printer sinovi oynasining ko'p qatorli xabarlari va bir eski oshxona ogohlantirishi
  (klassik ekranlar); chekka chiqadigan matnlar o'zgarmagan.
- Testlar: `frontend/tests/translations.test.mjs` (4); frontend 220, build o'tdi. Sinov (lokal nusxa): «ABC/XYZ»
  va «Итоговый» izohlari ruscha va o'zbekcha.

### S12 — to'liq tekshiruv (lokal nusxa, 2026-12-05; telefon sinovi qoldi)

Alohida nusxa va faqat 127.0.0.1 dagi printer simulyatori; ishlayotgan serverga va haqiqiy printerga so'rov
yuborilmagan.

**O'tdi**
- Ofitsiant (375px): bo'sh stol → miqdor va tayyor izoh, tortiladigan taom (1,5 kg = 180 000), 2-mehmon,
  «Olib ketish» → «Oshxonaga»: 3 ta chek sozlangan printerlarga, mehmon sarlavhasi, izoh va «С СОБОЙ» belgisi bilan;
  yuborilgan taomdan 1 portsiya sabab bilan bekor qilindi; пречек chiqdi va hisob qulflandi.
- Kassa (1280px): пречекni bekor qilish; 15 % skidka kassirga rad etildi, 10 % saqlandi; 100 000 avans; to'lov
  oynasida qoldiq 137 000; chekda jami 237 000, avans 100 000, qolgan 137 000; stol bo'shadi.
- Hisobot: X-hisobot (naqd 237 000, xizmat 23 700); «Итоговый»da tushum, xizmat, skidka, bekor qilingan 45 000 (1),
  mehmonlar 2, eng ko'p sotilgan taomlar to'g'ri; ochiq buyurtmalar 1 150 150 = stollarda 1 145 150 + olib ketish 5 000.
- Testlar (S9 dan keyin): backend 785, ildiz 85, frontend 220, build o'tdi.

**Topilgan va tuzatilgan xatolar (egasi ruxsati bilan)**
1. «По долгам» hisoboti ochilmasdi: ro'yxatdagi nomi «Прочее» ichidagi «Qarzlar» bilan bir xil kalitga (`debts`)
   ega edi. Eski bo'limlar kaliti endi `tab:` bilan boshlanadi (`otherKey`).
2. «Итоговый»da avans ko'rinmasdi (237 000 savdoda naqd 137 000 = 100 %), «Кассовые смены»dagi ochiq smena naqdi
   X-hisobotdan farq qilardi. Endi to'lovlar jadvalida «Аванс» qatori bor, qatorlar tushumga teng; ostida va
   chop etilgan matnda kassaga tushgan naqd (olingan avanslar va to'langan qarzlar bilan, Z-hisobotdagidek;
   buyurtma turi tanlanganda ko'rsatilmaydi). Ochiq smena «Naqd» ustuni shu summani ko'rsatadi. To'lov va X/Z
   hisobi o'zgarmagan.
3. Uzun hisobotda sahifaning oq foni oxirigacha yetmasdi (`.apr-page` siqilib qolardi). Tuzatildi; lokal nusxada
   1280px va 375px kenglikda tekshirildi, frontend testlari 222.

**Ikki eski xato ham tuzatildi (egasi ruxsati bilan, 2026-12-05)**
1. To'lanmagan hisob bor payt Z bosilsa, oynada JSON chiqardi. Endi: «Smena yopilmadi: 9 ta to'lanmagan buyurtma bor.
   Avval ularning hisobini yoping yoki bekor qiling, keyin Z-hisobotni qayta bosing.» (ru/en tarjimasi bilan).
   Smena yopish qoidasi o'zgarmagan.
2. To'lov chekida (va umumiy stol hisobida) stol «Н#5» bo'lib chiqardi. Endi «#5», пречекdagidek. O'zgarish faqat chek
   matnida (`format_pre_check`); arxivdagi stol nomi va qidiruv o'zgarmagan. Ilgari saqlangan cheklar qayta chop
   etilsa, eski matni bilan chiqadi.

Lokal nusxada tekshirildi: Z xabari o'zbekcha va ruscha; naqd yopilgan sinov hisobining cheki printer
simulyatorida «Стол: АудЗал #4». Testlar: backend 791, ildiz 85, frontend 224, build o'tdi.

**Qulaylik va eski ekranlar**
- Smenani yopish (Z) yangi hisobotlarda yo'q: «Прочее» → «To'lovlar ro'yxati (eski)» → «Batafsil kassa».
- (Avvaldan shunday) Oshxonaga ketgan taom bekor qilinsa oshxonaga chek chiqmaydi; ofitsiantga og'zaki aytish
  eslatiladi, administratorga xabar boradi.

**Tekshirilmadi:** smenani haqiqatan yopish (nusxadagi 9 ochiq hisob sabab; majburan yopilmadi), karta va Click
to'lovi, haqiqiy printer, haqiqiy telefon.

**Egasi telefonda sinaydigan ro'yxat**
1. `?design=alipos` bilan oching, stollar o'qilishini va qidiruvni tekshiring.
2. Bo'sh stol: oddiy taom, tayyor izoh, tortiladigan taom, 2-mehmon, «С собой».
3. «На кухню»: har bir chek kerakli printerdan chiqdimi, izoh va mehmon o'qiladimi.
4. Yuborilgan taomni bekor qiling va oshxonaga og'zaki ayting.
5. Пречек chiqaring; kassada skidka, avans, to'lov; chekdagi summalarni solishtiring.
6. Telefonning «orqaga» tugmasi, ekran o'chib yonishi va Wi-Fi uzilib ulanishini sinang.

### Yangi dizayn hamma qurilmada (2026-12-06)

- `pages/waiter/waiterDesign.js`: standart dizayn endi `alipos` — ofitsiant telefoni ham, admin/kassir kassasi va
  hisobotlar ham manzilga hech narsa qo'shmasdan yangi ko'rinishda ochiladi.
- Eslab qolish kalitlari yangilandi (`restaron_waiter_design_v2`, `restaron_till_design_v2`): oldin biror qurilmada
  saqlangan `classic` tanlovi endi ta'sir qilmaydi.
- Eski dizayn zaxira yo'l sifatida qoldi: shu qurilmada bir marta `?design=classic` (ofitsiant) yoki `?till=classic`
  (kassa) ochilsa, o'sha qurilma eski ko'rinishni eslab qoladi; `?design=alipos` / `?till=alipos` qaytaradi.
