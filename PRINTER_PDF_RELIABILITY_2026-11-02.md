# Printer claim va PDF arxivi — 2026-11-02

Tuzatishlar GitHubga `fb33e3e` bilan yuborildi va manba serverda ishga
tushirildi. Lokal/domen readonly qabul tekshiruvi, jonli ulanish hamda savdo
va QR nazorat summalari mos. Joylash dalili: `LOCAL_RELEASE_2026-11-02.md`.

## Tekshirilgan o‘zgarishlar

| Qism | Oldingi reproduksiya | Tuzatish |
|---|---|---|
| Printer jobni egallash | Bitta normal chek sikli 6 cursor operatsiya ishlatgan | Order ID va restaurant ID mosligi UPDATE WHERE ichida tekshiriladi; sikl 5 operatsiya; printing commit printerga uzatishdan oldin bajariladi |
| Noto‘g‘ri printer job | Orphan va restoran mos kelmasligi alohida nazorat qilindi | Faqat invalid pending job uncertain bo‘ladi; boshqa workerning printing/done/paused/uncertain/cancelled holati o‘zgarmaydi |
| Birinchi PDF shriftlari | 8 parallel chaqiruvda ikki shrift 16 marta yuklangan; xato holatida 8 takroriy urinish | Faqat birinchi font registration lock ostida; normal 2 yuklash, xato 1 urinish. PDF renderingning o‘zi parallel qoladi |
| PDF faylni chop etish emas, arxivga yozish | To‘g‘ridan-to‘g‘ri final nomga yozishda chala PDF kuzatildi, mavjud final fayl vaqtincha buzildi | Ikki render pass saqlangan; yakuniy PDF xotirada tayyorlanib, shu diskdagi stagingga yoziladi, fsync va os.replace bilan e’lon qilinadi |
| PDF yozish/almashtirish xatosi | Avvalgi PDF saqlanishi bo‘yicha test yiqildi | fsync/replace xatosida avvalgi PDF o‘zgarmaydi, staging tozalanadi |
| Backup va staging | Receipts recovery bundle ichiga .receipt-*.pending tushgan | Faqat receipts_archive ichidagi boshqariladigan PDF staging nomlari snapshotdan chiqariladi; uploads ichidagi xuddi shu nomli foydalanuvchi fayli saqlanadi |

PDF nomlari va arxiv API kontrakti saqlangan. Jarayon qattiq to‘xtatilsa
e’lon qilinmagan staging fayli qolishi mumkin; u final PDF sifatida ko‘rinmaydi
va recovery bundle tarkibiga kirmaydi. Elektr uzilishi yoki fizik disk buzilishi
ushbu dasturiy testlar bilan tasdiqlanmagan.

## Sinovlar

- 20 competing claim bitta jobni bir marta uzatdi.
- Alohida DB ulanishi printer chaqirilishidan oldin printing commitni ko‘rdi;
  asl matn/printer/options saqlandi.
- Boshqa restoran orderi yoki orphan job transportga yetmadi.
- Legacy PDF yuklash, 3 oshxona jobi va 1 kassa jobi synthetic TCP readbackda
  yakunlandi: 49 500 so‘m, 4 done job, PDF 73 901 bayt.
- Edge 375/1440 px admin/kassir/ofitsiant 6 holati o‘tdi; HTTP/sahifa xatosi 0.
- Oxirgi 30×3 load: 90 paid, 360 porsiya, 5 445 000 so‘m, 360 done job/arxiv;
  integrity=ok, FK/HTTP/klient fon xatosi=0. 90 PDF header/EOF tekshirildi,
  qolgan staging fayli 0. Bu tekshiruv to‘liq PDF parser tekshiruvi emas.
- To‘liq Python regressiyasi: **540 passed**, 1 Starlette/httpx deprecation
  ogohlantirishi; yakuniy o‘zgarishlarning barchasi shu sinovga kirgan.

## Tezlik bo‘yicha ochiq holat

Cursor qatnovi kamaygani o‘lchandi. Lekin end-to-end tezlashish barqaror deb
tasdiqlanmadi: dastlabki claim variantida checkout p95 2268–3423 ms,
kontrolda 1523–2799 ms bo‘lgan. Shuning uchun qo‘shimcha cheklangan A/B
tekshiruv bajarildi: font fix ikkala tomonda, baseline claim Git d031246dan
faqat sintetik serverga o‘rnatilgan; ishchi server almashtirilmagan.

| A/B holati | Create p95 | Add p95 | Send p95 | POS p95 | Checkout p95 |
|---|---:|---:|---:|---:|---:|
| Eski claim + font fix | 1664–1891 | 1333–2014 | 1338–2608 | 1339–2244 | 2403–2905 |
| Yangi claim + font fix | 1491–1705 | 1077–1221 | 1173–1374 | 1068–1742 | 2704–3005 |
| Shu + atomic PDF (final) | 1724–2899 | 1111–1802 | 1161–1714 | 1402–1542 | 2532–2790 |

Raqamlar 3 takrordagi p95 oralig‘i, ms. Har variantda hisoblar mos.
Bu jadval barcha amallar tezlashganini ko‘rsatmaydi; checkout hanuz ≤2 s emas.
Yangi variantda bir cursor roundtrip kam; PDFda fsync qo‘shilishi saqlash
yaxlitligi uchun qilingan. A04 yopilmagan. PostgreSQLda alohida integratsion
sinov, haqiqiy printer va mo‘ljallangan kompyuterda yuklama hali qoladi.

Dalillar: `scratch/20261102-claim-before.log`, `scratch/20261102-claim-targeted.log`,
`scratch/20261102-fonts-before.log`, `scratch/20261102-fonts-claims-after.log`,
`scratch/20261102-pdf-atomic-before.log`, `scratch/20261102-pdf-atomic-after.log`,
`scratch/20261102-pdf-backup-before.log`, `scratch/20261102-pdf-backup-after.log`,
`scratch/20261102-claim-pdf-comparison.json`,
`scratch/20261102-claim-pdf-readback.json`, `scratch/20261102-claim-pdf-full.xml`.
