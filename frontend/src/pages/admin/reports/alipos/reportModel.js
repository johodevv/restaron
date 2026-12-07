import { periodRange, reportNumber } from '../periods.js';
import { serverClock } from '../../../../utils/serverClock.js';

/** What the AliPoster report screens ask the server and how they show the answer. The server calculates. */

/** AliPoster's report list. `ru` is the name as AliPoster writes it; other languages use the server's title. */
export const REPORT_GROUPS = [
  { title: 'Hisobot', items: [
    ['final', 'Итоговый'], ['orders', 'По заказам'], ['payments', 'По оплатам'], ['days', 'По дням'],
    ['weekdays', 'По дням недели'], ['weekday-dishes', 'Продукты по дням недели'], ['tables', 'По столам'], ['zones', 'По залам'],
    ['dishes', 'По блюдам'], ['categories', 'По категориям'], ['employees', 'По сотрудникам'], ['payment-types', 'По типу оплат'],
    ['order-types', 'По типу заказа'], ['cancellations', 'По отменам'], ['discounts', 'По скидкам'], ['debts', 'По долгам'],
    ['services', 'По услугам'], ['abc-xyz', 'ABC/XYZ Анализ'], ['summary', 'Итоги периода'],
  ] },
  { title: 'Moliya', items: [['shifts', 'Кассовые смены']] },
];

const FINAL_TITLE = { uz: 'Yakuniy hisobot', en: 'Final report' };

export function reportTitle(kind, catalog, lang, ui) {
  const ru = REPORT_GROUPS.flatMap(group => group.items).find(([key]) => key === kind)?.[1];
  if (lang === 'ru') return ru || kind;
  if (kind === 'final') return lang === 'en' ? FINAL_TITLE.en : ui(FINAL_TITLE.uz);
  const titles = catalog.find(row => row.type === kind)?.titles;
  if (!titles) return ru || kind;
  return lang === 'en' ? titles.en : ui(titles.uz);
}

/** Classic screens that stay reachable under the AliPoster list. `view` is drawn here, `tab` is an admin tab. */
export function otherItems(role) {
  const admin = role !== 'cashier';
  return [
    admin && { view: 'classic-overview', title: 'Xulosa va saqlangan nusxalar' },
    { view: 'classic-payments', title: 'To‘lovlar ro‘yxati (eski)' },
    admin && { tab: 'waiter_kpi', title: 'Ofitsiantlar KPI' },
    role === 'admin' && { tab: 'receipts', title: 'Cheklar arxivi' },
    admin && { tab: 'kitchen_cancellations', title: 'Taom bekor qilishlar' },
    { tab: 'debts', title: 'Qarzlar' },
  ].filter(Boolean);
}

/** The list key of a classic screen. An admin tab is marked, so «Qarzlar» is never taken for the report «debts». */
export const otherKey = item => item.view || `tab:${item.tab}`;

const DAY = 86400000;
const LONG = ['weekdays', 'weekday-dishes', 'abc-xyz', 'shifts'];
export const PERIOD_ONLY_REPORTS = ['days', 'weekdays', 'weekday-dishes', 'abc-xyz', 'shifts'];
export const reportPeriodMode = (kind, requested) => PERIOD_ONLY_REPORTS.includes(kind) ? 'filter' : requested;
const inputValue = date => new Date(date.getTime() + 5 * 3600000).toISOString().slice(0, 16);

/** «От / До» as the date fields show them (Tashkent time): today, or the last 30 days for the analyses. */
export function defaultDates(kind, now = new Date(serverClock.now())) {
  const today = periodRange('today', now).from;
  const start = new Date(today);
  const from = LONG.includes(kind) ? new Date(start.getTime() - 29 * DAY) : start;
  return { from: inputValue(from), to: inputValue(new Date(start.getTime() + DAY)) };
}

/** Calendar days, including the entire last day, in the restaurant's time zone. */
export function quickReportDates(preset, now = new Date(serverClock.now())) {
  const today = defaultDates('final', now);
  const shift = (value, days) => new Date(Date.parse(value + ':00Z') + days * DAY).toISOString().slice(0, 16);
  if (preset === 'today') return today;
  if (preset === 'yesterday') return { from: shift(today.from, -1), to: today.from };
  if (preset === '7d') return { from: shift(today.from, -6), to: today.to };
  if (preset === 'this_month') return { from: today.from.slice(0, 8) + '01T00:00', to: today.to };
  throw new RangeError('Noma’lum davr');
}

const SORTS = { orders: '-name', payments: '-name', days: 'name', dishes: '-quantity', 'weekday-dishes': '-quantity', shifts: '-name' };
export const reportSort = kind => SORTS[kind] || '-sales_amount';

export const DEFAULT_SETTINGS = { categories: [], weekday: '', interval: 1, variation: 'day', a: 80, b: 15, x: 10, y: 25 };
export const SETTING_KINDS = { category: ['dishes', 'abc-xyz', 'weekday-dishes'], weekday: ['weekday-dishes'], abc: ['abc-xyz'] };

/** The request parameters of one report: the period and only the settings this report understands. */
export function reportQuery(kind, restaurantId, range, settings = DEFAULT_SETTINGS) {
  const query = new URLSearchParams({ restaurant_id: restaurantId, from_at: range.from, to_at: range.to, sort: reportSort(kind) });
  if (SETTING_KINDS.category.includes(kind)) for (const name of settings.categories) query.append('category', name);
  if (SETTING_KINDS.weekday.includes(kind)) {
    if (settings.weekday) query.set('weekday', settings.weekday);
    query.set('interval_hours', settings.interval);
  }
  if (SETTING_KINDS.abc.includes(kind)) {
    query.set('variation', settings.variation);
    query.set('abc_a', settings.a);
    query.set('abc_b', settings.b);
    query.set('xyz_x', settings.x);
    query.set('xyz_y', settings.y);
  }
  return query.toString();
}

const typed = value => /^\d+([.,]\d{1,2})?$/.test(String(value).trim()) ? Number(String(value).trim().replace(',', '.')) : null;

/** «Изменить»: the ABC and XYZ limits as typed. Returns { values } or { error }. The server checks again. */
export function checkLimits(draft) {
  const [a, b, x, y] = ['a', 'b', 'x', 'y'].map(key => typed(draft[key]));
  if (a == null || b == null || !(a > 0 && a < 100 && b > 0 && a + b <= 100)) return { error: 'A va B musbat bo‘lsin, yig‘indisi 100 dan oshmasin' };
  if (x == null || y == null || !(x > 0 && x < y && y <= 1000)) return { error: 'X noldan katta, Y esa X dan katta bo‘lsin' };
  return { values: { a, b, x, y } };
}

export const restOfAbc = (a, b) => {
  const first = typed(a), second = typed(b);
  return first == null || second == null || first + second > 100 ? null : Math.round((100 - first - second) * 100) / 100;
};

export const WEEKDAYS = ['Dushanba', 'Seshanba', 'Chorshanba', 'Payshanba', 'Juma', 'Shanba', 'Yakshanba'];

const COLUMNS = {
  orders: [['order_type', 'Turi', 'ordertype'], ['name', 'Buyurtma raqami'], ['shift_number', 'Smena raqami', 'num'], ['created_at', 'Yaratilgan', 'time'], ['closed_at', 'Tugagan vaqti', 'time'], ['guests_count', 'Mehmonlar', 'num'], ['employee', 'Xodim'], ['sales_amount', 'Jami', 'ordertotal'], ['payment_method', 'To‘lov usuli', 'method'], ['status', 'Holat', 'status']],
  payments: [['time', 'Vaqt', 'time'], ['name', 'Buyurtma raqami', 'label'], ['kind', 'Hodisa', 'method'], ['method', 'To‘lov usuli', 'method'], ['cashier_name', 'Kassir'], ['received_amount', 'Summa', 'num']],
  days: [['name', 'Sana'], ['orders_count', 'Buyurtmalar soni', 'num'], ['sales_amount', 'Savdo', 'num'], ['received_amount', 'Tushgan pul', 'num'], ['average_check', 'O‘rtacha chek', 'num']],
  weekdays: [['weekday', 'Hafta kuni', 'weekday'], ['days_count', 'Kunlar soni', 'num'], ['orders_count', 'Buyurtmalar soni', 'num'], ['sales_amount', 'Savdo', 'num'], ['average_check', 'O‘rtacha chek', 'num'], ['average_per_day', 'Kuniga o‘rtacha', 'num']],
  tables: [['name', 'Stol'], ['orders_count', 'Buyurtmalar soni', 'num'], ['sales_amount', 'Savdo', 'num'], ['average_check', 'O‘rtacha chek', 'num']],
  zones: [['name', 'Zal'], ['orders_count', 'Buyurtmalar soni', 'num'], ['sales_amount', 'Savdo', 'num'], ['average_check', 'O‘rtacha chek', 'num']],
  dishes: [['name', 'Taom'], ['category', 'Kategoriya'], ['unit', 'Birlik', 'label'], ['quantity', 'Miqdor', 'num'], ['orders_count', 'Buyurtmalar soni', 'num'], ['sales_amount', 'Summa', 'num']],
  categories: [['name', 'Kategoriya'], ['orders_count', 'Buyurtmalar soni', 'num'], ['sales_amount', 'Summa', 'num'], ['sales_share', 'Ulush', 'percent']],
  employees: [['name', 'Xodim'], ['orders_count', 'Buyurtmalar soni', 'num'], ['sales_amount', 'Savdo', 'num'], ['average_check', 'O‘rtacha chek', 'num'], ['service_share', 'Xizmat ulushi', 'num']],
  'payment-types': [['name', 'To‘lov turi', 'label'], ['event_count', 'To‘lovlar soni', 'num'], ['orders_count', 'Buyurtmalar soni', 'num'], ['invoiced_amount', 'Hisobga yozilgan', 'num'], ['received_amount', 'Tushgan pul', 'num']],
  'order-types': [['name', 'Buyurtma turi', 'label'], ['orders_count', 'Buyurtmalar soni', 'num'], ['sales_amount', 'Savdo', 'num'], ['average_check', 'O‘rtacha chek', 'num']],
  cancellations: [['time', 'Vaqt', 'time'], ['name', 'Hodisa', 'label'], ['employee', 'Xodim'], ['dish_name', 'Taom'], ['cancelled_quantity', 'Miqdor', 'num'], ['amount', 'Summa', 'num'], ['reason', 'Sabab', 'label'], ['comment', 'Izoh']],
  discounts: [['time', 'Vaqt', 'time'], ['name', 'Buyurtma raqami'], ['employee', 'Xodim'], ['discount_amount', 'Chegirma', 'num'], ['sales_amount', 'Jami', 'num']],
  debts: [['name', 'Mijoz'], ['opening_amount', 'Boshlang‘ich qarz', 'num'], ['new_debt_amount', 'Yangi qarz', 'num'], ['collected_amount', 'Qaytgan qarz', 'num'], ['closing_amount', 'Yakuniy qarz', 'num']],
  services: [['name', 'Xizmat', 'label'], ['sales_amount', 'Summa', 'num']],
  'abc-xyz': [['name', 'Taom'], ['category', 'Kategoriya'], ['quantity', 'Miqdor', 'num'], ['sales_amount', 'Summa', 'num'], ['sales_share', 'Ulush', 'percent'], ['cumulative_share', 'Jamlangan ulush', 'percent'], ['variation', 'Tarqoqlik', 'percent'], ['group', 'Guruh', 'group']],
  summary: [['name', 'Nomi', 'label'], ['orders_count', 'Buyurtmalar soni', 'num'], ['sales_amount', 'Savdo', 'num'], ['received_amount', 'Tushgan pul', 'num'], ['average_check', 'O‘rtacha chek', 'num'], ['new_debt_amount', 'Yangi qarz', 'num'], ['discount_amount', 'Chegirma', 'num'], ['service_amount', 'Xizmat', 'num']],
};

/** `intervals` are the time columns of «Продукты по дням недели», named by the server. */
export function reportColumns(kind, intervals = []) {
  if (kind === 'weekday-dishes') {
    return [['name', 'Taom'], ['category', 'Kategoriya'], ...intervals.map(label => [label, label, 'num', true]),
      ['quantity', 'Jami porsiya', 'num'], ['average_per_day', 'Kuniga o‘rtacha', 'num'], ['sales_amount', 'Summa', 'num']];
  }
  return COLUMNS[kind] || [['name', 'Nomi', 'label'], ['sales_amount', 'Summa', 'num']];
}

const WORDS = {
  cash: 'Naqd', card: 'Karta', click: 'Click', debt: 'Qarz', mixed: 'Aralash',
  checkout: 'Hisob yopilishi', debt_repayment: 'Qarz qaytishi', deposit: 'Avans',
  dine_in: 'Zalda', table: 'Zalda', takeaway: 'Olib ketish', delivery: 'Yetkazib berish',
  'С собой': 'Olib ketish', 'Доставка': 'Yetkazib berish', 'В зале': 'Zalda',
};
export const word = (value, ui) => ui(WORDS[value] || value);

export const when = value => value
  ? new Date(value).toLocaleString('ru-RU', { timeZone: 'Asia/Tashkent', day: '2-digit', month: '2-digit', year: '2-digit', hour: '2-digit', minute: '2-digit' })
  : '—';

export const number = value => value == null || value === '' ? '—' : reportNumber(value);

/** The text of one cell. Special kinds (ordertotal, status, group) are drawn by the table itself. */
export function cellText(kind, row, key, ui) {
  const value = row[key];
  if (kind === 'weekday') return ui(WEEKDAYS[row.weekday - 1] || row.name);
  if (value == null || value === '') return '—';
  if (kind === 'time') return when(value);
  if (kind === 'num') return reportNumber(value);
  if (kind === 'percent') return `${reportNumber(value)} %`;
  if (kind === 'method' || kind === 'label') return word(value, ui);
  if (kind === 'ordertype') return [word(value, ui), row.table].filter(Boolean).join(' · ');
  return String(value);
}

/** The line under the table. «По заказам» counts cancelled orders too, as AliPoster does. */
export function footerItems(kind, totals) {
  if (!totals) return [];
  if (kind === 'orders') {
    return [['Buyurtmalar soni', totals.orders_count + totals.cancelled_count], ['Bekor qilinganlar', totals.cancelled_count],
      ['Qarzga', totals.debt_count], ['Mehmonlar', totals.guests_count], ['Umumiy summa', totals.sales_amount]];
  }
  // «Продукты по дням недели» counts portions per day and already totals them under the table.
  const names = [['orders_count', 'Buyurtmalar soni'], ['sales_amount', 'Umumiy summa'], ['item_sales_amount', 'Taomlar summasi'],
    ['received_amount', 'Tushgan pul'], ['discount_amount', 'Chegirma'], ['service_amount', 'Xizmat'], ['new_debt_amount', 'Yangi qarz'],
    ['average_check', 'O‘rtacha chek'], ...(kind === 'weekday-dishes' ? [] : [['average_per_day', 'Kuniga o‘rtacha']])];
  return names.filter(([key]) => key in totals).map(([key, title]) => [title, totals[key]]);
}

/** «Оплаты заказов»: the server's sums by tender, each with its share of those listed. «Avans» is the part of
 * the closed bills that was prepaid, so the rows add up to the sales. */
export function tenderRows(tiles) {
  const rows = [['Naqd', tiles.cash_amount], ['Karta', tiles.card_amount], ['Click', tiles.click_amount], ['Qarz', tiles.debt_amount],
    ['Avans', tiles.advance_amount]];
  const known = rows.every(([, value]) => value != null);
  const sum = known ? rows.reduce((total, [, value]) => total + Number(value), 0) : 0;
  return rows.map(([name, value]) => ({ name, value, share: sum > 0 ? Math.round(Number(value) / sum * 1000) / 10 : null }));
}

export const ORDER_TYPE_FILTERS = [['all', 'Hammasi'], ['table', 'Stol'], ['takeaway', 'Olib ketish'], ['delivery', 'Yetkazib berish']];

export function finalQuery(restaurantId, { mode, shift, orderType, range }) {
  const query = new URLSearchParams({ restaurant_id: restaurantId, mode, order_type: orderType });
  if (mode === 'shift' && shift) query.set('shift_number', shift);
  if (mode === 'filter') {
    query.set('from_at', range.from);
    query.set('to_at', range.to);
  }
  return query.toString();
}

/** The shift chosen in «Smenalar bo‘yicha»: '' is the open one, otherwise its number. */
export const pickShift = (shifts, value) => (shifts || []).find(item => (value === '' ? item.is_open : String(item.number) === String(value))) || null;

/** A shift as the period of a table report: [opened, closed); the open one runs until a minute after `now`. */
export function shiftRange(shift, now = serverClock.now()) {
  if (!shift?.opened_at) return null;
  return { from: shift.opened_at, to: shift.closed_at || new Date(now + 60000).toISOString() };
}

export const shiftOption = (shift, ui) => `№${shift.number} · ${when(shift.opened_at)} — ${shift.is_open ? ui('hali ochiq') : when(shift.closed_at)}`;

/** «Кассовые смены»: the open shift first, then the closed ones of the period, newest number first. */
export function shiftRows(listed, reportRows, openFinal) {
  const open = listed.find(shift => shift.is_open);
  const cashiers = new Map(listed.map(shift => [shift.number, shift.cashier]));
  const closed = reportRows.filter(row => String(row.name).startsWith('z_report') && row.is_closed)
    .sort((a, b) => b.shift_number - a.shift_number || b.id - a.id)
    .map(row => ({ ...row, key: row.id, open: false, cashier: cashiers.get(row.shift_number) || null }));
  if (!open) return closed;
  return [{ key: 'open', open: true, shift_number: open.number, opened_at: open.opened_at, closed_at: null, cashier: null,
    sales_amount: openFinal?.tiles?.sales_amount ?? null,
    // As a closed shift shows it (the Z report): with prepayments and paid-off debts.
    cash_amount: openFinal?.tiles?.received_cash_amount ?? null }, ...closed];
}
