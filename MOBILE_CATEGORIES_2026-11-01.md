# Telefon uchun kategoriya tanlash

Ofitsiantning buyurtma ekranidagi kategoriya kataklari telefonda taomlar uchun
joyni qisqartirardi. Endi tanlangan kategoriya bitta katta tugmada ko‘rinadi.
Bosilganda barcha kategoriyalar ikki ustunli oynada ochiladi; tanlash bilan
oyna yopilib, shu kategoriyadagi taomlar ko‘rinadi. Yon tomonga surish talab
qilinmaydi. Kompyuterda avvalgi kategoriya kataklari saqlangan.

- Kategoriya yozuvlari telefonda 12 px o‘rniga 16 px.
- Tanlash tugmasi kamida 48 px, ochilgan ro‘yxat tugmalari kamida 60 px.
- Uzun nomlar ochilgan ro‘yxatda keyingi qatorga o‘tadi. Balandligi kam
  ekranda ro‘yxatning o‘zi pastga suriladi.
- Qidiruv maydonining yozuvi telefonda 16 px. Qidiruvdan keyin kategoriya
  tanlansa qidiruv tozalanadi.
- Tanlangan kategoriya belgilangan. Yopish, Escape, fokusni qaytarish va
  ofitsiantning brauzer/telefon Orqaga navigatsiyasi tekshirilgan.
- Kategoriya tanlash serverga buyurtma o‘zgartirish so‘rovini yubormaydi.

## Tekshiruv

12 kategoriya va taomlar bilan Chromium’da haqiqiy frontend sinovdan o‘tkazildi.
API va WebSocket javoblari alohida sinov ma’lumotlari bilan almashtirildi;
ishchi buyurtmalar o‘zgartirilmadi va haqiqiy printer chaqirilmadi.

| Ekran (px) | Oldingi kategoriyalar balandligi | Yangi tugma | Taomlarga ochilgan joy |
|---|---:|---:|---:|
| 320 × 640 | 214 px | 48 px | 166 px |
| 360 × 740 | 188 px | 48 px | 140 px |
| 390 × 844 | 188 px | 48 px | 140 px |
| 430 × 932 | 188 px | 48 px | 140 px |
| 844 × 390 | 140 px | 48 px | 92 px |

1440 × 900 ekranda kompyuter kategoriyalari ham tekshirildi. Kategoriyani
tanlash, eng oxirgi kategoriyaga kirish, qidirish, kategoriya orqali qidiruvni
tozalash, Orqaga/Escape, taom qo‘shish va buyurtma oynasiga o‘tish ishladi.
Sahifa bo‘yicha ortiqcha gorizontal surilish yoki JavaScript xatosi aniqlanmadi.
Development versiya va yig‘ilgan production build bir xil sinovlardan o‘tdi.
Frontendning mavjud 58 ta mantiq testi ham o‘tdi.

Sinov rasmlari va natijalari mahalliy `scratch/mobile_categories_20261101/`
ichida saqlangan. Haqiqiy Android/iOS qurilmasida qo‘l bilan ishlatish sinovi
o‘tkazilmagan.
