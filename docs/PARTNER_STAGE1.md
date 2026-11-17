# 1-bosqich: sana-soat filtrlari va hisobot interfeysi

## Qabul shartlari

- Oxirgi 24 soat/3 kun/7 kun: aynan 24/72/168 soat.
- Shu hafta dushanba 00:00 dan hozirgacha; shu oy 1-kun 00:00 dan hozirgacha.
- O‘tgan oy to‘liq kalendar oy. Ixtiyoriy oraliq soniyagacha.
- Asia/Tashkent, UTC ga aylantirish, [boshlanish,tugash). Dushanba/oy boshlanishida hali bo‘sh davr ham ishlaydi.
- Jadval, pagination va CSV bir xil muzlatilgan davrni oladi; filtr o‘zgarsa pagination boshidan.
- Yopilish vaqti yo‘q eski savdo yangi sana-soat hisobotiga taxmin bilan kiritilmaydi. Ogohlantirish va doira bo‘yicha son beriladi.
- API xatolari mavjud HTTPException detail formatida. Tenant/rol cheklovlari saqlanadi.

## O‘zgarishlar

Yangi backend/app/services/reporting_periods.py umumiy davr resolveri va PeriodPaymentsService ni beradi.
backend/app/core/payment_reports.py dagi mavjud jami/pagination/eksport xizmatlariga strict_closed opsiyasi qo‘shildi; eski endpointlar avvalgi moslik xatti-harakatini saqlaydi.
backend/app/routers/stats.py ichida ikkita yangi, mavjud stats routeriga ulangan endpoint bor:

- GET /api/v1/stats/payments-period-report
- GET /api/v1/stats/payments-period-export

Ikkalasiga restaurant_id, from_at/to_at RFC3339 (offset bilan) yoki preset=24h|3d|7d|this_week|this_month|last_month beriladi. Preset va aniq vaqt aralashtirilmaydi. Sana-soat davri 366 kundan oshmaydi. Xato 400 va {"detail":"..."}; FastAPI parametr validatsiyasi 422 detail formatida qoladi.
Filtrlar: waiter_id, search, waiter_search. Jadval: limit 1..200 va before_id. Eski /stats/payments-report va payments-export o‘zgartirilmagan.

Misol:

```text
/api/v1/stats/payments-period-report?restaurant_id=1&from_at=2026-11-15T19:00:00Z&to_at=2026-11-16T19:00:00Z
```

Natijada eski to‘lov hisoboti maydonlari va qo‘shimcha period qaytadi: from_at/to_at (UTC), timezone, bounds, missing_closed_at_count, warnings. Yo‘q vaqtli yozuvni biror davrga bog‘lab bo‘lmagani sabab missing count butun restoran yoki ofitsiant doirasi uchun; qidiruv/davrga tegishli deb ko‘rsatilmaydi.

PaymentsReportTab mavjud jadvalini qayta ishlatadi. reports/PeriodFilter.jsx — qayta ishlatiladigan boshqaruv; reports/periods.js — qurilma zonasidan mustaqil vaqt hisoblash va query. Davr qo‘llanganda sana-soatlar o‘zgarmas bo‘ladi; yangilangan joriy vaqt uchun presetni qayta bosish kerak. Bu eksport va sahifalar orasida davr siljimasligi uchun.

Yangi API hisobotni o‘qishda savdo ma’lumotini yozmaydi, printerga topshiriq yaratmaydi. Mavjud X/Z tugmalari meros interfeysda qolgan; sinovda bosilmadi.

## Umumiy fayllar va integratsiya

AdminDashboard.jsx, AdminNavigation.jsx, app/main.py, database.py va model eksportlari o‘zgartirilmadi. Mavjud AdminDashboard allaqachon PaymentsReportTab ni payments sahifasida chaqiradi, main esa stats routerini ulagan; yangi router/nav ulash talab qilinmaydi.

Alohida deliverables/stage1-integration.patch ixtiyoriy navigatsiya nomini “Kassa hisoboti”dan “Hisobotlar”ga o‘zgartirish taklifi, hozir qo‘llanmagan. git apply --check bilan tekshirildi. Egasi xohlasa asosiy patchdan keyin qo‘llaydi. Funksional ishlash bu nom o‘zgarishiga bog‘liq emas.

## Chegaralar

Bu bosqich to‘lov hisobotiga davr filtrlari va boshqa hisobotlarda qayta ishlatiladigan boshqaruvni beradi; 19 turdagi barcha hisobotlarni hisoblash keyingi bosqichlarda.
Ombor sarfi/tannarx/kuryer/oldindan buyurtma qoidalari yozilmadi, migratsiya kiritilmadi. POS qarorlari qabul qilindi: eski xodim ismi saqlanadi, ochiq stollar o‘chirishdan oldin topshiriladi, tez yopish naqd va keyin chek savoli. Ular POS egasi doirasida, bu bosqichda implementatsiya qilinmadi.

## Vizual tekshiruv

Foydalanuvchidan qayta ruxsat so‘raldi va “Ha, lokal tekshiruvga ruxsat” javobi olindi. Shunga qaramay brauzer lokal originni saved permission/managed policy bilan rad etdi. Aylanib o‘tilmadi. UI orqali login, qo‘lda bosish, ekran o‘lchamlari va E2E tasdiqlanmagan. JSX render testi va frontend build vizual tekshiruv o‘rnini bosmaydi.

## Yetkazish

ZIP baseline: c3445085f79223fb8d8c699093c9518295b89744, original source: 871419668c7cb7ddb9eb689ac2a1e0000c98dd69. Branch codex/reporting-inventory. Lokal parol, baza, loglar va virtual muhit Git/patchga kirmaydi. Test dalillari scratch/partner_local_test/stage1-*.log ichida. Remote push/deploy bajarilmagan.

## Tekshiruv dalillari

- RED: yangi Python va frontend testlari modul hali yo‘qligi sabab yiqildi; keyin implementatsiya qilindi. Qo‘shimcha aniq kalendar-boshlanish testi 2 failed berdi, resolver tuzatilgach o'tdi.
- Yakuniy davr/report regressiyalari: `python -m coverage run --source=app.services.reporting_periods -m pytest backend/tests/test_reporting_periods.py backend/tests/test_stage6_reports.py backend/tests/test_stage4_report_dates.py backend/tests/test_timeutil_stats_13.py -q` — **44 passed**, 85.44s.
- Yangi backend reporting_periods.py qator qamrovi **88%** (50 statement, 6 missed); bu butun backend qamrovi emas.
- `node --test frontend/tests/*.test.mjs` — **93 passed**, 0 failed.
- `node --test --experimental-test-coverage frontend/tests/reportPeriods.test.mjs` — periods.js qatorlari **100%**, branch **96.30%**; komponent yoki butun frontend qamrovi emas.
- `npm run build` — muvaffaqiyatli, Vite 1583 modul. JSX render testi barcha davr tugmalari va belgilangan sana-soat inputlarini tekshiradi; brauzer E2E bajarilmagan.
- `git diff --check` va integratsiya patchiga `git apply --check` — o'tdi. Umumiy fayllarning ZIP baselinega nisbatan diffi bo'sh.
- Lokal helper bilan server qayta ishga tushdi, startup complete va printer worker to‘xtatilgani tasdiqlandi. Jonli domen yoki fizik printer sinovi bajarilmadi.

- To‘liq `python -m pytest backend/tests tests -q`: **640 passed, 1 failed, 1 skipped**, 841.64s. Bu run ikkita aniq kalendar-boshlanish testi qo‘shilishidan oldin yig‘ilgan; yakuniy resolver va qo‘shimcha ikki holat yuqoridagi 44 testli yakuniy run bilan tekshirildi.
- Xato: `tests/test_windows_autostart.py::SupervisorTests::test_supervisor_crash_cleans_descendants_and_releases_lock` — `orphan child survived`. Alohida qayta tekshiruvda ham **1 failed**, 6.25s. Test, server_manager.py va tools/windows_autostart.py baselinega nisbatan o‘zgarmagan. Windows job object child jarayonni 5 soniyada yo‘q qilmagani kuzatildi; chuqur sababi bu bosqichda aniqlanmagan. Supervisor fayl egaligi/scope doirasidan tashqarida, o‘zgartirilmadi. Test o‘z finally blokida test childini tozalaydi. Butun loyiha testlari to‘liq yashil deb aytilmaydi.
