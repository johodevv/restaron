import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { clock, dishNote, guestGroups, guestTotals, guestView, guestsWithDishes, isDrink, isStopped, keypad, lineState, menuView, moveTargets, pickPortion, stepPortion } from '../src/pages/waiter/alipos/orderModel.js';

const categories = [
  { id: 1, name: 'Taomlar', items: [
    { id: 11, name: 'Osh', name_cyrillic: 'Ош', price: 45000, kitchen_station: 'hot_kitchen', is_featured: true, image_url: '/a.jpg' },
    { id: 12, name: 'Shashlik', price: 18000, kitchen_station: 'mangal' },
  ] },
  { id: 2, name: 'Ichimliklar', items: [{ id: 21, name: 'Ko‘k choy', price: 6000, kitchen_station: 'Choyxona' }] },
  { id: 3, name: 'Bo‘sh', items: [] },
];
const ids = view => view.dishes.map(item => item.id);

test('the menu opens on category tiles; filters and search narrow it', () => {
  const home = menuView(categories);
  assert.deepEqual(home.tiles.map(tile => [tile.category.id, tile.count, tile.image]), [[1, 2, '/a.jpg'], [2, 1, null]]);
  assert.deepEqual(ids(menuView(categories, { categoryId: 1 })), [11, 12]);
  assert.deepEqual(ids(menuView(categories, { filter: 'featured' })), [11]);
  assert.deepEqual(menuView(categories, { filter: 'drinks' }).tiles.map(tile => tile.category.id), [2]);
  assert.deepEqual(ids(menuView(categories, { query: 'ош' })), [11]);
  assert.deepEqual(ids(menuView(categories, { filter: 'drinks', query: 'osh' })), []);
  // A category the filter has emptied falls back to the tiles.
  assert.equal(menuView(categories, { filter: 'drinks', categoryId: 1 }).mode, 'categories');
  assert.equal(isDrink(categories[1].items[0]), true);
  assert.equal(isStopped({ is_available: false }), true);
  assert.equal(isStopped({}), false);
});

test('the dish window works out quantity or amount, grams only for dishes sold by weight', () => {
  assert.deepEqual(pickPortion({}, 45000, 'quantity', '2'), { quantity: 2, amount: 90000, grams: false });
  assert.equal(pickPortion({}, 45000, 'quantity', '0,5').amount, 22500);
  assert.equal(pickPortion({}, 30000, 'amount', '15000').quantity, 0.5);
  assert.equal(pickPortion({}, 45000, 'quantity', '51'), null);
  assert.equal(pickPortion({}, 45000, 'quantity', '51', 500).quantity, 51);
  assert.equal(pickPortion({}, 45000, 'quantity', ''), null);
  assert.equal(pickPortion({}, 45000, 'quantity', '-1'), null);
  const meat = pickPortion({ unit: 'kg' }, 120000, 'quantity', '1450');
  assert.deepEqual([meat.quantity, meat.amount, meat.grams], [1.45, 174000, true]);
});

test('− and + move whole portions with a half below one, and stay inside the limit', () => {
  assert.equal(stepPortion('1', 1), '2');
  assert.equal(stepPortion('0,5', 1), '1');
  assert.equal(stepPortion('1', -1), '0.5');
  assert.equal(stepPortion('0.5', -1), '0.5');
  assert.equal(stepPortion('2.5', -1), '1.5');
  assert.equal(stepPortion('50', 1), '50');
});

test('the keypad replaces the old value on the first key and keeps one separator', () => {
  assert.equal(keypad('90000', '5', true), '5');
  assert.equal(keypad('0', '7'), '7');
  assert.equal(keypad('', ','), '0,');
  assert.equal(keypad('1,4', ','), '1,4');
  assert.equal(keypad('1,4', '5'), '1,45');
  assert.equal(keypad('1,45', 'back'), '1,4');
  assert.equal(keypad('123456789012', '3'), '123456789012');
});

test('order lines show what the kitchen has, guests are grouped only when there are several', () => {
  assert.deepEqual(lineState({ quantity: 3, sent_quantity: 2 }), { sent: 2, fresh: 1 });
  assert.deepEqual(lineState({ quantity: 1.5 }), { sent: 0, fresh: 1.5 });
  const items = [{ id: 1, guest_number: 2, total_price: 10 }, { id: 2, total_price: 5 }, { id: 3, guest_number: 2, total_price: 1 }];
  assert.deepEqual(guestGroups(items, 1), [{ guest: null, items }]);
  assert.deepEqual(guestGroups(items, 2).map(group => [group.guest, group.items.map(item => item.id), group.total]), [[1, [2], 5], [2, [1, 3], 11]]);
  assert.deepEqual(guestGroups([], 3), []);
  assert.equal(clock('2026-12-04T15:05:00'), '20:05');
  assert.equal(clock(null), '');
});

test('inside a table only the hook sends to the kitchen, prints and moves tables', () => {
  const read = name => readFileSync(new URL(`../src/pages/waiter/alipos/${name}`, import.meta.url), 'utf8');
  const view = read('AliposWaiterView.jsx');
  assert.doesNotMatch(view, /ClassicWaiterView/);
  // Every window drawn here is removed from the classic set, so it never opens twice.
  for (const state of ['weightModalItem: null', 'sizeModalItem: null', 'kitchenNoteModalOpen: false', 'transferModalOpen: false', 'cancelRequest: null']) assert.ok(view.includes(state), state);
  const order = read('OrderScreen.jsx');
  assert.match(order, /handleSendToKitchen\(false\)/);
  assert.match(order, /handleSendToKitchen\(true\)/); // Explicitly named reprint action only.
  assert.doesNotMatch(order, /setCheckoutModalOpen|handleCheckoutPaid/);
});

test('guest tabs filter the lines and carry the server totals; only working tables take a moved bill', () => {
  const items = [{ id: 1, total_price: 45000 }, { id: 2, guest_number: 2, total_price: 8000, is_takeaway: true }, { id: 3, guest_number: 2, total_price: 2000 }];
  const shown = tab => guestView(items, 2, tab).flatMap(group => group.items.map(item => item.id));
  assert.deepEqual(shown('all'), [1, 2, 3]);
  assert.deepEqual(guestView(items, 2, 'all').map(group => group.guest), [1, 2]);
  assert.deepEqual([shown(1), shown(2), shown('takeaway'), shown(3)], [[1], [2, 3], [2], []]);
  assert.deepEqual(guestTotals(items), { all: 55000, takeaway: 8000, guests: { 1: 45000, 2: 10000 } });
  assert.deepEqual(guestsWithDishes(items), [1, 2]);
  const tables = [{ id: 1 }, { id: 2 }, { id: 3, status: 'reserved' }, { id: 4, status: 'maintenance' }, { id: 5, is_active: false }, { id: 6, status: 'occupied' }];
  assert.deepEqual(moveTargets(tables, 1).map(table => table.id), [2, 6]);
});

test('reasons, «С собой», guests and several bills go through the hook', () => {
  const read = name => readFileSync(new URL(`../src/pages/waiter/alipos/${name}`, import.meta.url), 'utf8');
  const sheets = read('OrderSheets.jsx');
  assert.match(sheets, /confirmCancelReason\(\{ reason_id: chosen\?\.id \?\? null, reason_comment: comment\.trim\(\) \|\| null \}\)/);
  assert.doesNotMatch(sheets, /disabled={!ready}/); // a dish cut: reason and comment are optional (owner, 2026-12-06)
  assert.match(read('MenuScreen.jsx'), /handleAddItem\(dish, result\.quantity, takeaway, null, note\)/);
  const order = read('OrderScreen.jsx');
  for (const call of ['pickGuest', 'addGuest', 'toggleItemTakeaway', 'startNewTableOrder']) assert.ok(order.includes(call), call);
  const bills = read('TableOrderSheets.jsx');
  for (const call of ['selectTableOrder', 'startNewTableOrder', 'moveOrderToTable']) assert.ok(bills.includes(call), call);
  // Splitting a bill and cancelling a «пречек» belong to the cashier's screens, not the waiter's.
  for (const text of [sheets, order, bills]) assert.doesNotMatch(text, /splitGuestToNewOrder|moveItemGuest|cancelPrecheck/);
});

test('the reasons settings screen saves through its own API and never submits the settings form', () => {
  const text = readFileSync(new URL('../src/pages/admin/CancelReasonsSettings.jsx', import.meta.url), 'utf8');
  assert.match(text, /\/cancel-reasons\/\?include_inactive=true/);
  for (const verb of ['api.post', 'api.patch', 'api.delete']) assert.ok(text.includes(verb), verb);
  assert.equal((text.match(/<button /g) || []).length, (text.match(/<button type="button"/g) || []).length);
  assert.equal((text.match(/event\.key === 'Enter'\) \{ event\.preventDefault\(\)/g) || []).length, 2);
});

test('a dish comment joins the marked ready ones in list order with the typed text', () => {
  const comments = [{ id: 1, text: 'Piyozsiz' }, { id: 2, text: 'Achchiqroq' }, { id: 3, text: 'Muzsiz' }];
  assert.equal(dishNote(comments, [3, 1], ''), 'Piyozsiz, Muzsiz');
  assert.equal(dishNote(comments, [2], '  yaxshi pishsin '), 'Achchiqroq, yaxshi pishsin');
  assert.equal(dishNote(comments, [9], '   '), '');
  const menu = readFileSync(new URL('../src/pages/waiter/alipos/MenuScreen.jsx', import.meta.url), 'utf8');
  // Only comments offered for this dish, read again each time; a note over the server's limit cannot be added.
  assert.match(menu, /dishCommentsFor\(dish\)/);
  assert.match(menu, /loadDishComments\(\)/);
  assert.match(menu, /note\.length > DISH_NOTE_MAX/);
});

test('the comments settings screen saves through its own API and never submits the settings form', () => {
  const text = readFileSync(new URL('../src/pages/admin/DishCommentsSettings.jsx', import.meta.url), 'utf8');
  assert.match(text, /\/dish-comments\/\?include_inactive=true/);
  for (const verb of ['api.post', 'api.patch', 'api.delete', 'category_id']) assert.ok(text.includes(verb), verb);
  assert.equal((text.match(/<button /g) || []).length, (text.match(/<button type="button"/g) || []).length);
  assert.equal((text.match(/event\.key === 'Enter'\) \{ event\.preventDefault\(\)/g) || []).length, 2);
});

