# RestAron: 2026-11-17 lokal tekshiruv va ishga tushirish holati

**Xulosa:** hisobot qulayliklari va aniqligi yaxshilandi, printer navbati sezilarli tezlashtirildi, lokal regressiya testlari o‘tdi. Haqiqiy oshxona printeri, choyxonadagi Windows 10 kompyuteri va Wi-Fi ushbu tekshiruvda mavjud bo‘lmadi. Shuning uchun «100% xatosiz» yoki shartsiz katta yuklamaga tayyor degan kafolat berilmaydi. Jonli domen va printerlarga so‘rov yuborilmadi.

## Nimalar o‘zgardi

- Hisobotlar: Xulosa → Ofitsiantlar KPI → Batafsil hisobotlar → Cheklar arxivi → Taom bekor qilishlar → Qarzlar. Bo‘limlar tepada turadi, ichki mazmun suriladi.
- Barcha bo‘limlarda bitta davr: bugun, 24 soat, 3/7 kun, hafta, oy yoki aniq sana-soat. Davr bo‘limlar o‘rtasida saqlanadi. Toshkent vaqti, boshlanish kiradi, tugash kirmaydi.
- Xulosada savdo, real tushum, naqd/karta/Click, qarz, chegirma, xizmat va o‘rtacha chek alohida. Oldingi davr bilan taqqoslash; nol/noma’lum asosga sun’iy foiz yozilmaydi. Ochiq hisoblar joriy holat sifatida alohida.
- Ko‘p sotilgan taomlar, miqdor va buyurtma soni; kategoriya, zona va chegirma hisobotlari; satrdan tarixiy buyurtmalarni ochish. Bunda printerga qayta yuborilmaydi.
- CSV/Excel/PDF yuklash va o‘zgarmas saqlangan nusxalar. Ichki katalog 22 tur, interfeysda 16 tur; foydalanuvchi talabiga ko‘ra ombor va ishlatilmaydigan yo‘nalishlar yashirilgan, ma’lumotlari o‘chirilmagan.
- Yopilgan Z-smenada bir marta kassa sanash, kutilgan pul va farq. Muallif, vaqt va audit bir tranzaksiyada saqlanadi. Takroriy sanoq rad etiladi.
- Yangi taom satrlarida kategoriya nomi tarixga yoziladi. Eski chekdagi yo‘q kategoriya bugungi menyudan taxmin qilinmaydi.
- Mijozdan yashirilgan kategoriya/taom eski ommaviy menyu endpointlari orqali ham ko‘rinmaydi. Xodimlar menyusi saqlanadi. QR menyuda hisob/savat/xodimlar tugmalari olib tashlangan.
- Stol nomi zona va raqam bilan; band/bo‘sh kartalar teng kvadrat, asosiy amallar 44px yoki kattaroq. Til tanlovi ixcham. Hisobotlar asosiy navigatsiyada Buyurtma olishdan keyin.
- Dastavka xizmat haqi bitta buyurtma/mijoz uchun alohida belgilanadi; olib ketishda xizmat foizi olinmaydi. Tarixiy tariflar saqlanadi, versiyasi eskirgan o‘zgarish rad etiladi.

## Tezlik va printerdagi tuzatishlar

SQLite yozuvlari baribir ketma-ket va mustahkam tranzaksiyalarda bajariladi. Qisqa printer claim/completion yozuvlariga cheklangan ustuvorlik berildi: ko‘pi bilan 4 ustuvor yozuvdan keyin navbatdagi POS yozuviga yo‘l beriladi. FIFO, atomik claim, uzilishdan tiklash, dublikatdan himoya va `synchronous=FULL` saqlanadi. Ichki ustuvorlikni HTTP sarlavhasi bilan yoqib bo‘lmaydi.

LAN printer holati uchun uchta ESC/POS DLE/EOT so‘rovi saqlangan. Har birining kutishi `LAN_PRINT_STATUS_TIMEOUT` orqali sozlanadi, standart 0,35 soniya; javob bermaydigan qurilmadagi avvalgi 3 × 1 soniyalik kutish qisqardi. Tarmoq sifati talab qilsa qiymatni oshirish mumkin. Qog‘oz, qopqoq va ma’lum printer xatolari tekshiruvi olib tashlanmadi. Javob yo‘qligi «printer tayyor» deb talqin qilinmaydi. Uzatish noaniq bo‘lsa ko‘r-ko‘rona qayta chop etilmaydi. TCP yuborish muvaffaqiyati qog‘oz chiqqanining isboti emas.

Pulli yopilgan buyurtmalar uchun restoran/to‘lov/yopilish vaqti bo‘yicha indeks qo‘shildi. Bir hisobot so‘rovi ichida qayta olinadigan tarixiy ma’lumotlar qayta ishlatiladi. Admin sahifasidagi ishlatilmay qolgan takroriy dashboard so‘rovi olib tashlandi.

## Tekshiruv dalillari

| Tekshiruv | Natija / dalil |
|---|---|
| Backend regressiyasi | 634 passed, 212,75 s; `scratch/final_backend_audit_20261117.log` |
| Frontend regressiyasi | 100 passed; `scratch/final_frontend_audit_20261117.log` |
| Windows/yangilash/avtostart/zaxira va yuklama vositalari | 85 passed, 65,87 s; `scratch/final_operational_audit_20261117.log` |
| Frontend build | Vite build muvaffaqiyatli; `scratch/launch_final_build.log` |
| Brauzer: hisobotlar | 1440px/390px: umumiy davr, olti bo‘lim, taqqoslash, drilldown, uch eksport, snapshot, qotirilgan navigatsiya; `scratch/final_reporting_browser.log` |
| Brauzer: kassa sanash | 1440px/390px: haqiqiy lokal API bilan bir marta saqlash, aniq farq; `scratch/final_cash_count_browser.log` |
| Brauzer: QR/admin | Kategoriya/taom ko‘rinishi, jonli yangilanish, tahrir, zona nomi, olib tashlangan tugmalar; `scratch/final_customer_menu_browser.log` |
| Brauzer: stol kartalari | 320/390/1024/1440/1920px: teng kvadrat, tugmalar va gorizontal sahifa sig‘ishi; `scratch/final_square_cards_browser.log` |

Backend test doirasi: login/rol/restoran chegaralari; xodim faol/no­faol/o‘chirish va tarix; bo‘sh stol bandligi; buyurtma qo‘shish/o‘zgartirish; tortiladigan taom; oshxonaga delta; tez yopish; stol ko‘chirish/birlashtirish/almashtirish; naqd/karta/qarz/avans; tarixiy summalar va davr chegaralari; printer FIFO/claim/replay/retry/noaniq uzatish; WebSocket/HTTP hodisalar; PDF atomikligi; zaxira/tiklash va qo‘shimcha migratsiyalar. Bu testlar butun kodning 100% qamrovini yoki barcha qurilmalarda tekshirilganini anglatmaydi.

## Yuklama: o‘lchangan natijalar

Vosita: `tools/acceptance_load.py`. Har bir foydalanuvchi alohida login va WebSocket bilan ishladi. Ilovaning haqiqiy startup, worker, DB, arxiv va hisob-kitob yo‘llari ishlatildi. Lokal printer taqlidi haqiqiy ESC/POS va TCP kodini qabul qildi; tashqi printerga trafik ketmadi. Har buyurtmada uch stansiya va yakuniy hisob — 4 chek.

Asosiy yakuniy dalil: `scratch/launch_test_20261117_final_network30/acceptance_summary.json`, yonida `results.json`, `print_lifecycle.json`, `client_loop_errors.json`. p95 — o‘lchovlarning 95 foizi shu vaqtgacha bajarilgan; eng yomon holat yoki kafolat emas.

| 30 parallel foydalanuvchi × 3 raund | Natija |
|---|---|
| Buyurtma | 90 ta yopilgan, hisob va naqd jami 5 445 000 so‘m bilan mos |
| Chek | 360 ta ish tugallangan, 360 ta TCP chek paketi qabul qilingan; dublikat/yo‘qolish aniqlanmadi |
| HTTP va mijoz event-loop xatosi | 0 |
| DB tekshiruvi | Integrity OK, foreign key xatosi yo‘q |
| Printer navbatida kutish | p95 **2,841 s**, maksimum 3,264 s |
| ESC/POS/TCP uzatish | p95 **16,697 ms**, maksimum 87,418 ms; fizik qog‘oz vaqti emas |
| Chek tugaganining DBga yozilishi | Enqueue → durable completion p95 2,863 s |
| Buyurtma yaratish API p95 | Raundlar: 1,489 / 1,360 / 0,910 s |
| Taom qo‘shish API p95 | 0,664 / 0,682 / 0,779 s |
| Oshxonaga yuborish API p95 | 1,513 / 1,473 / 1,254 s |
| Ekran o‘qishlari API p95 | 1,138 / 1,089 / 1,316 s |
| Hisobni yopish API p95 | **2,168 / 1,658 / 1,837 s** |

Ustuvorlik tuzatishidan oldingi alohida 30 × 3 raundda printer navbati p95 13,581 s edi (`scratch/launch_test_20261117_baseline30`). Yakuniy qiymat taxminan 79% past. Boshlang‘ich transport taqlid funksiyasi, yakuniy transport haqiqiy lokal TCP bo‘lgani sabab bu nazoratli apparat benchmarki emas; ikkala sinov ham fizik printersiz.

**2 soniyalik API qabul mezoni to‘liq o‘tmadi:** bir raundda hisob yopish p95 2,168 s bo‘ldi. 10 soniyalik printer navbati mezoni o‘tdi. Mezonlar natijaga qarab yumshatilmadi.

50 parallel foydalanuvchi × 2 raund zaxira sinovida 100 hisob va 400 chek to‘g‘ri yakunlandi, lekin checkout p95 2,903 / 4,287 s, navbat p95 6,204 s bo‘ldi (`scratch/launch_test_20261117_priority50`). Bu hajmga «doim 2 soniyadan tez» va’da berilmaydi. 100 parallel foydalanuvchi bu yakuniy versiyada o‘lchanmagan.

Ustuvorlikni 4 tadan 2 taga kamaytirish ham sinandi (`scratch/launch_test_20261117_balanced_network30`): navbat p95 5,017 s va checkout p95 2,405 / 2,451 / 2,225 s; yaxshilanmagani sabab bu o‘zgarish qaytarildi. Mashinada bo‘sh RAM ushbu raundlarda 634 MBgacha tushgan; apparat/OS ta’sirini alohida kafolatlash mumkin emas.

O‘lchov kompyuterida asosiy yuklama serveri taxminan 153 MB RSS ishlatdi, hostdagi bo‘sh RAM 855 MBgacha tushdi. Choyxona kompyuteri faqat Windows 10, 8 GB RAM deb ma’lum; protsessor, disk turi va Wi-Fi sifati tekshirilmagan. Shu kompyuterdagi natija ko‘chirilgan kompyuterga avtomatik teng deb olinmaydi.

## Ma’lumotni saqlab yangilash

1. Choyxonada ish tugagach amaldagi zaxira vositasi bilan **o‘sha kompyuterdagi** baza, sozlama va yuklangan fayllarning zaxirasini oling. Savdo davom etayotgan bazani bu kompyuterdagi `restaron.db` bilan almashtirmang.
2. Tekshirilgan yangi kod/build yangilanadi; `.env`, `backend/restaron.db`, uploads, cheklar va runtime kataloglari joyida saqlanadi. Yangi kategoriya/taomlar aynan o‘sha bazada qoladi.
3. Migratsiya yangi jadvallar, ustunlar va indeks qo‘shadi. Eski cheklar va hisoblar tozalanmaydi; arxiv Bugun filtri bilan ochiladi.
4. Xatoda kodni oldingi versiyaga qaytarish mumkin, qo‘shilgan tarix ustun/jadvallarini o‘chirmang. Yangi savdolardan keyin eski backupni ustiga tiklash yangi savdolarni yo‘qotishi mumkin; avtomatik tiklash qilmang.

Bu ishchi nusxa `codex/pos-reporting-integration`da. Choyxonadagi jonli kompyuter yangilanmadi. Avvalgi 2026-11-14 ZIP bu o‘zgarishlarni o‘z ichiga oladi deb hisoblanmaydi; eski bootstrap uning sozlangan Git branchidan yuklaydi. Jonli yangilash uchun chiqarilgan versiya/branch alohida aniq tekshirilishi kerak.

## Choyxonada qolgan amaliy tekshiruv

Ish boshlashdan oldin to‘lov olinmaydigan aniq belgilangan sinov bilan har bir oshxona, bar va kassa printerini tekshiring: mavjud printer nomi/IP, yangi kategoriya va taomlarning stansiyasi, kirill matni, miqdori va kesilishi. Har bir stansiyaga bittadan, keyin aralash buyurtmaga bitta sinov zarur. Qog‘oz/kabel uzilishi va tiklanganda navbat holatini ko‘ring; «natija noaniq» ishni qog‘oz tekshirmasdan qayta yubormang.

Keyin ikkita telefondan bir payt buyurtma oling, oshxonaga yuboring, bitta qo‘shimcha taom oling, naqd tez yoping va arxiv/hisobot jamini solishtiring. Sinov tugagach faqat sinov yozuvlarini tasdiqlangan tartib bilan ajrating, haqiqiy tarixni ommaviy tozalamang. Kompyuter uyquga ketmasin; ekran o‘chishi mumkin, tizim uyqusi serverni to‘xtatadi.

Elektr uzilishi, real Windows spooler/drayver, LAN printer firmware, haqiqiy Wi-Fi, real katta eski baza va boshqa kompyuter apparati ushbu lokal dalillar bilan to‘liq tasdiqlanmagan. Katta xizmatni boshlashdan oldin shu joydagi qisqa amaliy tekshiruv zarur.

## Yakuniy ish sifati bo‘yicha o‘zini tekshirish

Bu agent ishiga baho; ilovaning ishonchlilik foizi emas. O‘rtacha **3,8/5**.

| Mezoni | Baho | Dalil va cheklov |
|---|---|---|
| Aniqlik | 4/5 | Test/log va hisoblar bilan tasdiqlangan; fizik printer dalili yo‘q. Yaxshilash: joyidagi sinov. |
| To‘liqlik | 3/5 | Dasturdagi asosiy yo‘llar, uzilishlar va yuklama tekshirildi; qat’iy 2s API mezoni bir raundda o‘tmadi, real apparat tekshirilmagan. Yaxshilash: venue benchmark va printer E2E. |
| Tushunarlilik | 4/5 | Foydalanuvchi amallari va o‘lchovlar alohida yozildi; texnik loglar keng. Yaxshilash: ishga tushirishda shu qisqa amaliy ro‘yxatdan foydalanish. |
| Amalga tayyorlik | 4/5 | Lokal ko‘rish va regressiya dalillari bor; venue yangilash/sinov qolgan. Yaxshilash: aniq release identifikatori bilan joyiga chiqarish. |
| Ixchamlik | 4/5 | Yakuniy xabar qisqa, batafsil dalillar shu hujjatda; tekshiruv tarixi uzun. Yaxshilash: faqat kerakli dalilga havola berish. |

Ustuvor keyingi ishlar: (1) choyxona apparatida printer E2E; (2) shu apparatda 30 foydalanuvchi yuklamasini o‘lchash va 2s checkout maqsadini tekshirish; (3) zaxirali yangilash va real hisob jamini tekshirish. Foydalanuvchi «100% kafolat» olmaganini aniq ko‘rishi kerak; shu sabab cheklovlar yashirilmadi.
