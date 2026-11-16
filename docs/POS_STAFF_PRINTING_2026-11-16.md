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
- Kassir yakuniy chekni o‘z restorani doirasida chiqarishi mumkin; ofitsiant
  tez to‘lov va yakuniy arxiv chekini yubora olmaydi.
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

## Keyingi bosqichlar

3. Kartadan ko‘chirish/qo‘shish; band stollarni o‘zaro atomar almashtirish.
4. Xodim login/paroli, tarixni saqlagan holda o‘chirish va loginni qayta ishlatish.
5. Printer vaqtlarini o‘lchash, uzatish va qayta urinish tekshiruvlari.
6. Sherik ishlari bilan integratsiya, 30 ofitsiant va umumiy regressiya.

Haqiqiy printer tezligi va qog‘oz chiqishi bu bosqichda tekshirilmagan.
Bu hujjat ishlab turgan server yangilangani yoki barcha bosqichlar tugaganini anglatmaydi.
