# Sessiya va POS ishlovini kamaytirish — 2026-11-02

## O‘zgarishlar

Foydalanuvchini yuklash va shu tokenning doimiy bekor qilinganligini o‘qish
bitta parametrli SQL SELECTga birlashtirildi. Bekor qilingan token tekshiruvi
har so‘rovda bazadan olinadi; xavfsizlik holati uchun cache qo‘shilmadi.
`session_is_valid`ning boshqa chaqiruvchilari (jumladan jonli ulanishlar)
oldingi mustaqil revocation tekshiruvidan foydalanishda davom etadi.

`/pos/state` uchun avvalgi TableResponse, OrderSummary, WaiterCallResponse
sxemalarini birlashtirgan javob modeli kiritildi. FastAPI rekursiv Python
jsonable_encoder yo‘li o‘rniga Pydantic serializeridan foydalanadi. Mavjud
to‘rtta endpoint bilan javobning barcha maydonlari solishtirilib tengligi tekshirildi.

## Tekshiruvlar

| Tekshiruv | Natija |
|---|---|
| Sessiya query budget, oldin | /auth/me 2 SELECT sabab yangi test yiqildi |
| Sessiya query budget, keyin | 1 SELECT; user va revocation har so‘rovda bazadan olinadi |
| Sessiya holati o‘zgarishi | Bazadagi revoke, auth_version, is_active, role va is_approved o‘zgarsa keyingi so‘rov rad etiladi; optional auth ham None qaytaradi |
| Bir userning ikki sessiyasi | Bir JTI bekor qilinishi boshqa valid JTIga ta’sir qilmaydi |
| Eski token va yo‘q user | JTIsiz signed token uchun user tekshiruvi saqlangan; topilmagan user 401 oladi |
| POS serializer regressiyasi | Oldin Python encoder chaqirilgan; keyin chaqirilmaydi; JSON mavjud endpointlar bilan teng |
| Sintetik serialization CPU nazorati | 100 stol, 1 faol hisob, 7×30 takror: oldingi median 5,809 ms; yangi 0,356 ms; JSON teng. Bu HTTP/Wi-Fi vaqti emas |

Serializer testi dastlab noto‘g‘ri taom maydon nomiga murojaat qilib yiqildi;
test haqiqiy `menu_item_name` maydoniga tuzatildi va keyin oldingi encoder
yo‘lini alohida qayta ko‘rsatdi. Bu test yozish xatosi dastur bugi sifatida
hisoblanmadi. POS query-budget eski -4 qatnov talabi ham auth alohida
endpointlarda yaxshilangani uchun -2ga yangilandi; javob va tenant tekshiruvi saqlandi.

## TCP yuklama natijalari

Bir xil lokal vosita, har variant 30 ofitsiant ×3, haqiqiy HTTP/login/WS,
alohida sintetik baza va soxta printer. p95 oralig‘i millisekundlarda:

| Variant | Create | Add | Send | POS | Checkout |
|---|---:|---:|---:|---:|---:|
| 24175b4 kontrol | 1840–2463 | 1116–1889 | 1139–2279 | 1601–1980 | 2224–3124 |
| Bir SELECTli auth | 1194–1885 | 853–1450 | 1305–1454 | 1595–2170 | 1715–2654 |
| Auth + typed POS | 1184–2540 | 1011–1665 | 1139–1657 | 1374–2010 | 2097–2624 |

Kontrolning birinchi takrori davomida kichik regressiya testi ham ishlagan;
keyingi variantlar alohida o‘lchangan. Shu sabab bu jadvaldan aniq foizli
end-to-end tezlashish yoki barcha amallar tezlashgan degan xulosa olinmaydi.
Har bir variantda 90 paid hisob, 360 porsiya, 5 445 000 so‘m, 360 done job,
360 arxiv mos; HTTP/FK/klient fon xatolari yo‘q. SQL qatnovi har asosiy
so‘rovda yana bittaga kamaygan. **Barcha API p95 ≤2 s mezoni hali bajarilmadi.**

## Chegaralar

Bu ish 30 ofitsiant uchun yakuniy tezlik yoki real qurilmadagi qabul tasdig‘i
emas. PostgreSQL serverida alohida integratsion sinov bajarilmagan. Ishchi
serverga qo‘llash va boshqa kompyuterga o‘rnatish ushbu sinovlarga kirmaydi.
To‘liq regressiya: **524 passed**, 1 Starlette/httpx deprecation ogohlantirishi.

Dalillar: `scratch/20261102-auth-before.log`, `scratch/20261102-auth-targeted.log`,
`scratch/20261102-pos-serialization-before.log`, `scratch/20261102-auth-pos-targeted.log`,
`scratch/20261102-pos-serialization-measured.json`,
`scratch/perf_test_20261102_auth_control30/results.json`,
`scratch/perf_test_20261102_auth_join30/results.json`,
`scratch/perf_test_20261102_auth_typed30/results.json`,
`scratch/qa_test_auth_pos_browser_20261102/browser_results.json`,
`scratch/20261102-auth-pos-full.xml`.
