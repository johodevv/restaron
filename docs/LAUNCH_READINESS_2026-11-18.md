# RestAron lokal sinovi · 18-noyabr 2026

## 19-noyabr takroriy gavjumlik sinovi

Oxirgi kod bilan brauzer sinovi qaytarilganda tasdiqlash tugmasi ofitsiantda 17 ms va adminda 23 ms ichida javob berdi. Serverdan saqlangan buyurtma tasdig‘i mos ravishda 3,87 va 4,09 sekundda ko‘rindi. Har 31 stolga bittadan chek yetdi. 644 ta backend va 102 ta frontend testi o‘tdi.

Oshxonaga yuborishda har so‘rovga to‘g‘ri keladigan SQL amallari 18 tadan 16 taga tushdi. 90 so‘rov bo‘yicha SQLite bazasiga yozish navbatida o‘tgan vaqt ulushining medianasi 97,7% bo‘ldi.

30 ofitsiant ketma-ket uch sinovda bir paytda buyurtma yaratdi, taom qo‘shdi, uch stansiyaga yubordi va kassada hisob yopdi. Yangilangan kodda 90 buyurtmaning 360 cheki o‘z manziliga bittadan yetdi. Qabul qilingan baytlar arxiv bilan mos keldi. Tugmadan oxirgi stansiyaga uzatish vaqti p95 bo‘yicha 6,67 sekunddan 5,39 sekundga tushdi. Yangilangan variantda eng uzoq uzatish 7,86 sekund bo‘ldi. Shu kompyuterda ikki sekundlik talab barqaror bajarilmadi.

Brauzerda o'tkazilgan alohida sinovda bir ofitsiant va admin ekraniga qo‘shimcha 29 ofitsiant dasturiy mijoz orqali ulandi. Tugma 11–15 millisekundda javob bergan bo‘lsa ham, server tasdig‘i mos ravishda 17,13 va 18,13 sekundda ko‘rindi. Sinovdan so‘ng 554 MB bo‘sh tezkor xotira o‘lchandi. Alohida o‘lchovda admin hisobot xulosasini 0,63 sekundda ochdi. Printer aloqa sinovida uzilgan stansiyaga tegishli ikki chek kutib turdi, ishlayotgan stansiyaga chek yetdi va aloqa tiklangach ikkala kutgan chek navbat bilan uzatildi. Bular lokal sinov printerlarida olingan natijalar.

Oxirgi interfeys o‘zgarishidan keyin 30 ofitsiant va admin bir vaqtda yuborgan alohida sinovda keyingi stoldan taom tanlash ofitsiantda 1,12 sekundda, adminda 0,77 sekundda ochildi. Oldingi buyurtma boshqa stolga o‘tib ketmadi. Ayni hisob saqlanayotgan paytda uning davriy o‘qish so‘rovi qoldiriladi. Ofitsiant ochiq hisobli stoldan chiqayotganda egalikni bo‘shatish bo‘yicha ortiqcha yozuv ham yuborilmaydi.

Chek yozilishi arafasida va yozilgandan keyin sinov serveri alohida tajribalarda to‘xtatildi. Har birida server qayta ishga tushgach avvalgi so‘rov ayni kalit bilan takrorlandi. Har uch stansiya uchun bittadan chek qayd qilindi va yetkazildi.

## Ofitsiant va admin ekranlari

30 ofitsiant va bitta admin turli stollardan bir vaqtda oshxonaga buyurtma yubordi. Bitta ofitsiant va admin alohida Edge brauzer sessiyasida ishladi. Qolgan 29 ofitsiant o‘z akkaunti bilan API va WebSocket orqali ulandi. Quyidagi oraliqlar uchta takroriy o‘lchovning eng kichik va eng katta qiymatlarini ko‘rsatadi. Vaqt «Buyurtmani tasdiqlash» bosilganidan hisoblandi.

| Ekrandagi amal | Ofitsiant | Admin |
|---|---:|---:|
| Tugma yuborilayotganini ko‘rsatdi | 7–8 ms | 7 ms |
| Stollar ro‘yxatiga qaytdi | 129–210 ms | 157–228 ms |
| Keyingi stol menyusi taom tanlashga tayyor bo‘ldi | 462–667 ms | 360–453 ms |
| Birinchi stolda qolganida serverdan saqlangan buyurtma tasdig‘i keldi | 2,08–3,36 s | 2,18–3,24 s |

Har bir o‘tishda avvalgi stolning javobi yangi stolga taom qo‘shib yubormaganligi tekshirildi. Yuborishdan oldingi variantda birinchi stol tahrirga qaytishi ofitsiantda 4,16 s va adminda 4,41 s olgan edi. Yangi interfeys saqlangan buyurtmani server tasdig‘idan oladi. Shu amal uchun avval har ekrandan ikkita qo‘shimcha so‘rov ketardi.

Uchta oshxona/bar yo‘nalishi va kassa alohida TCP printer taqlidchilari bilan sinaldi. 30 ofitsiantli uchta sinovda 90 ta buyurtma yopildi. Jami 360 ta chek manzili va yuborilgan baytlar bo‘yicha arxivga mos keldi. Buyurtma yuborishdan uning oxirgi stansiyasiga uzatish tugaguncha p95 vaqt 2,54 s, eng uzoq vaqt 4,29 s bo‘ldi. Uchta sinovning ikkitasida buyurtma yaratish, taom qo‘shish, oshxonaga yuborish, ekran ma’lumotlarini olish va hisobni yopish bo‘yicha har bir amalning p95 vaqti ikki soniyadan kam edi. Qolgan sinovda oshxonaga yuborish 2,72 s, hisobni yopish 2,57 s chiqdi.

11 ofitsiant bilan uchta takroriy sinovda 33 ta buyurtmadan chiqqan 132 ta chek arxivga mos keldi. Har bir sinovda oshxonaga yuborishning p95 vaqti 0,63–0,79 sekund oralig‘ida bo‘ldi. Barcha 33 buyurtma bo‘yicha oxirgi oshxona yoki bar printeriga uzatish p95 vaqti 0,88 sekundni, eng uzoq uzatish 1,36 sekundni tashkil etdi.

30 ofitsiant va bitta admin ishlayotganda sinov printerining birinchi javobi ataylab 5 sekund ushlab turildi. Shu paytda keyingi stolda taom tanlash ofitsiantga 0,44 sekundda, adminga 0,28 sekundda ochildi. Barcha 31 stolga bittadan chek yetdi. Alohida sinovda admin buyurtmani yuborib hisobotga o‘tganda savdo xulosasi 0,48 sekundda ko‘rindi. Server buyurtmani saqlagach brauzerga javob yo‘lda uzilgan sinovda takroriy urinish ikkinchi chek yaratmadi. 644 ta backend testi va 102 ta frontend testi o‘tdi.

## Printer navbati tezlashtirilgandan keyingi natija

30 ofitsiant bir vaqtda ishlagan holat uch marta takrorlandi. Har bir variantda 90 ta buyurtma yopildi. Quyidagi vaqtlar 90 ta buyurtma bo‘yicha p95 qiymatlari.

| Amal | Avval | Yangi navbat |
|---|---:|---:|
| Ofitsiant oshxonaga yuborishni bosganidan buyurtmaning oxirgi oshxona yoki bar cheki lokal sinov printeriga uzatilguncha | 6,84 s | 3,92 s |
| Chek bazadagi navbatga yozilganidan printerga uzatish boshlanguncha (360 chek bo‘yicha) | 4,87 s | 0,19 s |
| Ofitsiant dasturi oshxonaga yuborish so‘roviga serverdan javob olishi | 1,81 s | 3,83 s |
| Hisobni yopish | 3,35 s | 2,65 s |

Eng uzoq oshxona uzatishi 7,27 soniyadan 5,50 soniyaga tushdi. 270 ta oshxona va bar cheki, 90 ta kassa cheki manzili va to‘liq ESC/POS baytlari bo‘yicha solishtirildi. Har bir chek o‘z manziliga bir martadan yetdi. Printer bir chekni uzatib bo‘lgach, dastur uning natijasini yozish bilan birga shu printerga kelgan keyingi chekni ham bazada band qiladi. Keyingi chek baza yozuvni tasdiqlagach yuboriladi.

100 ofitsiant bir vaqtda ishlagan alohida sinovda 100 buyurtmaning barcha 400 cheki to‘g‘ri manzilga bittadan yetdi. Oshxonaga yuborish tugmasidan oxirgi stansiyaga uzatishgacha p95 vaqt 17,32 soniya bo‘ldi. Sinov printerlaridan biri uzilganda boshqa stansiyaga xizmat davom etdi. Aloqa tiklangach kutgan ikkita chek o‘z navbatida yetkazildi.

Yakuniy kodda 643 ta backend, 102 ta frontend va 85 ta loyiha testi o‘tdi. Ikki ofitsiant alohida brauzer sessiyalaridan buyurtma yubordi. Oshxonaga yuborish va hisob yopish yozuvlari bazada tasdiqlanishidan oldin ham, keyin ham server majburan to‘xtatildi. Qayta ishga tushgach ayni so‘rov takrorlanganda chek va to‘lov bittadan qayd qilindi.

Server va to‘rtta printer taqlidchisi bitta kompyuterda ishladi. Choyxonadagi Wi-Fi, Windows 10 serveri va chek qog‘ozdan chiqish vaqtini joyida tekshirish kerak.

## Oldingi sinov natijalari

Choyxonada kutiladigan eng yuqori yuklama 11–30 ofitsiant. 30 ofitsiantli uchta takroriy sinovda 90 buyurtma yopildi. Uchta oshxona/bar cheki va bitta kassa cheki hisobidan jami 360 chek kutilgan manzilga yetdi. Taomlar, porsiyalar, to‘lovlar, arxiv yozuvlari va qabul qilingan printer ma’lumotlari solishtirildi. Alohida 30 ofitsiantli sinovda oshxonaga yuborish so‘rovi boshlanganidan oxirgi stansiyaga uzatish tugaguncha p95 vaqt 6,02 soniya, eng uzoq vaqt 6,17 soniya bo‘ldi.

## Yuklama va tezlik

Sinov Windows 11 Pro, Core i3-1305U va 8 GB xotirali kompyuterda bajarildi. Har bir ofitsiant alohida hisob va ulanishdan foydalandi. Ular buyurtma yaratdi, taom qo‘shdi, oshxonaga yubordi va stol holatini o‘qidi. Hisoblar kassa orqali yopildi. Server va to‘rtta ESC/POS printer taqlidchisi shu kompyuterda ishladi. Quyidagi vaqtlar yakuniy 10–100 ofitsiantli sinovning p95 natijalari bo‘lib, o‘lchovlarning taxminan 95 foizi shu muddat ichida tugadi.

| Bir vaqtdagi ofitsiant | Zakaz yaratish | Oshxonaga yuborish so‘roviga javob | Oshxona cheki navbatga yozilishidan uzatish tugaguncha | Hisobni yopish |
|---:|---:|---:|---:|---:|
| 10 | 0,93 s | 1,13 s | 1,08 s | 1,21 s |
| 30 | 2,73 s | 3,30 s | 5,60 s | 3,31 s |
| 60 | 3,67 s | 4,54 s | 9,65 s | 5,89 s |
| 100 | 7,93 s | 10,06 s | 18,08 s | 11,16 s |

Bu to‘rtta bosqichda 200 buyurtma, 800 porsiya, 600 oshxona/bar cheki va 200 kassa cheki tekshirildi. Barcha 200 kassa PDF fayli yaratildi. 12 100 000 so‘mlik sinov savdosi kassa yozuvlariga teng chiqdi. Uchta qo‘shimcha 30 ofitsiantli sinovda buyurtma yaratish p95 vaqti 2,08–2,73 soniya, hisob yopish 3,35–3,94 soniya bo‘ldi. Barcha amallarni ikki soniyada bajarish mezoni o‘tmadi.

## Uzilishlarda kuzatilgan natija

- Bir ofitsiantning oshxonaga yuborgan zakazi serverda saqlangach, javobi brauzerga yetmasdan ataylab uzildi. Brauzer ayni amal kaliti bilan avtomatik qayta urindi. Ikkinchi ofitsiant ham shu paytda ishladi. Bazada har stol uchun bittadan bajarilgan chek qoldi.
- 30 ofitsiantli uchta sinovdagi eng uzoq oshxonaga yuborish so‘rovi 2,79 soniya va hisob yopish so‘rovi 4,08 soniya bo‘ldi. Brauzer bunday takrorlash mumkin bo‘lgan amallarga 60 soniya kutish muddati beradi.
- Server oshxona yoki to‘lov yozuvi bazada tasdiqlanishidan oldin ham, keyin ham majburan to‘xtatildi. Qayta ishga tushgach bir xil so‘rov takrorlanganda chek va to‘lov bir martadan qayd qilindi.
- Bir printerga ulanish uzilganda boshqa printer chekni oldi. Aloqa tiklangach kutayotgan ikkita chek asl tartibda bir martadan yetib bordi.
- Printer chekni qabul qilganidan keyin natijani bazaga yozish buzilsa, vazifa ilgari «chop etilmoqda» holatida qolishi mumkin edi. Endi server uni tekshiruvga o‘tkazadi va chek matnini saqlaydi. Admin **Boshqaruv → Restoran sozlamalari → Printer va oshxona → Printer navbati** bo‘limida qog‘ozni tekshirib, **Qog‘ozda chiqdi** yoki **Qayta yuborish** amalini tanlaydi. Shu printer navbati qarordan keyin davom etadi.
- Yuklama davomida yaratilgan zaxira yangi lokal papkaga tiklandi. Tiklash vositasi fayllar va baza tarkibini zaxira ro‘yxati bilan solishtirdi.

## Tekshiruv qamrovi

641 ta backend, 102 ta frontend va 85 ta loyiha testi o‘tdi. Frontend yig‘ildi. Ikki alohida brauzer sessiyasida ikki ofitsiant turli stollarga bir vaqtda buyurtma yubordi. Ikkala chek ham tegishli stol va ofitsiantga bog‘landi. Kirish oynasi, tillar, hisobotlar, qarzlar va xodim oynasi ham brauzerda tekshirildi.

Band stollar ro‘yxati va printer tasdig‘i uchun bazadan o‘qiladigan ma’lumot qisqartirildi. Kassa PDF faylini saqlashda vaqtinchalik nusxani to‘liq tayyorlash bekor qilindi. Bir xil namunadagi 24 ta juft o‘lchovda o‘rtadagi protsessor vaqti 78 ms dan 47 ms ga tushdi. PDF mazmuni va fayl baytlari bir xil chiqdi.

## Ertangi joyidagi tekshiruv

Ochilishdan oldin ikki ofitsiant ikki telefondan ikkita test stoliga buyurtma bersin. Har bir oshxona va barga tegishli taomni kiritsin. Stol nomi, taom va porsiyani qog‘oz bilan solishtirsin. Keyin bitta taom qo‘shib, qo‘shimcha chekda aynan shu taom chiqishini tekshirsin. Hisob yopilgach kassa cheki summasini arxiv va hisobot bilan solishtirsin. Haqiqiy printer, Windows 10 serveri va choyxona Wi-Fi tarmog‘idagi vaqt shu tekshiruvda o‘lchanadi.
