# Choyxonada o‘rnatilgan dasturni yangilash

Bu kichik ZIP mavjud RestAron dasturini yangilash uchun yordamchi fayllarni beradi. Ishchi taomlar, rasmlar, buyurtmalar va xodimlar choyxona kompyuterida saqlanadi. Dastur tuzatishlari GitHub’dan olinadi. 7-noyabrda tayyorlangan o‘rnatmadagi tarmoq nomi `codex/audit-improvements-20261101`, unga bog‘langan GitHub tarmog‘i `origin/codex/audit-improvements-20261101`.

## 1. Server ishlayotgan paytda tekshirish

1. Shu ZIP ichidagilarni eski RestAron papkasiga chiqaring. `RESTARON_YANGILASH.bat` eski BAT yoniga, yordamchilari o‘sha loyihaning `tools` papkasiga tushadi. Windows shu nomli yangilash fayllarini almashtirishni so‘rasa, tasdiqlang.
2. Shu papkadan Windows **cmd** oynasini oching va quyidagilarni bajaring.

```bat
RESTARON_YANGILASH.bat --check
git rev-parse --abbrev-ref --symbolic-full-name @{upstream}
```

Avval `TEKSHIRUV OTDI` va yuqoridagi tarmoq nomlari chiqishi kerak. Boshqa tarmoq yoki xato chiqsa, natijani dasturchiga yuboring. Bu tekshiruv GitHub kirishini sinamaydi. Yangilash uchun shu kompyuterdan GitHub repozitoriysini o‘qish va Python hamda Node paketlarini yuklash imkoni kerak. Dasturchi tekshirilgan relizni aynan shu tarmoqqa joylaganini tasdiqlagach, keyingi bosqichga o‘ting.

## 2. Savdo yopilgach, choyxona ma’lumotlarini zaxiralash

Ofitsiantlar buyurtmalarini yakunlasin, kassir ochiq hisoblar va printer navbatini ko‘rib chiqsin. Oshxona, bar va kassa uchun tanlangan stansiyalarni hamda choyxonada qo‘shilgan bir nechta taomning nomi va narxini yozib oling. Shu paytdan tekshiruv tugaguncha menyu va savdo yozuvlariga yangi o‘zgarish kiritishni kutib turing.

O‘sha **cmd** oynasida to‘liq nusxa oling.

```bat
backend\.venv\Scripts\python.exe -X utf8 tools\preupdate_backup.py
```

`ZAXIRA TEKSHIRILDI` bilan birga kategoriya va taomlar soni hamda `backups\yangilashdan_oldin_...` papkasi chiqadi. Vosita amaldagi SQLite bazasini, taom rasmlarini, mavjud chek fayllarini, backend sozlamalarini, mavjud frontend va domen ulanishi sozlamalarini nusxalaydi. Baza yozuvlari va nusxadagi fayllar tekshiriladi. Xato chiqsa, yangilashni kutib turing. Mustaqil nusxa kerak bo‘lsa, butun natija papkasini tashqi diskka ko‘chiring. Bu papkada mijoz ma’lumotlari va maxfiy sozlamalar bor. Uni Telegram guruhiga yubormang.

## 3. Yangilash

1. Administrator huquqi bilan `RESTARON_YANGILASH.bat` ni oching. O‘rnatilgan dasturni yangilashda birinchi o‘rnatish, menyuni tozalash yoki buyurtmalarni o‘chirish BAT fayllarini ishlatmang.
2. Yangilagich choyxona bazasining nusxasida yangi versiyani sinaydi. Avvalgi kategoriya va taom yozuvlarini barcha mavjud ustunlari bo‘yicha solishtiradi. Narx, nom, kategoriya yoki stansiya o‘zgarib ketsa, yangilash ishchi server almashtirilishidan oldin to‘xtaydi. Sinov nusxasida printer xizmati o‘chiriladi.
3. `YANGILASH TUGADI` chiqqach, brauzerni `Ctrl+F5` bilan yangilang. Xato bo‘lsa `backups\updates\...\update.log` faylini mahalliy tekshiring. Dastur almashgandan keyin ishga tushmasa, vosita avvalgi kod, Python muhiti va sahifalarni qaytarishga urinadi. `Oldingi server tiklandi` xabari tiklanish tekshiruvi o‘tganini bildiradi. Jonli savdo bazasi eski nusxa bilan avtomatik almashtirilmaydi. Tiklanish tasdiqlanmasa, zaxira va jurnalni saqlab, savdoni qayta boshlashdan oldin dasturchiga murojaat qiling. Natija kodi 2 bo‘lsa, mahalliy server ishlagan, domen javobi tasdiqlanmagan.

## 4. Ertalab tekshirish

1. Admin panelda choyxonada qo‘shilgan taomlar, narxlar, suratlar, kategoriyalar va printer stansiyalarini yozib olgan ma’lumot bilan solishtiring. Somsa qaysi oshxonaga tegishliligini joyida belgilang.
2. Printer navbatida ushbu yangilanishdan oldin yuborishni kutgan cheklar qo‘lda tekshirish uchun to‘xtatiladi. Har birini buyurtma raqami bo‘yicha oshxona yoki bar bilan solishtiring. Haqiqatan tayyorlangan yoki chiqqanini tegishli amal bilan belgilang. Faqat yetib bormagani tekshirilgan chekni qayta yuboring. Barcha eski cheklarni birdan qayta jo‘natish takroriy taom tayyorlanishiga olib kelishi mumkin.
3. Cheklar arxivi Toshkent vaqti bilan «Bugun» holatida ochiladi. Avvalgi chekni ko‘rish uchun «Barcha kunlar»ni bosing yoki sanalar oralig‘ini belgilang.
4. Olib ketishga 0 so‘m xizmat haqi qo‘llanadi. Dastavka uchun «Restoran sozlamalari»da ustamasiz, foiz yoki har buyurtmaga qat’iy summani tanlang. Yangi o‘rnatilgan tarif keyingi buyurtmaga qo‘llanadi.
5. Savdo ochilishidan oldin joyida «SINOV» belgili chekni amaldagi oshxona va bar printerlariga bittadan yuborib, har birini kerakli joyda qog‘ozda ko‘ring. Xodimlar va KPI ro‘yxatini «Faol» va «Vaqtincha nofaol» filtrlari bilan tekshiring.
