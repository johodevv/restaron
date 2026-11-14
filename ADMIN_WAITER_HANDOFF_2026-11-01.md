# Admin ochgan stolni ofitsiant davom ettirishi

Mavjud ishlash tekshirildi; dastur mantiqini o‘zgartirish talab qilinmadi.
Admin yoki kassir ochgan, hali ofitsiant biriktirilmagan stolni ofitsiant
ochishi va uning mavjud hisobiga qo‘shimcha taom kiritishi mumkin. Shunda
stol shu ofitsiantga biriktiriladi. Ikkinchi ofitsiantga kirish rad etiladi;
admin/kassirning hisobni ko‘rish va boshqarish huquqi saqlanadi.

Alohida test bazasida to‘rtta variant tekshirildi: admin/kassir yaratgan
hisobga avval claim orqali yoki to‘g‘ridan-to‘g‘ri buyurtma qo‘shish orqali
ofitsiant kirishi. Eski 2 ta taom saqlandi, yangi taom summasi qo‘shildi,
hisob IDsi o‘zgarmadi va shu stolda faqat bitta hisob qoldi. Ikkinchi
ofitsiantning claim so‘rovi 409 bilan rad etildi. Ushbu regressiyalar bilan
stol egaligi to‘plamidagi 21 ta test o‘tdi. Ishchi savdoda sinov qilinmadi.
