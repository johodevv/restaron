import test from 'node:test';
import assert from 'node:assert/strict';
import { canDeleteOrderItem, canDecreaseOrderItem, kitchenSentQuantity } from '../src/utils/kitchenPermissions.js';

test('waiter and administrator can remove sent items; cashier stays restricted', () => {
  const item = { quantity: 2, sent_quantity: 2, sent_to_kitchen: true };
  for (const role of ['cashier']) {
    assert.equal(canDeleteOrderItem({ role }, item), false);
    assert.equal(canDecreaseOrderItem({ role }, item), false);
  }
  assert.equal(canDeleteOrderItem({ role: 'waiter' }, item), true);
  assert.equal(canDecreaseOrderItem({ role: 'waiter' }, item), true);
  assert.equal(canDeleteOrderItem({ role: 'admin' }, item), true);
  assert.equal(canDecreaseOrderItem({ role: 'admin' }, item), true);
});

test('unsent additions can be reduced while the sent quantity remains protected', () => {
  const user = { role: 'cashier' };
  assert.equal(canDecreaseOrderItem(user, { quantity: 3, sent_quantity: 2 }), true);
  assert.equal(canDeleteOrderItem(user, { quantity: 3, sent_quantity: 2 }), false);
  assert.equal(canDeleteOrderItem(user, { quantity: 1, sent_quantity: 0 }), true);
});

test('legacy flags, timestamps and prepared counters also protect a kitchen item', () => {
  assert.equal(kitchenSentQuantity({ quantity: 2, sent_to_kitchen: true }), 2);
  assert.equal(kitchenSentQuantity({ quantity: 2, sent_to_kitchen_at: '2026-10-24' }), 2);
  assert.equal(kitchenSentQuantity({ quantity: 3, prepared_quantity: 2 }), 2);
});

test("at another waiter's table a waiter changes only the dishes they added", async () => {
  const { helpsAtTable, ownsOrderLine, canDeleteOrderItem, canDecreaseOrderItem } = await import('../src/utils/kitchenPermissions.js');
  const helper = { id: 2, role: 'waiter' };
  const order = { waiter_id: 1 };
  const own = { quantity: 1, added_by_user_id: 2 };
  const owners = { quantity: 1, added_by_user_id: 1 };
  assert.equal(helpsAtTable(helper, order), true);
  assert.equal(helpsAtTable({ id: 1, role: 'waiter' }, order), false);
  assert.equal(helpsAtTable({ id: 3, role: 'admin' }, order), false);
  assert.equal(ownsOrderLine(helper, order, own), true);
  assert.equal(ownsOrderLine(helper, order, owners), false);
  assert.equal(ownsOrderLine(helper, order, { quantity: 1 }), false);
  assert.equal(canDeleteOrderItem(helper, owners, order) || canDecreaseOrderItem(helper, owners, order), false);
  assert.equal(canDeleteOrderItem(helper, own, order) && canDecreaseOrderItem(helper, own, order), true);
  assert.equal(canDeleteOrderItem({ id: 1, role: 'waiter' }, own, order), true);
});
