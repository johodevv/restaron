# Joriy handoff

2026-11-17: foydalanuvchi qayta davom ettirishni so‘radi. Implementatsiya va topshirish paketi yakunlandi; batafsil holat docs/PARTNER_REPORTING_INVENTORY.md da. Branch codex/reporting-inventory; joriy commitni git log -1 dan oling.

62 maxsus Python testi, 98 frontend testi va build o‘tgan. Xizmatlar coverage 92%. To‘liq run: 660 passed, 1 failed, 1 skipped. Windows supervisor orphan-child testi oldindan mavjud va ochiq; uning fayllari o‘zgartirilmagan.

Checkout avtomatik sarfi faqat deliverables/inventory-checkout-integration.patch da. Ishchi POS owner fayli tahrirlanmagan; patch hali qo‘llanmagan. UI avtomatik sarf ulanmaganini ko‘rsatadi. Integratsiya API tranzaksiyasida xotirada sinovdan o‘tgan.

Foydalanuvchi qarorlari: hisob yopilganda sarf; bekor sarf asl miqdor/qiymatda qaytadi; o‘rtacha tannarx; admin boshlang‘ich qoldiq va tuzatishlarni yuritadi; kuryer oflayn, oldindan buyurtma hozir kerak emas.

Brauzer saved/managed origin policy bilan bloklangan. Bu ruxsat holati o‘zgargani tasdiqlanmaguncha aylanib o‘tilmaydi. Jonli domen/printerga tegmang; faqat partner_tools yordamchilari orqali ajratilgan localhost baza. Sinov login/parolini chiqarmang va Gitga yubormang. Keyingi ish owner integratsiyasi va ochiq cheklovlarni tekshirishdir.
