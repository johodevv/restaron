# AliPos — design and flow reference (from wiki.alipos.uz/uz, read 2026-12-04)

Source: 96 Uzbek wiki pages (waiter app, till new/old design, KDS, QR menu, web panel, reports, finance, errors).
Goal: make RestAron's waiter app and reports familiar to staff trained on AliPos. Copy layout and flow,
not brand (no AliPos logo/name/exact purple). Decided by user: no PIN login, no payment-screen redesign.

## Visual language (waiter app 2.0, new till)
- Light lavender background, white rounded cards (radius ~16-20), one strong accent (purple) for primary
  action and "my/occupied" state; dark theme toggle (moon). Big bold headings ("Меню", "stol 1").
- Small grey uppercase monospace sub-lines: "DIVAN 2 · НОВЫЙ ЗАКАЗ · ГОСТЬ 1", "#86 · 19:47 · МОЙ".
- Pill segmented tabs with counts (Мои 1 | Все 30 | Свободные 29). Status dot: green "Свободен".
- Bottom sheets (drag handle) for item add, actions (⋯), settle (Рассчитать), move, cancel.
- One full-width primary button at the bottom with label + count/sum ("На кухню 2", "Добавить · 2 шт  398 000 сум",
  "Готово | 2 поз. · 657 000 >", "Рассчитать", "Закрыть заказ  121 000 сум", "Перенести на stol 4").
- Secondary button light tint ("+ Меню", "Назад", "Печать пречека"). Destructive: red ("Отменить · 40 000").
- All waiter UI in Russian.

## Waiter app screens
1. Server setup (first run): server address / QR scan, pre-check printer name, «Проверить», «Сохранить».
2. PIN login with numeric pad; status "Подключено"/"Нет связи"; moon; gear. (NOT for us.)
3. Tables: header = initial avatar + name + role·date; icons: wifi status, theme, lock.
   Filters Мои/Все/Свободные with counts. Zones as section headers in ONE scroll ("ДИВАН", then next).
   Free card: name + green dot «Свободен». My card: filled accent, name, sum, «Мой стол», elapsed «6 ч 15 мин».
   Bottom nav: «Столы» | «Смена». Live updates. Option «Столы списком».
4. Menu: title «Меню» + sub-line table·НОВЫЙ ЗАКАЗ·ГОСТЬ; top-right «С собой» toggle (next items takeaway).
   Tabs: «Всё меню», «Избранное», menu groups. Row: ‹ back, search, home, breadcrumb "МЕНЮ / Второе блюдо",
   photo toggle. Category tiles with item count; dish tiles: photo, name, price, stock (∞), count badge when added.
   Sticky bottom bar «Готово | N поз. · sum >».
5. Add-item sheet: photo, name, price, «С собой» toggle; «ДОБАВИТЬ ПОЗИЦИЮ» qty −/+ with unit (шт);
   quick 0,5/1/2/3/5 шт; «Количество» or «Сумма» mode; "price × qty = total"; «Комментарий к блюду (увидит кухня)»
   with presets; primary «Добавить · 2 шт  398 000 сум».
6. Order (before send): title table, «НОВЫЙ ЗАКАЗ», ⋯. Tabs: «Все sum», «Гость 1», «С собой», «+» (add guest).
   «Комментарий к заказу» field. Group "ГОСТЬ 1  sum". Rows: thumb, name, line sum, −/qty/+ (× when qty 1 on new).
   Footer: «Новых на X · итого Y сум»; «+ Меню» | «На кухню (n)». Leaving with unsent items asks: stay/leave/send.
7. Order (after send): rows show «2×», name, «● На кухне · 19:47». Header «1 заказ ▾» picker if several,
   receipt icon (пречек), ⋯. Footer «Итого 121 000 сум», «+ Меню» | «Рассчитать».
   Reducing a sent item needs a reason and the right.
8. ⋯ sheet «Заказ №86»: Новый заказ на стол / Перенести на другой стол / Комментарий к заказу / Печать пречека;
   red outline «Отменить заказ».
9. Рассчитать sheet: Блюда, Обслуживание 10 %, К оплате; note "closes at till with default method";
   «Печать пречека»; primary «Закрыть заказ  sum» (only with right).
10. Move sheet: grid of free tables by zone, selected = accent; «Перенести на stol 4».
11. Cancel sheet: reason/comment; «Назад» | red «Отменить · sum».
12. Смена tab: «Открыто на мне» sum + Моих столов / Занято в зале; «Сервер и принтер»; toggles Тёмная тема,
    Столы списком, Фото в заказе; «Выйти» (tables stay yours); app version.

## Till (new design) — for reference only
Left rail: Столы, С собой, Доставка, Зал; bottom: смена, lock, gear, user initial + time. Zone chips with
"Диван 3/10"; filters Все/Открытые/Мои/Свободные; zone header "3 занято · 688 500 сум"; occupied card:
name, "№6 · Admin", time, sum, 4 icons (cancel, pre-check, move, finish); legend Занят / Пречек (orange);
footer «Занято 3/25». Order: left order by guests with Подытог/Обслуживание/Итого + line tools
(+ − 123 comment move ×), center category photo tiles, right «Избранное», bottom «Назад, + Гость, ··· Ещё,
На кухню, Оплатить sum». Payment: Заказ/Клиент tabs, Наличные/Карта, quick sums, keypad, Точная сумма,
Внесено/Осталось/Сдача, В долг.

## Reports (till «Отчет»): Итоговый, По заказам, По оплатам, По дням, По столам, По блюдам, По сотрудникам,
По типу оплат, По типу заказа, По отменам, По долгам, Предзаказы(+по времени), По услугам, ингредиенты
(движение/приходы), По курьерам, по дням недели, коэффициент, ABC/XYZ, По сменам.
Common layout: От/До + «Сгенерировать», «Фильтр», Excel, «Печатать», totals at bottom.
Итоговый: «По последней смене | По фильтру», shift card (who, №, opened/closed), type filter
Все/Стол/Собой/Доставка/Зал, coloured tiles (открытые заказы, суммы оплат, кол-во заказов, внесение,
расходы, средний чек, долг, доставка, обслуживание, отменено, скидка), tables: Оплаты заказов, ТОП-5, Типы заказов.
Web extras: Sotuvlar dashboard, Egasi uchun hisobot with «Shubhali joylar», finance (accounts, transactions, DDS,
payment calendar, P&L, cost methods).

## KDS: cards by order type colour, timer yellow 10 / red 20 min, «Просрочено», per-item states
(clock → fire → check), «Всё готово 0/2», strategies «Сразу готово» / «Готовка → готово», stop-list.

## Button-by-button reference (all 88 content pages read)
### Waiter app
- Tables header: wifi = connection to till; moon = dark theme; lock = back to PIN (tables stay yours).
- Filters Мои/Все/Свободные (count). Card tap = open table (free -> menu opens at once).
- Bottom: Столы | Смена.
- Menu: «Всё меню»/«Избранное»/groups tabs; ‹ up one level; search; home = menu root; photo toggle;
  «С собой» = following items are takeaway. Category tile shows item count.
- Dish tap -> sheet: Количество/Сумма mode; −/+; 0,5/1/2/3 шт quick; «Комментарий к блюду» (presets or own);
  «С собой» for this item; «Добавить». Count badge on dish; «Готово» bar -> order.
- Order: tabs Все / Гость N / С собой / + (add guest); «Комментарий к заказу»; −/+ per line, × removes a new line;
  «На кухню (n new)»; «+ Меню». Leave with unsent -> stay / leave without sending / send.
- After send: line «На кухне · time»; «1 заказ ▾» chooses among several orders on table; receipt icon = pre-check;
  ⋯ = actions; «Рассчитать».
- Reduce/remove sent item only with right + reason.
- ⋯: Новый заказ на стол (separate bill), Перенести на другой стол (whole order to free table),
  Комментарий к заказу, Печать пречека, Отменить заказ (reason, kitchen notified, logged).
- Рассчитать: Блюда, Обслуживание, К оплате; Печать пречека; Закрыть заказ (right needed; default pay method at till).
- Смена: «Открыто на мне», Сервер и принтер, Тёмная тема, Столы списком, Фото в заказе, Выйти.
- Errors shown as Russian text or «Ошибка сервера · код N» (codes 10/28 table busy, 11 closed, 106 open elsewhere,
  57/129 locked, 142 pre-check printed, 26 stop-list, 140 stock left N, 45/99 no rights, 4090/4092 changed elsewhere).
### Till (POS)
- Login: code + ›, ⌫, eye; Настройки (admin pw, server addr/port), Подписка, Приложение (waiter QR), Поддержка (AnyDesk), Старый дизайн.
- Main: rail Столы/С собой/Доставка/Зал; zone chips n/total; filters Все/Открытые/Мои/Свободные; card icons
  ⊘ cancel, printer pre-check (card turns orange «Пречек»), ⇄ move, ✓ finish (confirm); Смена, lock, gear.
- Order: line tools + − 123 comment move ×; ‹ search home; Избранное; Назад, + Гость, ··· Ещё
  (Комментарий кухне/к чеку, Скидка и действия, Кол-во гостей, Сменить официанта, С собой); Скидка и действия:
  Скидка %/сум (5/10/15/20/30), Обслуживание %, Предоплата, Перенести гостя, Объединить/Разделить столы,
  Разделить заказ по гостям, Разделение блюд (› move, = split equally); На кухню; Оплатить sum.
- Pre-check printed => order locked (setting) until pre-check cancelled (right).
- Payment: Заказ/Клиент tabs; Наличные/Карта/others rows (mixed); quick sums add; keypad, C; Точная сумма;
  Внесено/Осталось/Сдача; Оплатить (active when full); В долг (client + due date); Назад.
- Смена: Открыть смену (opening cash, comment), X-отчет, Закрыть смену (blocked by open orders), Создать транзакцию
  (Расход/Внесение/Инкассация + category), Фискальный регистратор (Z open, correct shift).
- Settings: kitchen printers (LAN no-driver: IP, port 9100, beep, «Проверить связь», «Тестовая печать»; status
  в порядке/бумага заканчивается/нет связи/открыта крышка/нет бумаги/ошибка ножа..., polled 15 s);
  kitchen ticket template (Scriban, preview 80/58); receipt template per order type; comments presets;
  cancel reasons (with write-off, comment required); service % per order type; order numbering; Переход дня;
  block after pre-check; per-item comments; restore window 24 h; close shift with open orders (off).
- Staff rights matrix (Kassir/Ofitsiant defaults): waiter may open shift, print pre-check, change table, move guest;
  cashier more (cancel, close, delete sent items, discounts, service %, debt, restore, split/merge...).
### KDS: Готовятся/Готовые tabs, Просрочено, Стоп-лист (В стоп, limits +1/+5/+10, Без лимита), lock, A−/A+,
  strategy Сразу готово / Готовка→готово (Начать/Готово), sort старые/новые, per-item clock/fire/check,
  «Всё готово n/m», Вернуть в работу; settings: header colours per order type, yellow 10 / red 20 min timers,
  history 360 min, theme, columns, text scale, labels printing, products per screen, combo split.
### QR menu admin, Web panel, warehouse, finance, integrations, tariffs: read; not in scope of waiter redesign.
