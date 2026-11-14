# RestAron — boshqa Windows kompyuterga ko‘chirish

## Bir marta o‘rnatish

1. `RestAron_Windows.zip` faylini yangi kompyuterga nusxalang va arxivdan
   chiqaring. Ichidagi `RestAron` papkasini doimiy joyga, masalan `C:\RestAron`
   yoki `D:\RestAron`ga qo‘ying. BAT fayllarni ZIP ichidan ochmang.
2. Python **3.12 64-bit** va Node.js o‘rnating. Python o‘rnatishda
   **Add python.exe to PATH**ni belgilang. Birinchi o‘rnatishda internet kerak.
3. RestAron ichidagi **1_BIRINCHI_ORNATISH.bat**ni oching va tugashini kuting.
   U Python kutubxonalarini o‘rnatadi va saytni yig‘adi.
4. **2_SERVERNI_ORNATISH.bat**ni o‘ng tugma → **Run as administrator** orqali
   oching; Windows ruxsat oynasida **Ha / Yes**ni bosing.
5. `TAYYOR` xabarini tekshiring. Shu kompyuterda sayt:
   **http://localhost:8000/**. Brauzerda shu manzilni ochib kiring.

## Keyingi yoqilishlarda

| Holat | Natija |
|---|---|
| Windows yuklandi, foydalanuvchi hali kirmadi | Server SYSTEM vazifasi orqali fonda ishga tushadi |
| Foydalanuvchi ish stoliga kirdi | Sayt tayyor bo‘lishi bilan brauzer avtomatik ochiladi |
| Kompyuter o‘chirildi | Server va shu kompyuterdagi sayt to‘xtaydi |
| Kompyuter qayta yoqildi | Server yana avtomatik ishga tushadi |
| Internet uzildi | Shu kompyuterda localhost va to‘g‘ri sozlangan lokal Wi-Fi ishlashi mumkin; internet domeni internetga bog‘liq |

Qo‘shimcha 30 soniyalik kutish olib tashlangan. Windows yuklanishi, disk va
internet tayyorligi sabab mutlaqo 0 soniyada ochilish kafolatlanmaydi.
Brauzer faqat ish stoliga kirilgandan keyin ko‘rina oladi; server buning uchun
foydalanuvchining kirishini kutmaydi.

## Telefonlar va printerlar

- Internet orqali: **https://dunyochoyxona.uz**. Paketda mavjud tunnel sozlamasi
  saqlanadi. Eski va yangi serverni shu tunnel bilan bir vaqtda ishlatmang.
- Lokal Wi-Fi orqali: telefon va server bitta choyxona tarmog‘ida bo‘lsin.
  Admin paneldagi lokal IP manzilidan foydalaning. O‘z choyxonangiz Windows
  tarmog‘ini **Private** deb belgilang. O‘rnatuvchi 8000-portga faqat Private
  profil va LocalSubnet uchun ruxsat qoidasini yaratadi.
- USB printer drayverini yangi kompyuterga o‘rnating. LAN printer IP manzili
  to‘g‘riligini tekshiring. Printer nomlari boshqa bo‘lsa admin sozlamasida
  yangilang va haqiqiy printerda bitta sinov buyurtmasini chiqaring.

## Ma’lumot va zaxira

Paketda menyu, foydalanuvchilar, baza, rasmlar, chek arxivi va sozlamalar bor.
Ko‘chirish paketi manba bazadagi printer vazifalari holatini saqlaydi; ularni
o‘zidan-o‘zi bekor qilmaydi. Eski server to‘xtatilgandan keyin olingan yangi
nusxadan foydalaning. `printing` holatida qolgan vazifa yangi serverda
`uncertain` bo‘lib ko‘rsatiladi; mas’ul xodim chek chiqqanini tekshirishi kerak.

Zaxiralar RestAron ichida: `backend\zaxira` va `backups\transfer_initial`.
Paketdagi ishlatiladigan `.env` baza/rasmlar/cheklar va lokal backup yo‘llarini
yangi papkaga mos nisbiy yo‘llarga o‘giradi. Asl sozlamalar tekshirilgan
`backups\transfer_initial\settings` ichida saqlanadi. Parol kaliti saqlanadi.
Bu papkalarning o‘zi server diski buzilishidan himoya qilmaydi. Mustaqil disk
yoki tarmoq manzili mavjud bo‘lganda `BACKUP_EXTRA_DIR`ni sozlang; yangi
kompyuter shu manzilga yoza olishini va undan tiklashni tekshiring.
Backup manzili birinchi nusxada avtomatik yaratiladi. Nisbiy yo‘llar Windows
xizmatining ishchi papkasidan emas, `backend`dan hisoblanadi. Nusxa yoshi va
xatosi `/health` hamda vakolatli server monitoringida ko‘rinadi. Nusxa boshqa
fizik qurilmada ekanligi avtomatik tasdiqlanmaydi.
Paket maxfiy sozlamalarni ham saqlaydi; uni GitHub’ga yuklamang.
Oddiy ko‘chirish/o‘rnatish uchun Git shart emas; keyinchalik GitHub’dan
avtomatik yangilash uchun Git ham o‘rnatilgan bo‘lishi kerak.

Ishlatilayotgan yangi ma’lumotli papka ustiga eski paketni qayta ochmang.
Muammo bo‘lsa **RESTARON_TEKSHIRISH.bat**ni bajaring va undagi aniq xatoni
tekshiring. Xizmatni o‘chirish: **RESTARON_XIZMATNI_TOXTATISH.bat**.
