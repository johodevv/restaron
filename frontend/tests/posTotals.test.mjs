import test from 'node:test';
import assert from 'node:assert/strict';
import { previewOrderTotals } from '../src/utils/posTotals.js';

test('fixed delivery is charged once as items change, zero for an empty draft', () => {
  const delivery = { order_type: 'delivery', service_fee_fixed: 3500, service_fee_percent: 0 };
  for (const subtotal of [10000, 20000]) {
    assert.equal(previewOrderTotals(delivery, subtotal).total, subtotal + 3500);
  }
  assert.equal(previewOrderTotals(delivery, 0).total, 0);
});

test('takeaway remains free, including stale local snapshots', () => {
  assert.equal(previewOrderTotals({ order_type: 'takeaway', service_fee_percent: 12 }, 10000).total, 10000);
});

const items = [{ total_price: 20000 }, { total_price: 10000, is_takeaway: true }];
const order = { order_type: 'dine_in', service_fee_percent: 10, items };

test('«С собой» lines are left out of the service fee unless the order includes them', () => {
  assert.deepEqual(previewOrderTotals(order, 30000), { subtotal: 30000, service_fee_amount: 2000, total: 32000 });
  assert.equal(previewOrderTotals({ ...order, service_fee_takeaway_items: true }, 30000).service_fee_amount, 3000);
  assert.equal(previewOrderTotals({ ...order, service_fee_fixed: 5000 }, 30000).service_fee_amount, 5000);
  assert.equal(previewOrderTotals(order, 10000, [items[1]]).service_fee_amount, 0);
});
