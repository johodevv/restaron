# JavaPos dizayni — holat, reja va topshirish (2026-12-06)

Bu fayl dizayn ishini kim davom ettirsa (Claude yoki Codex), o'sha uchun yozilgan. Unda nima qilingani, nima qolgani,
qanday tekshirilishi va qaysi qoidalarga amal qilinishi aytilgan. Ishni boshlashdan oldin to'liq o'qing.

## 1. Manbalar (avval shularni o'qing)

| Fayl | Nima uchun |
|---|---|
| `docs/maket/alipos_maket.html` | Egasi tasdiqlagan maket. Brauzerda oching — hamma ekran shunga o'xshashi kerak. |
| `docs/ALIPOS_DIZAYN_MALUMOTNOMA.md` | AliPos (AliPoster) ko'rinishi va oqimi: ranglar, kartalar, pastki tugmalar, oynalar. |
| `docs/ALIPOS_REJA.md` | Qismlar (S1–S11, O1–O14) va har birida nima qilingani. Oxirida «Yangi dizayn hamma qurilmada». |
| `docs/brand/` | JavaPos logotipi. AliPos logotipi, nomi va fayllari hech qachon ko'chirilmaydi. |
| `frontend/src/pages/waiter/alipos/alipos.css` | Yangi dizayn tokenlari: `--ap-bg --ap-card --ap-tx --ap-mu --ap-ac --ap-soft --ap-ln`, kun/tun, 3 rang. |
| `frontend/src/pages/waiter/till/till.css` | Kassa va yangi chap ustun (`.staff-rail`) uslublari. |
| `frontend/src/staffLight.css` | Eski ekranlarni yorug' qiluvchi qatlam (pastda batafsil). |

## 2. Egasining qarorlari (o'zgartirilmaydi)

- Xodimlar tomoni **JavaPos** nomi va logotipi bilan. Mijoz tomoni (QR menyu, landing) Dunyo Choyxonasi nomi va ko'rinishida qoladi.
- 3 ta rang: binafsha (standart), yashil, ko'k. Kun/tun rejimi bitta: bir joyda bossangiz hamma ekran almashadi.
- **Yangi dizayn hamma qurilmada standart.** Eski dizayn faqat zaxira: `?till=classic`, `?design=classic`.
- **Yuqori qora panel yo'q.** Admin va kassirda bo'limlar chap ustunda (`StaffRail`): Buyurtma olish, Hisobotlar,
  Boshqaruv. «Stollar va QR» Boshqaruv ichida (Menyu va Xodimlar orasida) — egasi qarori, 2026-12-06. Kassa ochiq bo'lsa Smena va Chaqiruvlar shu ustunning ostiga qo'shiladi;
  «Stollar / С собой / Доставка» esa kassa ekranining tepasida bitta tab qatori (`TillModeTabs`) — egasi ustunda
  ishlatishni noqulay dedi (2026-12-06). Pastda: aloqa, yangilash, tungi rejim, rang, til, chiqish, profil.
- **Hisobotlarning hammasida** «Smenalar bo'yicha / Davr bo'yicha» va smena ro'yxati bo'lsin («Yakuniy hisobot» kabi).
- PIN bilan kirish yo'q. To'lov oynasi (`.dunyo-checkout`, CheckoutModal) faqat rangda yorug' rejimga ergashadi; mantiqi o'zgarmaydi.
- Ofitsiant tili rus tilida qolgan joylar (На кухню, Пречек, С собой, Доставка) AliPos'dagi kabi qoladi.

- Stol ichida (kassada stol ochilganda) avvalgi klassik buyurtma ekrani (`classic/OrderPanel.jsx`, `MenuPanel.jsx`) yorug' va tun rejimda.
  Undan keyin qo'shilgan qismlar olib tashlandi — egasi qarori, 2026-12-06: mehmonlarga bo'lish (tablar, «+», qatordagi mehmon),
  «Olib ketish» tugmalari (menyuda va qatorda), «Yangi buyurtma» tugmasi, «boshqa stolga / alohida hisob» qatori va buyurtma
  tanlagichi (`order-picker`). Ko'chirish, izoh, chek tugmalari joyida. Taom qatori ixcham: narx, «Miqdor», vaqt va holat
  bitta qatorda, `- / +` va o'chirish tugmalari 38 px. Stol ichida chap ustun yashiriladi (`html[data-staff-in-order]`),
  «←» stollarga qaytaradi. Sichqonchaning o'ng tugmasi menyusi o'chirilgan (`main.jsx`, matn maydonlaridan tashqari).
- Taomni bekor qilish (egasi qarori, 2026-12-06): admin'dan sabab so'ralmaydi; ofitsiant/kassir uchun sabab ham, izoh ham
  ixtiyoriy (server: `resolve_cancel_reason(..., dish=True)`; butun buyurtmani bekor qilishda sabab hali ham majburiy).
  Bekor qilingan taom buyurtmada chizilgan holda «Bekor qilindi» bilan qoladi: `GET /orders/{id}/cancelled-items`.
- «Пречек» (to'q sariq karta, banner) faqat hisob haqiqatan qulflanganda (`precheck_locked`) ko'rinadi.
- To'lov oynasi ham endi yorug' rejimga ergashadi — egasi qarori, 2026-12-06 (avvalgi «o'zgartirilmaydi» qarori o'rniga).
  Faqat ranglar; to'lov mantiqi o'zgarmadi. `staffLight.css` oxirida.
- `staffLight.css`: oq yozuvni oq qoldiruvchi «rangli fon» ro'yxatidan oyna fonlari (`bg-black/70`, `/80`) va och
  tuslar (`bg-cyan-500/10` kabi) chiqarildi — oynalardagi oq yozuvlar oq fonda yo'qolib qolardi.
- «Stollar va QR» ekranida zonalar chap ustunda emas, stollar ustida bitta tugmalar qatori (`TablesTab.css` oxiri) — egasi qarori, 2026-12-06.

## 3. Bajarilgan ishlar

Commit qilinganlari (`304db36` gacha, ikkala branchda):
- D5: brauzer oynachalari (alert/confirm/prompt) o'rniga dastur ichidagi oynalar (`utils/appDialog.js`, `components/AppDialog.jsx`).
- Kassa, ofitsiant, hisobotlar, login — AliPos uslubidagi ekranlar (S1–S11, O1–O14).

**Hali commit qilinmagan** (ishchi papkada, 2026-12-06):
1. **Yangi dizayn standart** — `pages/waiter/waiterDesign.js` (standart `alipos`, kalitlar `_v2`), testlar yangilandi.
2. **Hisobotlarda smena tanlash** — `reports/alipos/reportParts.jsx` (`usePeriod`, `PeriodPicker`),
   `reportModel.js` (`pickShift`, `shiftRange`), `useReportsState.js` (`period`, `shift` umumiy holat),
   `FinalReport.jsx` va `TableReport.jsx` shu bilan ishlaydi. Jadval hisobotlarida smena = [ochilgan, yopilgan) vaqt
   oralig'i; ochiq smena «Yangilash» bosilgan paytdan bir daqiqa keyingacha. «Kassa smenalari» hisobotida sana qoldi
   (u smenalar ro'yxatining o'zi).
3. **Bitta kun/tun rejimi** — `pages/waiter/alipos/aliposMode.js`: umumiy store (`useSyncExternalStore`),
   `<html data-staff-mode="light|dark">` yoziladi; `ThemeContext.jsx` ilova ochilishida chaqiradi; `AppDialog` ham shunga ergashadi.
4. **Eski ekranlar yorug'** — `src/staffLight.css` (`main.jsx` da ulangan): yorug' rejimda `--jp-*` o'zgaruvchilar
   yorug' bo'ladi; qo'lda yozilgan qora Tailwind klasslari (`bg-slate-900`, `text-white`, `bg-black/30`, `border-slate-700`,
   och rangli `text-*-300` …) palitraga moslanadi; rangli fon ustidagi oq yozuv oq qoladi; `.dunyo-checkout` ichiga tegilmaydi.
   Muhim: «rangli fon» tanlovi `[class^="bg-x"], [class*=" bg-x"]` ko'rinishida — `selection:bg-…` kabi prefikslar mos kelmasin.
5. **Chap ustun** — `components/StaffRail.jsx` (yangi), `AdminDashboard.jsx` (`.staff-frame` ichida ustun + kontent),
   `App.jsx` (admin/kassirda eski `Navbar` yashirin), `AdminNavigation.jsx` (`sectionAllowed` eksport),
   `AliposTillView.jsx` (kassa tugmalari `#staff-rail-slot` ga portal), `TillRail.jsx` (`embedded` rejim, `TillModeTabs`),
   `till.css` (`.staff-frame`, `.staff-rail…`, telefonda pastki qator).

Tekshiruv: frontend testlari 227/227, build o'tadi. Brauzerda: kassa, chap ustun (keng va tor oyna),
«Boshqaruv → Menyu» yorug' rejimda o'qiladi.

## 4. Qolgan ishlar (tartib bilan)

| # | Ish | Qiyinlik | Taxminiy vaqt |
|---|---|---|---|
| A | Har bir xodim ekranini yorug' va tun rejimda, 1366×768 va telefonda ko'rib chiqish va tuzatish: Xodimlar, Restoran sozlamalari (eng ko'p qo'lda yozilgan rang), Dizayn va temalar, Stollar va QR (`TablesTab.css`), Hisobotlar → Boshqalar (Xulosa, Ofitsiantlar KPI, Cheklar arxivi, Taom bekor qilishlar, Qarzlar, eski To'lovlar), oynalar (StaffCredentials, ReceiptPrintChoice, ThermalReceiptModal, PrinterStatusPanel, ShiftCashCount, ReportOrders), Oshxona ekrani, Dasturchi paneli. O'z `.css` fayllaridagi qattiq hex ranglarni ham tekshiring (`grep -n "#[0-9a-f]\{3,6\}"`). | o'rta | 2–3 soat |
| B | Eski ekranlarni faqat ranglab qo'ymasdan, maketdagi ko'rinishga yaqinlashtirish: oq kartalar (radius 16–20), sarlavhalar, segment tugmalar, jadval ko'rinishi `apr-table` kabi; emoji o'rniga lucide ikonlar. Asosiy ekranlar: Boshqaruv bo'limlari va Stollar va QR. | qiyin | 3–5 soat |
| C | D4 — kassadagi buyurtma ekrani: qatorda kim qo'shgani (`added_by_name`) va vaqti (`item_time`), sarlavhada ofitsiant va vaqt o'qiladigan; qator tugmalari kamroq (qolganlari ⋯ ichida); pastki tugmalarda ikon bilan yozuv ham. | o'rta | 1–2 soat |
| D | D6 — menyu kategoriyalari ikonlari (kassa va ofitsiant menyusida). | oson | 0,5–1 soat |
| E | Chap ustun: 768 px balandlikda pastki tugmalar sig'ishi (kerak bo'lsa ixchamroq), tun rejimi, «Hisobot» ro'yxati ustun yonida to'g'ri turishi, eski `AdminPrimaryNavigation` va Navbar'dagi admin qismlarini olib tashlash. | oson | 0,5–1 soat |
| F | Hisobotlarda smena tanlashni brauzerda har bir hisobotda tekshirish (yopilgan smena, ochiq smena, Excel/PDF/chop etish bir xil davr bilan); `shiftRange`/`pickShift` uchun node testlari. | oson | 0,5–1 soat |
| G | Testlar: chap ustun, umumiy rejim store, `staffLight.css` mavjudligi; `docs/ALIPOS_REJA.md` ga yakuniy bo'lim. | oson | 0,5 soat |

Jami: taxminan **8–13 soat** sof ish. Faqat A, C–G (B'siz) — taxminan 5–7 soat.

## 5. Qanday tekshirish

- Frontend testlari: `cd frontend && node --test tests/*.test.mjs` (hammasi o'tishi shart).
- Build: `cd frontend && npm run build`.
- Brauzerda ko'rish faqat **shu kompyuterdagi alohida nusxa** bilan: loyiha nusxasi va alohida SQLite bazasi
  (vaqtinchalik papkada), `127.0.0.1` dagi port, `AUTO_SEED=false`, printer so'rovi o'chirilgan
  (`PRINTER_STATUS_POLL_SECONDS=0`), proksi orqali tashqariga chiqish yopilgan. Build qilingandan keyin
  `frontend/dist` ni o'sha nusxaga ko'chiring. Brauzer eski fayllarni service worker'dan berishi mumkin —
  tekshirishdan oldin service worker va cache'ni tozalang.
- Har ekranni ikki rejimda (yorug'/tun), 3 rangda (kamida binafsha), 1366×768 va 390×844 o'lchamda ko'ring.
  Yozuv va fon kontrasti o'qiladigan bo'lsin (WCAG AA, 4.5:1).

## 6. Qat'iy qoidalar

- Faqat lokal kompyuterda sinang. Ishlayotgan choyxona serveriga, jonli domenga, Cloudflare'ga, GitHub'ga
  yoki haqiqiy printerga sinov so'rovi yubormang. `RESTARON_ISHGA_TUSHIR.bat`, tunnel, `server_manager.py` ni
  ishga tushirmang; Windows'dagi «RestAron Server» vazifasiga tegmang.
- Parol, token, baza manzili va mijoz ma'lumoti hisobotga, logga, commitga chiqmasin.
- Commit va push faqat egasi ruxsat berganda. Push — bir xil commit ikkala branchga fast-forward:
  `codex/pos-reporting-integration` va `codex/audit-improvements-20261101`. Force push yo'q.
  `.claude/` va `.codex-attachments/` commitga kirmaydi.
- Og'ir yuklama testlari va uzun backend to'plamlarini so'ramasdan ishga tushirmang (egasi shu kompyuterda ishlaydi).
- Ishni kichik qismlarga bo'ling; har qism oxirida test + build + brauzerda ko'rish.
- Server, narx hisobi, oshxonaga yuborish, to'lov mantiqi o'zgarmaydi — bu ish faqat ko'rinish.
- Egasiga o'zbek tilida (lotin) yozing.
