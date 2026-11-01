# RestAron — tuzatish va qabul sinovlari holati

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
