import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { cardAmount, hasOneBill, openedShort, tillKind, tillScreen, tillWho } from '../src/pages/waiter/till/tillModel.js';

const table = (id, room, number, extra = {}) => ({ id, room, number, status: 'available', is_active: true, ...extra });
const busy = (id, room, number, total, extra = {}) => table(id, room, number, {
  status: 'occupied', is_occupied: true, open_orders_count: 1, active_order_id: id * 10, open_bill_total: total, ...extra,
});

const hall = [
  busy(1, 'Divan', 1, 100, { assigned_waiter_id: 7, assigned_waiter_name: 'Aziz' }),
  table(2, 'Divan', 2),
  busy(3, 'Zal', 1, 250, { precheck_at: '2026-12-05T10:00:00Z', precheck_locked: true, assigned_waiter_id: 9 }),
  table(4, 'Zal', 2, { status: 'reserved' }),
  table(5, 'Zal', 3, { status: 'maintenance' }),
  table(6, 'Zal', 4, { is_active: false }),
];

test('zones count every table whatever the filter; group sums are of the open bills', () => {
  const view = tillScreen(hall, { scope: 'free', userId: 7 });
  assert.deepEqual(view.zones.map(z => [z.value, z.occupied, z.total]), [['Divan', 1, 2], ['Zal', 1, 3]]);
  assert.deepEqual([view.occupied, view.total, view.openTotal], [2, 5, 350]);
  assert.deepEqual(view.groups.map(g => [g.value, g.sum, g.items.map(t => t.id)]), [['Divan', 100, [2]]]);
});

test('filters: open, mine and free; a zone narrows them; an unknown zone is ignored', () => {
  const ids = options => tillScreen(hall, { userId: 7, ...options }).groups.flatMap(g => g.items.map(t => t.id));
  assert.deepEqual(ids({}), [1, 2, 3, 4, 5]);
  assert.deepEqual(ids({ scope: 'open' }), [1, 3]);
  assert.deepEqual(ids({ scope: 'mine' }), [1]);
  assert.deepEqual(ids({ scope: 'free' }), [2]);
  assert.deepEqual(ids({ scope: 'open', zone: 'Zal' }), [3]);
  assert.deepEqual(ids({ zone: 'Gone' }), [1, 2, 3, 4, 5]);
  assert.equal(tillScreen(hall, { zone: 'Gone' }).zone, null);
});

test('a typed number searches every zone and filter', () => {
  const view = tillScreen(hall, { scope: 'mine', zone: 'Divan', query: '3', userId: 7 });
  assert.equal(view.searching, true);
  assert.deepEqual(view.groups.flatMap(g => g.items.map(t => t.id)), [5]);
});

test('card colour, time, waiter and amount', () => {
  assert.deepEqual(hall.slice(0, 5).map(tillKind), ['busy', 'free', 'pre', 'reserved', 'maintenance']);
  assert.equal(openedShort('2026-12-04T14:47:00Z'), '04.12 19:47');
  assert.equal(openedShort(null), '');
  assert.equal(tillWho(hall[0], value => value), 'Aziz');
  assert.equal(tillWho({ serving_waiter_names: ['A', 'B'] }, value => value), 'A, B');
  assert.equal(cardAmount({ open_bill_total: 100, open_bill_due: 40 }), 40);
  assert.equal(cardAmount({ open_bill_total: 100 }), 100);
  assert.equal(hasOneBill({ active_order_id: 4 }), true);
  assert.equal(hasOneBill({ active_order_id: null, open_orders_count: 2 }), false);
});

test('the table cards use the hook actions; cash close and bill cancel ask first', () => {
  const read = name => readFileSync(new URL(`../src/pages/waiter/till/${name}`, import.meta.url), 'utf8');
  const tables = read('TillTables.jsx');
  for (const call of ['openTable', 'tableCardActions', 'actions.onPrint', 'actions.onTransfer', 'cancelTableOrder']) assert.ok(tables.includes(call), call);
  // ✓ never closes a bill straight from the card: the dialog does, after «Naqd yopish».
  assert.match(tables, /setAsking\(\{ kind: 'cash', tableId: table\.id \}\)/);
  const dialogs = read('TillDialogs.jsx');
  assert.match(dialogs, /await cancelTableOrder\(table, \{ reason_id: chosen\.id, reason_comment: comment\.trim\(\) \|\| null \}\)/);
  assert.match(dialogs, /tableCardActions\.onCheckout\(table\)/);
});

test('the AliPos till draws the hall, the takeaway/delivery lists and the order itself', () => {
  const view = readFileSync(new URL('../src/pages/waiter/till/AliposTillView.jsx', import.meta.url), 'utf8');
  // Only a till opened outside the admin panel (no order lists) stays classic.
  assert.match(view, /if \(!useAdminOrderModes\) return <ClassicWaiterView pos=\{pos\} \/>;/);
  assert.match(view, /orderType === 'table' && browsingTables/);
  assert.match(view, /orderType !== 'table' && browsingCounterOrders/);
  assert.match(view, /inOrder \? <TillOrder pos=\{pos\} \/>/);
});
