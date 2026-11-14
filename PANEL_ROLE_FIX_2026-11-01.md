# Buyurtma olish navigatsiyasi va ofitsiantga tegishli qulayliklar

Admin/kassir va ofitsiant umumiy buyurtma muharriridan foydalanadi. Shu sabab
ofitsiant uchun qo‘shilgan yulduzlar va menyudagi miqdor tugmalari adminda ham
chiqib qolgan edi. Endi bu qulayliklar faqat `waiter` rolida ko‘rinadi.
Admin/kassir shaxsiy tez tanlov sozlamalarini ortiqcha yuklamaydi.

“Buyurtma olish” birinchi ochilganda stol avtomatik tanlanmaydi. Avval band
stollar va zallar ko‘rinadi, stol tanlangach uning menyusi/hisobi ochiladi.
Adminning yuqoridagi “Buyurtma olish” tugmasini yana bosish yoki boshqa
bo‘limdan unga qaytish stol tanlash ekranini qayta ochadi. Kutilayotgan yozish
amallari mavjud bo‘lsa, muharrir navigatsiya amali bilan qayta yaratilmaydi.

Kassirda chaqiruvlarni o‘qish vakolati yo‘q; uning stollarni yuklash so‘rovi
endi shu cheklangan chaqiruv so‘rovi sabab to‘liq uzilmaydi. Backend vakolatlari
o‘zgartirilmagan.

Tekshiruv: 62 frontend mantiq testi, production build, alohida bazadagi
haqiqiy API bilan Chromium’da admin (1440 px), kassir (390 px) va ofitsiant
(390 px) tekshirildi. Admin/kassir avval stol tanlaydi, admin bo‘limdan qaytganda
ham shu ekran ochiladi, menyuda ofitsiant yulduzlari/miqdor tugmalari yo‘q;
ofitsiantda ular mavjud. Ishchi buyurtmalar bilan sinov amallari bajarilmadi.
