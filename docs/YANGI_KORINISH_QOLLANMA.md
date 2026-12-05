# JavaPos yangi ko'rinishi — xodimlar uchun qo'llanma

Qavsdagi «…» nomlar — dastur ruscha tanlanganda ko'rinadigan yozuvlar (AliPos'dagidek).

> Yangi ko'rinish choyxonadagi kompyuter yangilangandan keyin ishlaydi. Hozircha u har qurilmada alohida yoqiladi,
> eski ko'rinish standart bo'lib turadi.

## 1. Yoqish va o'chirish

Brauzerda dastur manzilining oxiriga quyidagilardan birini yozib, bir marta oching. Qurilma eslab qoladi.

| Kimga | Yoqish | Eski ko'rinishga qaytish |
|---|---|---|
| Ofitsiant (telefon) | `?design=alipos` | `?design=classic` |
| Admin va kassir (kassa va hisobotlar) | `?till=alipos` | `?till=classic` |

- Til: kirish oynasida yoki «Смена» ichida.
- Yorug' / tungi rejim: oy yoki quyosh belgisi.
- Dastur rangi (binafsha, yashil, ko'k): «Цвет программы» yoki yuqoridagi palitra tugmasi.

## 2. Ofitsiant (telefon)

### Stollar
- Yuqorida **Meniki «Мои» / Hammasi «Все» / Bo'shlar «Свободные»**, stol raqami bo'yicha qidirish.
- Mening stolim — dastur rangida, boshqa ofitsiantniki — och rangda, пречек chiqarilgani — to'q sariq.
- Bo'sh stol bosilsa menyu, band stol bosilsa hisob ochiladi.
- Qo'ng'iroq belgisi: **«Вызовы»** → «Принято», **«Готовые»** → «Подано».

### Taom qo'shish
1. Bo'limni tanlang yoki **«Найти блюдо»** dan qidiring. Yuqorida «Всё меню / Избранное / Блюда / Напитки».
2. Taom oynasida miqdor yoki summa, tez tugmalar 0,5 · 1 · 2 · 3 · 5.
3. Kerak bo'lsa tayyor izohlardan bir nechtasini bosing yoki **«Свой…»** bilan o'zingiz yozing.
4. Olib ketiladigan taom uchun **«С собой»** ni yoqing.
5. Tortiladigan taom (baliq, go'sht) avval qo'shiladi, keyin summa yoki og'irlik yoziladi.

### Buyurtma
- Mehmonlar: **«Все / Гость 1 / С собой / +»**. Tanlangan mehmonga yangi taom yoziladi.
- Yangi qatorda «− son +». Qatorni bossangiz: miqdor, narx yoki og'irlik, o'chirish yoki bekor qilish.
- **«На кухню»** — yangi taomlarni oshxonaga yuboradi.
- Oshxonaga ketgan taom bekor qilinsa, **sabab tanlanadi**; ba'zi sabablarda izoh majburiy. Oshxonaga bekor
  cheki **chiqmaydi** — oshpazga og'zaki ayting.
- **«Рассчитать»** — summalar va пречек. Пречекdan oldin hamma taom oshxonaga yuborilgan bo'lishi kerak.
  Пречек chiqqach hisob qulflanadi; bekor qilishni administrator yoki kassir qiladi. Hisobni ham ular yopadi.
- **«⋯»**: boshqa stolga ko'chirish yoki birlashtirish, mehmonni ko'chirish, stolga yangi buyurtma, izoh, пречек,
  begunokni qayta chiqarish.

> **Diqqat:** ekrandagi «Назад» yuborilmagan taom bo'lsa so'raydi. Telefonning o'z «orqaga» tugmasi esa savolsiz
> stollarga qaytaradi — taom hisobda qoladi, lekin **oshxonaga ketmaydi**.

### «Смена»
Menda ochiq summa va stollarim soni, server aloqasi, tungi rejim, «Столы списком», ovoz, til,
rang, profil va **«Выйти»**.

## 3. Admin va kassir: kassa

Chap panel: **«Столы», «С собой», «Доставка», «Смена», «Вызовы»**.

### «Столы»
- Zona tugmalari, filtrlar «Все / Открытые / Мои / Свободные», stol raqami bo'yicha qidirish.
- Band stol kartasidagi 4 tugma: bekor qilish (sabab bilan), hisob chekini chiqarish, ko'chirish / qo'shish /
  almashtirish, ✓ naqd to'landi deb yopish (avval summani ko'rsatib so'raydi).
- Stolda bir nechta hisob bo'lsa, stolni ochib kerakligini tanlang.
- Oshxonaga yuborilgan taomli hisobni kassir bekor qila olmaydi — administrator qiladi.

### Buyurtma ekrani
- Chapda taomlar mehmonlar bo'yicha. Qatorni tanlang: + −, miqdor yoki summa, izoh, «С собой», boshqa mehmonga,
  o'chirish. Oshxonaga ketgan taomda izoh va «С собой» o'zgarmaydi.
- O'ngda menyu: bo'lim → taom (bir bosishda 1 ta). **«Избранное»** — taom sozlamasida «🔥 Рекомендуем»
  belgisi qo'yilganlar.
- **«Ещё»**: oshxonaga izoh, mehmonlar soni, ofitsiantni almashtirish, olib ketish rejimi, mijoz ma'lumotlari.
- **«Скидка и действия»**:
  - skidka foizda yoki summada (kassir 10 % gacha, administrator cheklovsiz);
  - xizmat foizi;
  - oldindan to'lov — **faqat naqd**, stolda bitta hisob bo'lsa;
  - mehmonni yoki buyurtmani ko'chirish, stollarni ajratish, hisobni mehmonlarga bo'lish.
    Skidka yoki oldindan to'lov bo'lsa, ko'chirish va bo'lishdan oldin uni olib tashlang.
- Pastda: «Назад», «+ Гость», «Ещё», «На кухню», **«Оплатить»** — to'lov oynasi avvalgidek.
- Пречек: yuqoridagi printer tugmasi yoki jami hisob oynasidan; bekor qilish — «Отменить пречек».

## 4. Admin: hisobotlar

«Отчёты» bo'limida chapda ro'yxat (telefonda tanlash ro'yxati).
- **«Итоговый»**: «По сменам» yoki «По периоду», buyurtma turi, «Печатать». To'lovlar jadvalidagi **«Аванс»** —
  hisobning oldindan to'langan qismi; jadval ostida kassaga haqiqatan tushgan naqd (avans va qarz to'lovlari bilan).
- Qolgan hisobotlar: «От / До» → **«Сгенерировать»**; Excel, PDF, «Печатать».
- «Продукты по дням недели»: kategoriya, hafta kuni, vaqt oralig'i.
- «ABC/XYZ Анализ»: kategoriya, «Вариация» (kun yoki hafta), chegaralarni «Изменить».
- «Кассовые смены»: yopilgan smenada **«Пересчёт кассы»** bilan sanalgan naqd yoziladi (bir marta saqlanadi).
- Eski hisobot ekranlari ro'yxat oxiridagi **«Прочее»** ichida.
- **Smenani yopish (Z-hisobot)** hozircha eski ekranda: «Прочее» → «Список оплат (старый)» → «Подробный кассовый
  отчёт» → Z. To'lanmagan hisob bo'lsa smena yopilmaydi.

## 5. Admin: sozlamalar

«Управление» → «Настройки ресторана»:
- **«Причины отмены»** (Bekor qilish sabablari) — qo'shish, «Списание», «Комментарий обязателен».
- **«Готовые комментарии»** (Tayyor izohlar) — hamma taomga yoki bitta kategoriyaga. Matn oshxona chekiga aynan yozilganidek chiqadi.

## Hozircha yo'q
- Chekka alohida izoh yozish («Комментарий к чеку»).
- Karta yoki Click bilan oldindan to'lov.
- Tortiladigan taomga qo'shish paytida izoh berish (kassada keyin qator tugmasi bilan yoziladi).
