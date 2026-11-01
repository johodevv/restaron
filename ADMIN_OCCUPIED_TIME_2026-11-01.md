# Admin panelda stol bandligi davomiyligi

“Buyurtma olish” stol tanlash ekranida va “Stollar va QR” kartalarida bandlik
muddati `Band: 1 soat 25 daq` shaklida ko‘rinadi. Ekrandagi hisob har 30 soniyada
va sahifa qayta ko‘ringanda yangilanadi; buning uchun qo‘shimcha API so‘rovi yo‘q.

Boshlanish vaqtini API shu stoldagi eng eski ochiq hisobning `created_at`
maydonidan beradi. Stolning oxirgi tahrirlangan vaqti ishlatilmaydi. Yopilgan
hisoblar keyingi mehmonning vaqtiga qo‘shilmaydi. Hisobsiz faqat qo‘lda Band
qilingan stolda tarixiy boshlanish sanasi yo‘q: “Bandlik vaqti qayd etilmagan”
chiqadi. Bunda taxminiy vaqt ko‘rsatilmaydi. Schema migratsiyasi talab qilinmaydi.

Tekshiruvlar: 19 tegishli backend testi, 63 frontend testi, production build.
Chromium’da alohida baza va haqiqiy API bilan ikkala admin ekranida, desktop
va telefon o‘lchamida ko‘rinishi hamda 85 daqiqadan 86 daqiqaga sahifani qayta
yuklamasdan o‘tishi tekshirildi. Ishchi savdoda sinov buyurtmasi yaratilmagan.
