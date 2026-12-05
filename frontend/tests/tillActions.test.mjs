import test from 'node:test';
import assert from 'node:assert/strict';
import { readdirSync, readFileSync } from 'node:fs';
import { fileURLToPath } from 'node:url';

// O11: the actions the AliPos till (S10/S11) calls live in the shared hook, so the screen never talks to the server.
const hook = readFileSync(new URL('../src/pages/waiter/pos/useWaiterPos.js', import.meta.url), 'utf8');
const body = name => {
  const start = hook.indexOf(`const ${name} = `);
  assert.ok(start >= 0, name);
  const end = hook.indexOf('\n  };\n', start);
  return hook.slice(start, end > 0 ? end : undefined);
};
const returned = hook.slice(hook.lastIndexOf('return {'));

test('the hook hands the till its O11 actions', () => {
  for (const name of ['assignmentWaiters', 'cancelOrder', 'cancelTableOrder', 'cancellingOrderId', 'changeTableWaiter',
    'changingWaiter', 'editItemNote', 'favoriteItems', 'loadAssignmentWaiters', 'setGuestCount', 'cancelReasons', 'loadCancelReasons',
    'savingMoney', 'setOrderDiscount', 'setOrderPrepayment', 'unmergeTables']) {
    assert.match(returned, new RegExp(`\\b${name}\\b`), name);
  }
});

test('a whole bill is cancelled only by admin or cashier, with a reason, after the saving queue', () => {
  const cancel = body('cancelOrder');
  assert.match(cancel, /!isPrivileged/);
  assert.match(cancel, /!reason\?\.reason_id/);
  assert.match(cancel, /await orderQueueRef\.current;\s*await api\.patch\(`\/orders\/\$\{order\.id\}\/status`, \{ status: 'cancelled', reason_id: reason\.reason_id, note: reason\.reason_comment \|\| null \}\)/);
  assert.match(cancel, /loadInitialData\(\)/);
  // From a table card: only when the table has exactly one bill.
  assert.match(body('cancelTableOrder'), /if \(!table\?\.active_order_id\)/);
});

test('changing the waiter goes through the table assignment and is closed to waiters', () => {
  const change = body('changeTableWaiter');
  assert.match(change, /!isPrivileged/);
  assert.match(change, /api\.post\(`\/tables\/\$\{table\.id\}\/assignment`, \{ waiter_id: waiterId \?\? null \}\)/);
  assert.match(body('loadAssignmentWaiters'), /\/tables\/waiters\?restaurant_id=\$\{restaurantId\}/);
});

test('a comment is edited only on a saved line the kitchen does not have, cleaned like a new dish comment', () => {
  const edit = body('editItemNote');
  assert.match(edit, /startsWith\('pending:'\)/);
  assert.match(edit, /precheckBlocked\(\)/);
  assert.match(edit, /kitchenSentQuantity\(item\) > 0/);
  assert.match(edit, /normalizeDishNote\(text\)/);
  assert.match(edit, /\/items\/\$\{item\.id\}\/note`, \{ special_note: note \}/);
});

test('the guest count is set at once within 1–50 and the chosen guest stays inside it', () => {
  const set = body('setGuestCount');
  assert.match(set, /next >= 1 && next <= 50/);
  assert.match(set, /\/guests`, \{ guest_count: next \}/);
  assert.match(set, /if \(activeGuest > next\) setActiveGuest\(next\)/);
  assert.match(set, /guestTab > next\) setGuestTab\('all'\)/);
});

test('«Избранное» is the dishes the admin marked featured', () => {
  assert.match(hook, /const favoriteItems = allItems\.filter\(item => item\.is_featured\);/);
});

test('cancelling a bill and changing its waiter stay off the waiter phone screens', () => {
  for (const folder of ['alipos', 'classic']) {
    const dir = new URL(`../src/pages/waiter/${folder}/`, import.meta.url);
    for (const name of readdirSync(fileURLToPath(dir))) {
      const code = readFileSync(new URL(name, dir), 'utf8');
      assert.doesNotMatch(code, /\bcancelOrder\b|cancelTableOrder|changeTableWaiter|setOrderDiscount|setOrderPrepayment|unmergeTables/, `${folder}/${name}`);
    }
  }
});

test('O12 money actions are the till’s alone and wait for the saving queue', () => {
  const action = body('moneyAction');
  assert.match(action, /!isPrivileged/);
  assert.match(action, /busyForOrders\(\)/);
  assert.match(action, /await orderQueueRef\.current;\s*const result = await request\(order\)/);
  assert.match(action, /if \(selectionKeyRef\.current === scope\) done\(result\)/);
});

test('discount, prepayment and splitting tables use their own endpoints', () => {
  const discount = body('setOrderDiscount');
  assert.match(discount, /precheckBlocked\(\)/);
  assert.match(discount, /discount\?\.percent != null \? \{ percent: Number\(discount\.percent\) \} : \{ amount: Number\(discount\?\.amount\) \|\| 0 \}/);
  assert.match(discount, /api\.put\(`\/orders\/\$\{order\.id\}\/discount`, body\)/);
  const prepayment = body('setOrderPrepayment');
  assert.match(prepayment, /api\.put\(`\/orders\/\$\{order\.id\}\/prepayment`, \{ amount: Math\.max\(0, Number\(amount\) \|\| 0\) \}/);
  assert.match(prepayment, /deposit_amount: updated\.advance_amount/);
  const unmerge = body('unmergeTables');
  assert.match(unmerge, /api\.post\(`\/orders\/\$\{order\.id\}\/unmerge`, \{\}\)/);
  assert.match(unmerge, /afterOrderSplit\(result\)/);
});

test('the payment window still takes the discount from the order and shows the advance', () => {
  const checkout = readFileSync(new URL('../src/components/CheckoutModal.jsx', import.meta.url), 'utf8');
  assert.match(checkout, /setDiscountAmount\(order\?\.discount \? String\(order\.discount\) : ''\)/);
  assert.match(checkout, /originalTotal - discount - advance/);
});
