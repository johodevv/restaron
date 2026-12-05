import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { DEFAULT_SETTINGS, REPORT_GROUPS, cellText, checkLimits, defaultDates, finalQuery, footerItems, otherItems, otherKey, reportColumns, reportQuery, reportTitle, restOfAbc, shiftRows, tenderRows, word } from '../src/pages/admin/reports/alipos/reportModel.js';

const kinds = REPORT_GROUPS.flatMap(group => group.items.map(([key]) => key));
const range = { from: '2026-12-01T00:00:00+05:00', to: '2026-12-02T00:00:00+05:00' };
const source = name => readFileSync(new URL(`../src/${name}`, import.meta.url), 'utf8');
const same = text => text;

test('the list has every report the server offers, under the AliPoster names', () => {
  const catalog = source('../../backend/app/services/report_catalog.py').split('CATALOG = [')[1].split(']')[0];
  const offered = [...catalog.matchAll(/\('([a-z-]+)',/g)].map(match => match[1]);
  const unused = ['preorders', 'preorder-times', 'couriers', 'ingredients', 'receipts', 'ingredient-movements'];
  for (const type of offered.filter(type => !unused.includes(type))) assert.ok(kinds.includes(type), type);
  for (const kind of kinds.filter(kind => kind !== 'final')) assert.ok(offered.includes(kind), kind);
  assert.equal(new Set(kinds).size, kinds.length);
  const served = [{ type: 'orders', titles: { uz: 'Buyurtmalar', ru: 'Заказы', en: 'Orders' } }];
  assert.equal(reportTitle('orders', served, 'ru', same), 'По заказам');
  assert.equal(reportTitle('orders', served, 'uz', same), 'Buyurtmalar');
  assert.equal(reportTitle('orders', served, 'en', same), 'Orders');
  assert.equal(reportTitle('final', served, 'ru', same), 'Итоговый');
  assert.equal(reportTitle('shifts', [], 'uz', same), 'Кассовые смены');
});

test('the classic screens stay reachable, by role as before', () => {
  const keys = role => otherItems(role).map(item => item.view || item.tab);
  assert.deepEqual(keys('admin'), ['classic-overview', 'classic-payments', 'waiter_kpi', 'receipts', 'kitchen_cancellations', 'debts']);
  assert.deepEqual(keys('developer'), ['classic-overview', 'classic-payments', 'waiter_kpi', 'kitchen_cancellations', 'debts']);
  assert.deepEqual(keys('cashier'), ['classic-payments', 'debts']);
});

test('no classic screen shares its list key with a report, so «По долгам» opens', () => {
  for (const role of ['admin', 'developer', 'cashier']) {
    const all = [...kinds, ...otherItems(role).map(otherKey)];
    assert.equal(new Set(all).size, all.length, role);
    assert.equal(otherItems(role).map(otherKey).includes(otherKey({ tab: 'debts' })), true, role);
  }
  assert.notEqual(otherKey({ tab: 'debts' }), 'debts');
  const nav = source('pages/admin/reports/alipos/AliposReports.jsx');
  assert.match(nav, /const current = isHome\(tab\) \? reports\.view : otherKey\(\{ tab \}\);/);
  assert.doesNotMatch(nav, /item\.view \|\| item\.tab/);
});

test('a report starts with today or the last 30 days, Tashkent time', () => {
  const now = new Date('2026-12-04T20:30:00Z'); // 01:30 on the 5th in Tashkent
  assert.deepEqual(defaultDates('orders', now), { from: '2026-12-05T00:00', to: '2026-12-06T00:00' });
  assert.deepEqual(defaultDates('abc-xyz', now), { from: '2026-11-06T00:00', to: '2026-12-06T00:00' });
});

test('only the settings a report understands are sent', () => {
  const settings = { ...DEFAULT_SETTINGS, categories: ['Taomlar', 'Salat & gazak'], weekday: '5', interval: 3, variation: 'week', a: 70, b: 20 };
  const plain = new URLSearchParams(reportQuery('orders', 1, range, settings));
  assert.deepEqual([...plain.keys()], ['restaurant_id', 'from_at', 'to_at', 'sort']);
  assert.equal(plain.get('sort'), '-name');
  const week = new URLSearchParams(reportQuery('weekday-dishes', 1, range, settings));
  assert.deepEqual(week.getAll('category'), ['Taomlar', 'Salat & gazak']);
  assert.equal(week.get('weekday'), '5');
  assert.equal(week.get('interval_hours'), '3');
  assert.equal(week.get('abc_a'), null);
  assert.equal(new URLSearchParams(reportQuery('weekday-dishes', 1, range)).has('weekday'), false);
  const abc = new URLSearchParams(reportQuery('abc-xyz', 1, range, settings));
  assert.deepEqual(['variation', 'abc_a', 'abc_b', 'xyz_x', 'xyz_y'].map(key => abc.get(key)), ['week', '70', '20', '10', '25']);
  assert.equal(abc.get('interval_hours'), null);
});

test('the ABC and XYZ limits are checked before they are sent', () => {
  assert.deepEqual(checkLimits({ a: '75', b: '20', x: '7,5', y: '30' }), { values: { a: 75, b: 20, x: 7.5, y: 30 } });
  for (const draft of [{ a: '0', b: '15', x: '10', y: '25' }, { a: '90', b: '15', x: '10', y: '25' }, { a: '', b: '15', x: '10', y: '25' }]) {
    assert.match(checkLimits(draft).error, /^A va B/);
  }
  assert.match(checkLimits({ a: '80', b: '15', x: '30', y: '25' }).error, /^X noldan/);
  assert.equal(restOfAbc('80', '15'), 5);
  assert.equal(restOfAbc('90', '20'), null);
});

test('cells and totals show what the server counted and never invent a missing sum', () => {
  assert.equal(cellText('num', { v: null }, 'v', same), '—');
  assert.equal(cellText('weekday', { weekday: 7, name: 'x' }, 'weekday', same), 'Yakshanba');
  assert.equal(cellText('ordertype', { order_type: 'dine_in', table: 'Stol 4' }, 'order_type', same), 'Zalda · Stol 4');
  assert.equal(word('С собой', same), 'Olib ketish');
  const intervals = reportColumns('weekday-dishes', ['12:00–13:00']);
  assert.deepEqual(intervals.map(column => column[0]), ['name', 'category', '12:00–13:00', 'quantity', 'average_per_day', 'sales_amount']);
  const orders = footerItems('orders', { orders_count: 5, cancelled_count: 2, debt_count: 1, guests_count: 9, sales_amount: '100.00' });
  assert.deepEqual(orders.map(([, value]) => value), [7, 2, 1, 9, '100.00']);
  assert.deepEqual(footerItems('weekday-dishes', { orders_count: 3, average_per_day: '2.00', item_sales_amount: null }).map(([name]) => name), ['Buyurtmalar soni', 'Taomlar summasi']);
  assert.deepEqual(tenderRows({ cash_amount: '75.00', card_amount: '25.00', click_amount: '0.00', debt_amount: '0.00', advance_amount: '0.00' }).map(row => row.share), [75, 25, 0, 0, 0]);
  // A prepaid bill: the rows add up to the sale and the shares are of the whole sale.
  const prepaid = tenderRows({ cash_amount: '137000.00', card_amount: '0.00', click_amount: '0.00', debt_amount: '0.00', advance_amount: '100000.00' });
  assert.deepEqual(prepaid.map(row => [row.name, row.share]), [['Naqd', 57.8], ['Karta', 0], ['Click', 0], ['Qarz', 0], ['Avans', 42.2]]);
  assert.deepEqual(tenderRows({ cash_amount: null, card_amount: '25.00', click_amount: '0.00', debt_amount: '0.00', advance_amount: '0.00' }).map(row => row.share), [null, null, null, null, null]);
});

test('«Итоговый» asks for a shift by its number or for a period', () => {
  assert.equal(finalQuery(1, { mode: 'shift', shift: '', orderType: 'all', range }), 'restaurant_id=1&mode=shift&order_type=all');
  assert.equal(new URLSearchParams(finalQuery(1, { mode: 'shift', shift: 3, orderType: 'table', range })).get('shift_number'), '3');
  const period = new URLSearchParams(finalQuery(1, { mode: 'filter', shift: 3, orderType: 'all', range }));
  assert.equal(period.has('shift_number'), false);
  assert.equal(period.get('from_at'), range.from);
});

test('«Кассовые смены» puts the open shift first and leaves out interim X reports', () => {
  const listed = [{ number: 3, is_open: true, opened_at: 'c' }, { number: 2, is_open: false, cashier: 'Dilnoza' }, { number: 1, is_open: false, cashier: null }];
  const rows = [
    { id: 1, name: 'z_report #1', shift_number: 1, is_closed: true },
    { id: 2, name: 'x_report #2', shift_number: 2, is_closed: false },
    { id: 3, name: 'z_report #2', shift_number: 2, is_closed: true },
  ];
  const shown = shiftRows(listed, rows, { tiles: { sales_amount: '50.00', cash_amount: '20.00', received_cash_amount: '35.00' } });
  assert.equal(shown[0].cash_amount, '35.00'); // with the shift's prepayments, as its Z report will show it
  assert.deepEqual(shown.map(row => [row.key, row.shift_number, row.open, row.cashier]), [['open', 3, true, null], [3, 2, false, 'Dilnoza'], [1, 1, false, null]]);
  assert.equal(shown[0].sales_amount, '50.00');
  assert.equal(shiftRows(listed, rows, null)[0].sales_amount, null);
  assert.equal(shiftRows(listed.slice(1), rows, null)[0].key, 3);
});

test('the new reports follow the till switch and the classic ones stay otherwise', () => {
  const dashboard = source('pages/admin/AdminDashboard.jsx');
  assert.match(dashboard, /const aliposReports = reports\.enabled && isReportTab\(tab\);/);
  assert.match(dashboard, /\{!reports\.enabled && <ReportOverview /);
  assert.match(dashboard, /tab === 'payments' && !reports\.enabled && \(\s*<PaymentsReportTab /);
  assert.match(dashboard, /: <AdminSectionNavigation /);
  assert.match(source('pages/admin/reports/alipos/useReportsState.js'), /readTillDesign\(\) === 'alipos'/);
  // «Печатать» goes through the same server print queue; the screen never builds a receipt itself.
  assert.match(source('pages/admin/reports/alipos/reportParts.jsx'), /api\.post\(printEndpoint\)/);
});

test('the background of a long report reaches its end', () => {
  assert.match(source('pages/admin/reports/alipos/reports.css'), /\.apr-page \{ flex: 1 0 auto; min-height: 100%;/);
});

test('every word of the new screens has a Russian and an English text', () => {
  const labels = JSON.parse(source('utils/interfaceLabels.json'));
  const known = new Set([...labels.map(row => row[0])]);
  const inCode = source('utils/posLabels.js');
  const columns = kinds.flatMap(kind => reportColumns(kind).map(column => column[1]));
  const words = [...columns, ...REPORT_GROUPS.map(group => group.title), ...otherItems('admin').map(item => item.title), 'Dushanba', 'Yakshanba', 'Tushum summasi', 'Hisobotni chop etish'];
  for (const text of words) assert.ok(known.has(text) || inCode.includes(`'${text}'`), text);
});
