# Ofitsiant paneli: tez tanlov, stol egaligi va menyudagi miqdorlar

| Qulaylik | Ishlatish |
|---|---|
| Tez tanlov | Taom rasmining yuqorisidagi yulduz bilan 8 tagacha taom belgilanadi. Kategoriya oynasida “Tez tanlov” paydo bo‘ladi. Har bir ofitsiantning tanlovi o‘z akkauntiga saqlanadi. |
| Jami va yuborilmagan son | Menyu pastidagi buyurtma tugmasida porsiyalar jami va oshxonaga hali yuborilmagan porsiyalar ko‘rinadi. |
| Mening stollarim | Barcha zallardagi shu ofitsiantga biriktirilgan stollar ko‘rinadi. |
| Bo‘sh stollar | Ochiq hisobi, band holati, broni, ta’mir holati yoki boshqa ofitsiantning amaldagi vaqtinchalik egaligi yo‘q stollar ko‘rinadi. |
| Menyuda + / − | Oddiy taom kartasida jami, yuborilgan va yangi miqdor ko‘rinadi. Minus faqat yangi porsiyani kamaytiradi. Tarozili taomlarda mavjud summa/og‘irlik oynasi ishlaydi. |
| Miqdor tugmalarini o‘chirish | Kategoriya oynasining pastidagi “Menyuda + / − tugmalari” belgisini olib tashlash mumkin. Bu sozlama ham shu akkauntga saqlanadi. |

## Bir stol — bir mas’ul ofitsiant

Stol ochilishidan avval serverda egalik olinadi. Bir vaqtda ikkita turli
ofitsiant akkaunti urinsa, bittasiga ruxsat berilib, ikkinchisiga 409 javob va
tushunarli xabar qaytadi. Boshqa ofitsiantga tegishli stol kartasi ochilmaydi.
Buyurtma yaratish, qo‘shish, miqdor, izoh, oshxonaga yuborish va stolni
ko‘chirish so‘rovlari ham serverda tekshiriladi.

Ochiq hisobning egaligi kompyuter/server restartidan keyin ham bazada saqlanadi.
Hisob yopilsa eski egalik belgisi keyingi mehmonga tatbiq etilmaydi. Hali hisob
ochilmagan stolni tanlab, orqaga chiqilsa vaqtinchalik egalik bo‘shatiladi.
Telefon yopilib qolsa, bo‘sh stolning bunday egaligi 120 soniyadan so‘ng tugaydi;
ochiq menyuda hisob hali yaratilmagan bo‘lsa 45 soniyada yangilanadi.

Admin/kassir: **Stollar va QR → stol tafsilotlari → Mas’ul ofitsiant →
Ofitsiantni saqlash**. O‘zgarish audit jurnaliga yoziladi. Egalik tekshiruvi
oldingi hisobning narxi, summalari va xizmat foizlarini qayta hisoblamaydi.
Cheklov xodim akkaunti bo‘yicha ishlaydi; har bir ofitsiant o‘z akkauntida kiradi.

## Tekshiruvlar

- Backendning to‘liq to‘plami: **308 passed**; frontend: **62 passed**.
- Bir stolga parallel kirish, boshqa ofitsiantning to‘g‘ridan-to‘g‘ri API
  orqali amallar yuborishi, qayta biriktirish, vaqt tugashi va yopilgan hisob
  egaligining bo‘shatilishi sinovdan o‘tdi.
  Endpoint qabul qiladigan `1.0` yoki boolean kabi ID ko‘rinishlari orqali
  cheklovni chetlab o‘tish ham alohida tekshirildi.
- Minus so‘rovida `unsent_only` server sharti ham bor. Ekran eskirib qolib,
  taom shu orada oshxonaga yuborilgan bo‘lsa, uning kamayishi rad etiladi.
- Chromium brauzerlari ikkita ofitsiant va admin bilan alohida sinov bazasidagi
  haqiqiy API orqali tekshirildi. Shaxsiy tez tanlov, miqdorlar, filtrlar,
  sozlamaning qayta ochilganda saqlanishi va adminning qayta biriktirish oynasi ishladi.
- Oldin yuborilgan 2 ta somsa ustiga yangi 1 ta qo‘shildi: kartada jami 3,
  yuborilgan 2, yangi 1 ko‘rindi. Tasdiqlashda yaratilgan oshxona chekida **1 ta**
  somsa borligi tekshirildi; saqlangan jami va yuborilgan miqdor keyin 3 bo‘ldi.
- 320, 360, 390, 430, 844 va 1440 px ekran kengliklari tekshirildi. Production
  build ham brauzer sinovidan o‘tdi. Haqiqiy printer worker’i bu sinovlarda
  o‘chirilgan; ishchi buyurtmalar test uchun o‘zgartirilmagan.
- Ishchi bazaning alohida nusxasida 5 yangi ustun migratsiyasi tekshirildi:
  yaxlitlik va tashqi kalitlar sog‘lom; texnik idempotency yozuvlaridan tashqari
  24 jadvalning barcha eski ustunlari va yozuvlari aynan saqlandi.

Ishchi zaxira va migratsiya dalillari `backups/waiter_workflow/`, brauzer
dalillari `scratch/waiter-workflow-qa-*/` ichida saqlanadi. Android/iOS qurilmasi
va haqiqiy qog‘oz chiqarish sinovi bu avtomatik tekshiruvlarga kirmaydi.
