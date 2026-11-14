# Internetdan qaytish va qayta ulanish — 2026-11-02

## Aniqlangan holatlar

HTTP event fallback faqat ichki retry/deadline bilan qayta ulanardi.
`online`, `pageshow`, `visibilitychange` va “Qayta urinish” boshqaruvi faqat
WebSocket ulanishiga yetib borardi. Brauzer offline holatiga o‘tganda ochiq
HTTP oqimi darhol xato bermasa, sarlavha vaqtincha “Tizim faol” bo‘lib qolar edi.
Bu holat lokal Edge sinovida takrorlandi.

## Tuzatish

- WebSocket va HTTP oqimi offline hodisasida yopilib, timerlari bekor qilinadi;
  sarlavha nofaol holatga o‘tadi. Offline paytda focus yoki tugma yangi urinish boshlamaydi.
- Internet qaytishi va sahifa qayta ko‘rinishida HTTP oqimi ham yangilanadi.
- “Qayta urinish” ikkala transportga yetib boradi. Avtomatik resume va qo‘lda
  retry alohida throttlega ega: yaqindagi avtomatik urinish birinchi bosishni yutib yubormaydi.
- HTTP reader/controller generation bilan ajratildi. Eski readerning kechikkan
  finally yoki 401 javobi yangi oqimni to‘xtata yoki yangi sessiyani rad eta olmaydi.
- Yangi oqimning haqiqiy 401/403 javobi hanuz deny qiladi; disposaldan so‘ng
  timer yoki lifecycle hodisasi sessiyani qayta ochmaydi.

## Sinov va chegaralar

Frontend unit testlari: **87 passed**. Production build ajratilgan papkada yig‘ildi.
Oldingi kodda resume mavjud emasligi va offline sarlavhaning faol qolishi
alohida reproduksiyalarda qayd etilgan. Native socket pause/manual retry ham
test bilan tekshirildi. Haqiqiy zal Wi-Fi yoki fizik telefon uyqusi bilan tenglashtirilmaydi.

Brauzerning qo‘lda retry diagnostikasida bir xil matnli ikkita tugma bo‘lgani
va tugmaning bosishgacha DOMdan yo‘qolishi testni ajratishga xalaqit berdi.
Focus/online hodisalari testda alohida cheklab tekshirildi; tugma yo‘qolishining
aniq sababi o‘sha dastlabki urinishlarda o‘lchanmadi. Muvaffaqiyatsiz urinishlar saqlandi; ular passed
deb hisoblanmaydi. Yakuniy ajratilgan HTTP-fallback browser tekshiruvi o‘tdi:
18 soniya offlinedan so‘ng online 289 ms va qo‘lda retry 285 ms ichida ulanish
hamda o‘tkazib yuborilgan buyurtmalarni yangiladi. Manual holatda lifecycle
hodisalari va HTTP stream yo‘li vaqtincha cheklab ajratildi; tugma yangi
streamni 200 ms nazorat ichida boshlagani tekshirildi. Native WebSocket
online holatida 76 ms ichida ulanish va o‘tkazib yuborilgan hisob yangilandi.
Native manual browser izolyatsiyasi tugma yo‘qolishi sabab tasdiqlanmadi;
manual native transport unit testi va HTTP tugmasining browser testi o‘tdi.
Bu loopback vaqtlari, fizik telefon/Wi-Fi tezligi kafolati emas.

Backendga yangi o‘zgarish yo‘q: oxirgi regressiya 524 passed. Qo‘shimcha
30 ofitsiant ×10, maintenance har 15 soniyada ishlagan sintetik TCP sinovi:
300 paid buyurtma, 1 200 porsiya, 18 150 000 so‘m, 1 200 done job va arxiv;
integrity=ok, FK/HTTP/measurement/klient fon xatosi=0, navbat qoldig‘i=0.
Backup status current, oxirgi xato yo‘q. Ishchi sikllar 120,16 soniya,
navbatni yakunlash 22,255 soniya. Bu **24 soatlik smena emas**. Shu paytda
browser diagnostikasi ham ishlagan; tezlik acceptance isboti sifatida ishlatilmaydi.

Bu sinovlar haqiqiy savdo bazasiga test buyurtma yozmaydi, printer transporti
soxta. Ishchi serverga tarqatish yoki yangi kompyuterga o‘rnatish bajarilgani
ushbu natijalar bilan tasdiqlanmaydi. 30 foydalanuvchi uchun barcha p95≤2 s,
haqiqiy printer va uzoq smena qabul shartlari ochiq.

Dalillar: `scratch/20261102-http-resume-before.log`,
`scratch/20261102-http-manual-cooldown-before.log`,
`scratch/20261102-http-resume-after.log`, `scratch/20261102-http-build.log`,
`scratch/qa_test_http_recovery_before_20261102/result.json`,
`scratch/qa_test_http_recovery_retry_20261102/result.json`,
`scratch/qa_test_native_online_20261102/result.json`,
`scratch/qa_test_http_all_roles_20261102/browser_results.json`,
`scratch/acceptance_test_20261102_auth_backup300/results.json`.
