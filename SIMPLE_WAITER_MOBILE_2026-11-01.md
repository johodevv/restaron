# Telefonda soddalashtirilgan ofitsiant menyusi

Oldingi qulayliklar foydalanuvchi ko‘rsatmasiga muvofiq qisqartirildi:

- Yulduzcha, Tez tanlov kategoriyasi, taom kartalaridagi +/− va ularning
  sozlamasi olib tashlandi. Ular uchun frontend sozlama so‘rovi yubormaydi.
- Ofitsiant stol tanlash ekranida “Stollarim” tugmasi va mavjud zallar
  qoladi. Tugma telefonlarda ham ko‘rinadi; alohida Barcha/Bo‘sh filtrlar olindi.
- Taom kartasidagi “Tanlandi: N”, yuqoridagi Buyurtma (N) va pastki hisoblagich
  faqat hali oshxonaga yuborilmagan porsiyalarni sanaydi. Avval yuborilganlari
  hisoblagichda ko‘rsatilmaydi. Buyurtmaning haqiqiy jami va tarixi saqlanadi.
- Taom kartasini bosish avvalgidek bitta porsiya qo‘shadi. Miqdorni tahrirlash
  buyurtma oynasidagi mavjud boshqaruv orqali bajariladi.

Tekshiruv: 62 frontend testi va production build o‘tdi. Alohida bazadagi haqiqiy
API bilan Chromium’da 320/360/390/430/844 va 1440 px kengliklarda Stollarim
tekshirildi. Oldingi 2 ta somsa hisoblagichda 0; yana ikki bosishdan keyin 2;
oshxonaga yuborilgach 0; keyingi bosishda 1. Sahifa yangilanganda yuborilmagan
1 ta saqlanib qoldi. Development va production build bir xil sinovdan o‘tdi.
Ishchi savdoda sinov buyurtmasi va haqiqiy printer sinovi bajarilmadi.
