# Ofitsiant stollari va admin bekor qilish nazorati

## Aniqlangan sabablar va o‘zgarishlar

| Muammo | Dalil va tuzatish |
|---|---|
| Bo‘sh stolga kirib chiqishda boshqa ofitsiant haqidagi ogohlantirish | `table_assignment_changed` hodisasidagi `assigned_waiter_id=null` ham boshqa ofitsiant deb talqin qilingan. Endi bo‘shatish va o‘z biriktirilishi ogohlantirmaydi; faqat ochiq ekrandagi haqiqiy boshqa egaga o‘tish ogohlantiradi. Bir hodisa uchun takroriy ogohlantirish cheklangan. |
| Buyurtmasiz stol “Stollarim”ga tushishi | Vaqtinchalik claim ham shaxsiy hisob deb sanalgan. Endi ochiq hisobli stollar sanaladi, vaqtinchalik kirish sanalmaydi. Server hodisasi claim tugash vaqtini ham uzatadi; chiqish javobi ro‘yxatga qo‘llanadi. |
| Stol sekin ochilishi | Claim va faol buyurtmani olish ikkita ketma-ket HTTP so‘rovi bo‘lgan. Yangi `/tables/{id}/open` bir tranzaksiyada ruxsatni tekshirib, mavjud buyurtma bilan stolni qaytaradi. Frontend ikkinchi ortiqcha GETni yubormaydi. Ro‘yxatga qaytganda avvalgi stolning hisobini fonda o‘qish ham to‘xtatiladi. |
| Boshqa ofitsiant stolini bosganda xabar chiqmasligi | Tugma disabled bo‘lgan. Endi bosilganda “Bu stolga kira olmaysiz. Mas’ul ofitsiant: Ali.” ko‘rinishida xabar chiqadi. Server ham to‘g‘ridan-to‘g‘ri kirishni 409 va egasining ismi bilan rad etadi. |
| Nofaol xodimlar ko‘rinishi | Xodimlar bo‘limi faqat faol akkauntlarni serverdan oladi. Nofaol bo‘lim va qayta faollashtirish tugmasi olib tashlandi. Bo‘shatilgan xodim kartasi darhol yo‘qoladi. Eski buyurtma, to‘lov va xodim bilan bog‘liq tarix bazada saqlanadi. |
| Yuborilgan taom o‘chirilishini admin ko‘rishi | Waiter tomonidan delete, delta yoki quantity bilan oshxonadagi miqdor kamaytirilganda audit yozuvi majburiy saqlanadi. Commitdan keyin faqat admin/developerga jonli xabar yuboriladi. “Boshqaruv → Taom bekor qilishlar”da ofitsiant, stol, taom, miqdor, buyurtma va vaqt saqlanadi. |

Tarix yozilmasa bekor qilish tranzaksiyasi qaytariladi. Admin aloqada bo‘lmasa
ham yozuv bazada qoladi. Oshxonaga yuborilmagan taom o‘chirilishi oshxona bekor
qilish xabarini yaratmaydi. API jurnalini waiter, chef, cashier ko‘ra olmaydi;
restoranlar o‘rtasida kirish ham tekshirilgan. Idempotent delta takrori ikkinchi
xabar yoki ikkinchi bekor qilish yaratmaydi.

## Sinovlar

- Backend to‘liq to‘plami: **331 passed**. Keyin qo‘shimcha ruxsat sinovi
  kiritilgan yangi modul qayta tekshirildi: **13 passed**.
- Frontend: **71 passed**.
- Tayyor production build Edge 390×844 va admin 1440×1000 oynalarida alohida
  QA baza orqali tekshirildi. Uch marta bo‘sh stolga kirib chiqish: noto‘g‘ri
  ogohlantirish va “Stollarim” oshishi yo‘q. Har ochishda bitta open so‘rovi,
  ikkinchi active-order GET yo‘q. Boshqa egaga kirish ism bilan bloklandi.
- Mobil buyurtmadan yuborilgan Somsa ×2 o‘chirildi: admin darhol jonli xabar
  oldi, jurnal sahifa qayta ochilganda ham saqlandi. Bo‘shatilgan xodim kartasi
  darhol va sahifa yangilangandan keyin ham ko‘rinmadi. Brauzer JS xatosi: 0.
- Audit xatosida buyurtma va printer navbati o‘zgarmasligi tekshirildi.
  Fizik printer ishlatilmagan; sinovlar ishchi bazaga yozilmagan.

Qog‘oz QR kodlari va ularning tokenlari o‘zgartirilmagan. Schema migratsiyasi
kerak emas: mavjud AuditLog va xodim faollik maydonlaridan foydalaniladi.
