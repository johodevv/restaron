import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { lineTools, noteParts, restDue, tillGroups, toggleNotePart, typedNumber, categoryTone, waiterOf } from '../src/pages/waiter/till/tillOrderModel.js';

const line = (id, guest, total, extra = {}) => ({ id, guest_number: guest, total_price: total, quantity: 1, sent_quantity: 0, ...extra });

test('one guest: a plain list; several guests: every guest is listed, an empty one too', () => {
  assert.deepEqual(tillGroups([], 1), []);
  assert.deepEqual(tillGroups([line(1, 1, 10)], 1).map(g => [g.guest, g.items.length]), [[null, 1]]);
  const groups = tillGroups([line(1, 1, 10), line(2, 3, 5), line(3, 3, 7)], 3);
  assert.deepEqual(groups.map(g => [g.guest, g.items.map(i => i.id), g.total]), [[1, [1], 10], [2, [], 0], [3, [2, 3], 12]]);
  assert.deepEqual(tillGroups([line(1, 4, 1)], 2).map(g => g.guest), [1, 2, 4], 'a guest above the count is not lost');
});

test('line buttons follow the chosen line, the «пречек» and the role', () => {
  const admin = { role: 'admin' };
  const cashier = { role: 'cashier' };
  const fresh = line(1, 1, 10);
  const sent = line(2, 1, 10, { sent_quantity: 1 });
  const none = lineTools(null, { user: admin });
  assert.ok(Object.values(none).every(value => value === false));
  assert.ok(Object.values(lineTools(fresh, { user: admin, locked: true })).every(value => value === false));
  assert.ok(Object.values(lineTools(fresh, { user: admin, sending: true })).every(value => value === false));
  assert.deepEqual(lineTools(fresh, { user: cashier, guestCount: 2 }),
    { plus: true, minus: true, quantity: true, comment: true, guest: true, takeaway: true, remove: true });
  const kitchen = lineTools(sent, { user: cashier });
  assert.deepEqual([kitchen.minus, kitchen.remove, kitchen.comment, kitchen.takeaway, kitchen.guest, kitchen.plus], [false, false, false, false, false, true]);
  assert.deepEqual([lineTools(sent, { user: admin }).minus, lineTools(sent, { user: admin }).remove], [true, true]);
  const unsaved = lineTools(line('pending:1', 1, 10), { user: admin, guestCount: 2 });
  assert.deepEqual([unsaved.quantity, unsaved.comment, unsaved.guest, unsaved.takeaway], [false, false, false, false]);
  assert.equal(lineTools(fresh, { user: admin, saving: true }).remove, false);
});

test('ready comments go in and out of a dish comment; typed numbers', () => {
  assert.deepEqual(noteParts(' a ,, b '), ['a', 'b']);
  assert.equal(toggleNotePart('', 'Achchiq'), 'Achchiq');
  assert.equal(toggleNotePart('Achchiq', 'Piyozsiz'), 'Achchiq, Piyozsiz');
  assert.equal(toggleNotePart('Achchiq, Piyozsiz', 'Achchiq'), 'Piyozsiz');
  assert.equal(typedNumber('12 500'), 12500);
  assert.equal(typedNumber('7,5', 100), 7.5);
  assert.equal(typedNumber('101', 100), null);
  for (const bad of ['', '-1', '1.234', 'abc']) assert.equal(typedNumber(bad), null, bad);
  assert.deepEqual([0, 5, 6].map(categoryTone), [1, 6, 1]);
  assert.equal(waiterOf({ waiter_id: 3 }, { assigned_waiter_id: 4 }), 3);
  assert.equal(waiterOf(null, { assigned_waiter_id: 4 }), 4);
  assert.equal(waiterOf(null, null), null);
});

test('the rest after an advance is the server’s figure, hidden while a tap is still saving', () => {
  assert.equal(restDue({ advance_amount: 50, amount_due: 290 }, false), 290);
  assert.equal(restDue({ advance_amount: 50, amount_due: 290 }, true), null);
  assert.equal(restDue({ advance_amount: 0, amount_due: 290 }, false), null);
  assert.equal(restDue(null, false), null);
});

const read = name => readFileSync(new URL(`../src/pages/waiter/till/${name}`, import.meta.url), 'utf8');

test('«Назад / На кухню / Оплатить» use the hook; leaving with unsent dishes asks; paying opens the same window', () => {
  const order = read('TillOrder.jsx');
  assert.match(order, /if \(freshCount > 0\) setLeaving\(true\); else leave\(\);/);
  assert.match(order, /handleSendToKitchen\(false\)/);
  assert.match(order, /onClick=\{openCheckout\}/);
  assert.match(order, /canCheckout && <button[^>]*data-testid="till-pay"/);
  // Each window is drawn once: the AliPos ones here, the table transfer (with swapping) stays the classic one.
  assert.match(order, /const sheets = \{ \.\.\.pos, transferModalOpen: false \};/);
  assert.match(read('AliposTillView.jsx'), /inOrder \? \{ \.\.\.pos, weightModalItem: null, sizeModalItem: null, kitchenNoteModalOpen: false, cancelRequest: null \} : pos/);
});

test('«Скидка и действия» offers the O11/O12 actions and nothing is computed on the screen', () => {
  const sheets = read('TillOrderSheets.jsx');
  for (const action of ['setOrderDiscount', 'setOrderPrepayment', 'unmergeTables', 'splitGuestToNewOrder', 'openAccountFee',
    'openTransfer', 'setGuestCount', 'changeTableWaiter', 'editItemNote', 'moveItemGuest', 'handlePrintBill', 'cancelPrecheck']) {
    assert.match(sheets, new RegExp(`\\b${action}\\b`), action);
  }
  assert.match(sheets, /if \(await setOrderDiscount\(discount\)\) onClose\(\);/);
  assert.match(sheets, /money\(activeOrder\.amount_due\)/);
  for (const name of ['TillOrder.jsx', 'TillOrderSide.jsx', 'TillOrderSheets.jsx']) {
    assert.doesNotMatch(read(name), /service_fee_percent\s*\*|total\s*-\s*activeOrder|subtotal\s*\*/, name);
  }
});
