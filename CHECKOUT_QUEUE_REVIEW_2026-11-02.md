# To‘lov va printer navbati — 2026-11-02

Kod `258dd89` bilan GitHubga yuborildi va manba serverga qo‘llandi.
Lokal/domen readiness, readonly POS, HTTP/native WebSocket va savdo/QR
nazorat summalari o‘tdi. Tafsilot: `LOCAL_RELEASE_2026-11-02.md`.

## Tekshirilgan dasturiy o‘zgarishlar

| Qism | Oldingi holat | Natija |
|---|---|---|
| Printer worker rejalashtirishi | Har uyg‘onganda PrintJob matni/options/print_document ham yuklangan | Faqat id, printer_name, status, next_attempt_at o‘qiladi; katta snapshot faqat claimda olinadi |
| Normal printer sikli | 5 cursor operatsiya | 4 operatsiya; done faqat hozir ham printing bo‘lsa yoziladi |
| Kech transport javobi | Boshqa tiklash jarayoni uncertain qilgan job done/pendingga qaytgan | Success ham, failure ham o‘zgargan holatni ustidan yozmaydi; regressiya oldin ikki holatda yiqilgan |
| To‘lov konteksti | Restoran va sozlamaga 2 SELECT | Bitta outer join; sozlama yo‘qligida oldingi fallback saqlanadi |
| To‘lov javobi | FastAPI rekursiv Python encoding | Pydantic response_model; birinchi javob va idempotent replay barcha maydonlari solishtirildi |
| To‘lov yozuvlari | ReceiptArchive, AuditLog, PrintJob uch flush guruhida | Bitta guruh; order, to‘lov va replay bilan bitta tranzaksiyada |
| Guruhda xato | Xato ataylab kiritildi | To‘lov/arxiv/audit/customer job rollback; o‘sha kalit bilan qayta urinish o‘tdi |

Audit helperning boshqa chaqiruvlari avvalgidek darhol flush qiladi.
Faqat checkout o‘z yakuniy flush guruhini ishlatadi. Rol, restoran chegarasi,
summa va idempotency tekshiruvlari olib tashlanmagan. SQLite synchronous=FULL
va PDF fsync saqlangan.

## O‘lchov va chiqarilgan tajribalar

Profil natijasida katta kutish SQLite writer gate oldida ko‘rindi.
Profilning o‘zi sekinlashtiradi; uning vaqtlari qabul mezoni sifatida olinmadi.
Profilgacha oldingi yakuniy variantda ham create p95 1724–2899 ms va checkout
2532–2790 ms bo‘lgan. Demak ≤2 s oldin ham bajarilmagan.

ReportLabning rasmiy `rl_accel` qo‘shimchasi faqat sinov runtime’da sinaldi;
barqaror end-to-end yutuq bermadi va olib tashlandi. Requirements hamda
ishchi runtime o‘zgartirilmadi. Manba:
https://pypi.org/project/rl-accel/ va o‘rnatilgan ReportLab 5.1.0 metadata.
SQLite poolni 3 ga cheklash ham faqat sintetik jarayonda sinaldi, yaxshilamadi
va chiqariladigan kodga kiritilmadi. Foydalanuvchi ilovalari yopilmadi.
O‘lchovlar davomida mavjud xotira taxminan 0,8–1,0 GiB edi; bu yagona sabab
ekanini isbotlamaydi va kafolatli tezlashish deb talqin qilinmaydi.

Yuqoridagi tajribalar va final yuklama bir xil tezlik natijasi sifatida
qo‘shib hisoblanmaydi. Barcha savdo/yuklama tekshiruvlari alohida sintetik
bazada va soxta printer transportida bajariladi.

## Yakuniy tekshiruvlar

- To‘liq Python regressiyasi: **547 passed**, 1 Starlette/httpx deprecation.
- Sintetik TCP: 90 paid, 360 porsiya, 5 445 000 so‘m cash/revenue,
  360 done job va 360 arxiv mos; integrity=ok, FK/HTTP/measurement/
  klient fon xatosi=0. Checkout SQL count har so‘rovda 16 dan 15 ga tushdi.
- Qo‘shimcha haqiqiy HTTP readback: 49 500 so‘m to‘lov, 3 oshxona va 1 kassa
  jobi done; legacy PDF 73 901 bayt, header/EOF va media type to‘g‘ri.
- Edge 375/1440 px × admin/kassir/ofitsiant: 6 holat o‘tdi;
  sahifa/HTTP xatosi 0, arxiv faqat adminda.
- Frontend kodi o‘zgarmadi, production build fingerprint joriy manbaga mos;
  oldingi 87 frontend test natijasi yangi backend testi sifatida sanalmadi.
- Windows PowerShell mock tekshiruvi: SYSTEM startup definition, recovery,
  quoting, task ownership, shortcut readiness va LAN scope o‘tdi.

Yakuniy 30×3 tekshiruvning p95 vaqtlari, ms:

| Amal | Takrorlar oralig‘i |
|---|---:|
| Create | 2294–3494 |
| Add | 1953–2554 |
| Send | 1935–2871 |
| POS | 1901–2284 |
| Checkout | 3364–4255 |

Bu natija **≤2 s mezonidan o‘tmadi**. SQL qatnovi va flush kamaygani
end-to-end tezlashish sifatida e’lon qilinmaydi. Eski kodning ayni muhitdagi
qo‘shimcha nazorati ham 90 paid/360 job/arxiv va bir xil summalar bilan o‘tdi:
`fb33e3e` checkout p95 2880–4476 ms, create 3449–4521 ms. Yangi va eski
oraliqlar ustma-ust tushadi; barcha amallar barqaror tezlashgani yoki
sekinlashgani shu o‘lchovlardan isbotlanmaydi. Baseline backend Gitdan alohida
scratch katalogiga chiqarilgan va sinov subprocessiga yuklangan; ishlab
turgan serverga eski kod qayta o‘rnatilmagan. Baseline runnerning standart
application_sha256 fayli joriy manbani ko‘rsatadi; haqiqiy baseline fayllar
uchun alohida `baseline_application_sha256.json` dalili yozildi.
Ushbu raqamlar fizik printer,
Wi-Fi yoki mo‘ljallangan boshqa server kompyuteri o‘lchovi emas.

## Muhitga bog‘liq qolgan qabul shartlari

| Talab | Hozirgi holat |
|---|---|
| Haqiqiy printer | Foydalanuvchi ushbu bosqichda **hali ulanmagan** deb tasdiqladi; qog‘oz/stansiya/uzilish sinovi bajarilmagan |
| SYSTEM boot xizmatini o‘rnatish | Sessiya Administrator emas; task hali o‘rnatilmadi. PowerShell definition/shortcut/firewall mock sinovlari o‘tdi |
| Boshqa kompyuter | O‘rnatish oldin keyinga qoldirilgan; ushbu bosqichda ko‘chirilmagan |
| 24 soat aralash smena | Bajarildi deb belgilanmagan; readonly /health kuzatuvi aralash savdo sinovining o‘rnini bosmaydi |
| 30 parallel foydalanuvchi ≤2 s | Yakuniy yuklama natijasi bilan alohida qayd etiladi; oldingi mezon ochiq |

Windows boot xizmatining tayyor o‘rnatuvchisi:
`C:\RestAron\RESTARON_AVTO_SERVER.bat`. U Administrator huquqida SYSTEM
task va kerakli sozlamalarni o‘rnatadi; haqiqiy reboot tasdig‘i alohida kerak.

Dalillar: `scratch/20261102-printer-roundtrip-before.log`,
`scratch/20261102-printer-roundtrip-after.log`,
`scratch/20261102-checkout-serializer-before.log`,
`scratch/20261102-checkout-serializer-after.log`,
`scratch/20261102-checkout-flush-before.log`,
`scratch/20261102-checkout-atomic-after.log`,
`scratch/20261102-startup-definition-check.log`,
`scratch/20261102-queue-checkout-full.xml`,
`scratch/20261102-checkout-final-summary.json`,
`scratch/20261102-checkout-control-summary.json`,
`scratch/20261102-checkout-queue-readback.json`,
`scratch/qa_test_checkout_queue_browser_20261102/browser_results.json`.
