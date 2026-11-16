# POS, xodim va printer ishlari

Asos: `8714196`. Ish branchi: `codex/pos-staff-printing`.
Sherikning hisobot/ombor fayllari bu branchning vazifasiga kirmaydi.
Barcha sinovlar lokal, alohida sun’iy bazada; choyxona domeni ishlatilmaydi.

## Tasdiqlangan keyingi qarorlar

- Sariq X: bir bosishda naqd to‘langan deb hisob yopiladi. Keyin faqat
  «Chek chiqarilsinmi?» Ha/Yo‘q savoli chiqadi. Avval taklif qilingan
  sozlamadagi to‘lov turi o‘rniga foydalanuvchi aynan naqdni tanladi.
- Printer belgisi: joriy hisob, hisob yopilmaydi.
- Uchinchi belgi: ko‘chirish, qo‘shish yoki ikki band stolni almashtirish.
- Xodim akkaunti o‘chirilganda uning ismi eski chek/hisobotlarda saqlanadi.
  Ochiq hisobi bor xodimni o‘chirishdan oldin stollarini boshqa faol
  ofitsiantga topshirish majburiyligi foydalanuvchi tomonidan tasdiqlandi.

## 1-bosqich: stol kartalari — bajarildi

- Zona va stol raqami, mas’ul ofitsiant yoki hisobdagi xodim nomi.
- Hisob ochilgan sana/soat (Asia/Tashkent) va davomiylik.
- Ochiq hisob jami, avans bo‘lsa qolgan to‘lov.
- Vaqti qayd etilmagan qo‘lda band stolga uydirma sana/summa berilmaydi.
- To‘langan va bekor qilingan hisoblar qo‘shilmaydi.
- Mavjud ommaviy account so‘rovi qayta ishlatiladi: 30 stol uchun bitta
  account SELECT; kartalar uchun alohida bazaga borish yo‘q.
- Kartalarning davomiyligi bitta umumiy taymerdan yangilanadi.

API: mavjud `TableResponse`ga qo‘shimcha `open_bill_total`, `open_bill_due`,
`serving_waiter_names` maydonlari. `/tables` va `/pos/state` iste’mol qiladi.
Baza migratsiyasi yo‘q; GET ma’lumot yozmaydi. Eski mijozlar yangi maydonlarni
e’tiborsiz qoldira oladi. Qaytarish: shu bosqich commitini revert qilish;
ma’lumotlar bazasini qaytarish talab qilinmaydi.

Tekshiruv:

- `pytest backend/tests/test_pos_table_cards.py backend/tests/test_occupied_duration.py -q`: 6 passed.
- `node --test frontend/tests/*.test.mjs`: 91 passed.
- `vite build`: muvaffaqiyatli.
- Lokal TCP server 127.0.0.1:18090; alohida baza, haqiqiy printer uzatishlari bloklangan.
- Playwright/Edge: 1280×720 va 390×844, xodim/sana/summa, to‘lovdan keyin
  qayta ochishda eski taymer/summa yo‘qligi, JavaScript xatolari 0.
- Dalillar: `scratch/pos_cards_*` (lokal, GitHubga maxfiy sinov ma’lumotlari yuborilmaydi).

## 2-bosqich: kartadagi amallar — bajarildi

- Kartada sariq X, printer va ko‘chirish belgisi; bir-biriga ichma-ich button yo‘q.
- X: `cash`, `print_receipt=false`, kartadagi `expected_version` bilan checkout.
  Ikki bosish mahalliy qulf va saqlanadigan idempotency kaliti bilan himoyalangan.
- To‘lovdan keyin faqat Ha/Yo‘q oyna. Ha aynan `receipt_id` bilan saqlangan yakuniy
  chekni yuboradi; qayta hisoblab yangi chek/to‘lov yaratmaydi. Yo‘q yubormaydi.
- Printer xatosi to‘lovni bekor qilmaydi; shu chekni qayta urinish mumkin.
- Printer belgisi joriy hisobni chiqaradi, hisob ochiq qoladi.
- Kassir o‘zi yopgan buyurtmaning yakuniy chekini to‘lov oynasidan yuboradi.
  Arxiv bilan ishlash admin vakolatida. Ofitsiant tez to‘lovni amalga oshirmaydi.
- Sozlanmagan kassa printeri nomi taxmin qilinmaydi, aniq xato qaytariladi.
- Uchinchi belgi mavjud ko‘chirish/qo‘shish oynasiga ulanadi. O‘zaro almashtirish
  keyingi bosqich, hali bajarilgani aytilmaydi.

Tekshiruv: yangi 6 ta tez to‘lov testi + oldingi 6 ta karta/vaqt testi (12 passed);
47 ta mavjud checkout, audit, ruxsat, POS va chek sanasi regressiyasi;
91 ta frontend testi va production build. Lokal Edge/Playwright: ikki marta X,
naqd summa, joriy chek hisobni yopmasligi, Ha/Yo‘q, printer yo‘q holati va
sozlama tuzatilgach qayta yuborish; kompyuter/telefon o‘lchamlari, JS xatolari 0.
Qog‘oz chiqishi sinov qilinmagan — mahalliy worker/uzatish bloklangan.

API o‘zgarishlari qo‘shimcha `active_order_version` va checkout `receipt_id`.
Migratsiya yo‘q. Backend va frontend birga yangilanadi. Eski idempotency javobida
receipt_id bo‘lmasa UI chekni arxivdan chiqarishni aytadi. Qaytarish: bosqich
commitini revert qilish, baza qaytarilmaydi; saqlangan to‘lov/cheklar qoladi.

## 3-bosqich — stol hisoblarini ko‘chirish va almashtirish

- Bo‘sh stolga ko‘chirish, band stol hisobiga qo‘shish va ikkita band stolni almashtirish kartadan ochiladi.
- Almashtirish bitta tranzaksiyada bajariladi. Buyurtma, ofitsiant va avans birga ko‘chadi. Eski chek va to‘lov yozuvlari saqlanadi.
- Ko‘chirish va almashtirish eski chekni qayta yubormaydi. Keyingi qo‘shilgan taom cheki yangi stol nomi bilan chiqadi.
- Serverdagi bitta ochiq hisob indeksiga mos ishlashi tekshirildi. 23 ta yakuniy backend testi va 91 ta frontend testi o‘tdi. Lokal brauzerda uchala amal, telefon o‘lchamidagi dialog va saqlangan summalar tekshirildi.

## 4-bosqich — xodimning kirish ma’lumotlari va tarixi

- Admin loginni ko‘rishi, o‘zgartirishi va yangi parol belgilashi mumkin. Parolni ko‘rsatish tugmasi joriy formadagi yangi parolga tegishli.
- Vaqtincha nofaol qilish va bo‘shatish alohida amallar. Bo‘shatilgan ofitsiant, oshpaz yoki kassir akkaunti tasdiq bilan butunlay o‘chiriladi.
- Ochiq stollar boshqa faol ofitsiantga topshiriladi. Ochiq olib ketish yoki yetkazish hisoblari o‘chirishdan avval kassada yakunlanadi.
- Akkaunt o‘chirilganda buyurtmalar, avans, qarz harakati, smena va cheklar saqlanadi. Loginni qayta ishlatganda yangi xodimning ID raqami boshqacha bo‘ladi.
- Hamkor hisobotlari uchun orderdagi tarixiy ism `waiter_name_snapshot`, tarixiy ID `historical_waiter_id`. O‘chirilgan xodimning hisob yozuvi `staff_history`da saqlanadi. Joriy va eski IDlar kerak bo‘lsa `COALESCE(historical_waiter_id, waiter_id)` ishlatiladi.
- SQLite yangilanishi eski qarz va avans jadvallaridagi xodim bog‘lanishini bo‘sh qoldirishga ruxsat beradi. Sinovda jadval qatorlari, indekslar va tashqi kalitlar saqlandi. Choyxona kompyuterini yangilashdan avval baza zaxira nusxasi olinadi. O‘chirilgan akkauntni tiklash faqat o‘chirishdan oldingi zaxira orqali mumkin. PostgreSQL varianti uchun ish vaqtidagi sinov hali bajarilmagan.
- Lokal backend tekshiruvlari 20 va 38 testdan iborat to‘plamlarda o‘tdi. Frontendda 91 ta test va build o‘tdi. Eski sun’iy bazadan ko‘chirilgan lokal serverda brauzer orqali login, parol, bo‘shatish, o‘chirish va qayta login ishlatish tekshirildi.

## 5-bosqich — printer va yuklama o‘lchovi

Printer navbati, uzatish natijasi noma’lum bo‘lgan vazifalar, qayta chop etish,
saqlangan yo‘nalish va uzilishdan tiklanish bo‘yicha 53 ta test o‘tdi.

`955d921` kodi alohida SQLite bazasida, haqiqiy HTTP/WebSocket ulanishlari va
ishlayotgan printer navbati bilan sinovdan o‘tdi. Printer qurilmasi o‘rnida
lokal simulyator ishlatildi. 30 ta alohida ofitsiant uch davrda buyurtma oldi.

| O‘lchov | Natija |
|---|---|
| Buyurtma yaratish p95 | 3,24–3,81 soniya |
| Oshxonaga yuborish so‘rovi p95 | 2,43–2,57 soniya |
| To‘lov p95 | 3,69–3,94 soniya |
| Printer navbati p95, uzatish boshlanguncha | 40,37 soniya |
| Simulyatorga uzatish p95 | 5,39 millisoniya |
| Navbatdagi 360 vazifaning yakuni | Hammasi bajarildi, qoldiq 0 |
| Baza va pul yakuni | 90 ta to‘langan buyurtma, 5 445 000 so‘m naqd, 360 ta arxiv, 90 ta PDF |
| HTTP va klient hodisasi xatolari | 0 |

Tezlik mezonlari ochiq. 2 soniyalik API va 10 soniyalik printer navbati
maqsadlari bajarilmadi. Buyurtma yaratishning p95 yozuv navbati 3,27–3,69
soniya bo‘lgan dastlabki ikki davrda SQL ishlashining p95 vaqti 84–85 ms.
Shu sharoitda yozishni kutish va printer navbati asosiy o‘lchangan kechikishlar.
Printer transportining o‘zi simulyatsiya qilingan. Qog‘oz chiqish vaqti choyxona
qurilmasida o‘lchanadi.

Dalillar ish kompyuterida `scratch/pos_staff_final_tcp_test/` papkasida.
Tezlik uchun SQLite kafolatlari va chek navbatining takroriy chop etish
himoyasi saqlangan.

## Birlashtirish

Hisobot va ombor ishlari kelganda POS va xodimlar branchi bilan birlashtiriladi.
To‘lov va smena hisobotlaridagi tarixiy ism uchun `core/payment_reports.py`
va `services/shift_reports.py`da moslik o‘zgarishlari bor.
Yakuniy sinov uchun birlashtirilgan kod, yangilashga tayyor SQLite nusxasi va
choyxona printerlari kerak.

## Yakuniy lokal regressiya

- Python testlari to‘rtta alohida jarayonda to‘liq o‘tdi. Backendda
  197 + 142 + 222, loyiha vositalarida 85, jami 646 ta test.
- Frontendda 91 ta test, ishlab chiqarish buildi va lokal Edge sinovlari o‘tdi.
  Kassir cheki, stol amallari va xodim boshqaruvi ishga tushirilib tekshirildi.
- Dastlab topilgan chek ruxsati va xodim sessiyasi regressiyalari tuzatildi.
  Testlar orasida bekor qilingan sessiyalar ajratildi. Windows paketi testi
  ishlayotgan ornatma o‘rniga kerakli branchga ega sun’iy loyiha bilan tekshirildi.
- Lokal HTTP sharoitini tekshirish uchun brauzerda `crypto.randomUUID`
  mavjud bo‘lmagan holat simulyatsiya qilindi. To‘lov cheki va almashtirish o‘tdi.
