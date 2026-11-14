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
