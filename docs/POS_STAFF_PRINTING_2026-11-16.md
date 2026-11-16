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
  Ochiq hisobi bor xodimni o‘chirishdan oldin hisobni kimga topshirish
  qoidasi hali kelishiladi; ochiq savdoni o‘chirib yuborish mumkin emas.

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

## Keyingi bosqichlar

2. Kartada naqd tez yopish, yakuniy chek bo‘yicha Ha/Yo‘q va joriy hisob printer tugmasi.
3. Kartadan ko‘chirish/qo‘shish; band stollarni o‘zaro atomar almashtirish.
4. Xodim login/paroli, tarixni saqlagan holda o‘chirish va loginni qayta ishlatish.
5. Printer vaqtlarini o‘lchash, uzatish va qayta urinish tekshiruvlari.
6. Sherik ishlari bilan integratsiya, 30 ofitsiant va umumiy regressiya.

Haqiqiy printer tezligi va qog‘oz chiqishi bu bosqichda tekshirilmagan.
Bu hujjat ishlab turgan server yangilangani yoki barcha bosqichlar tugaganini anglatmaydi.
