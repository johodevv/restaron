import test from 'node:test';
import assert from 'node:assert/strict';
import { paymentQuery } from '../src/utils/paymentQueries.js';

test('report filters preserve Unicode and literal wildcard characters with a bounded page', () => {
  const values = { restaurantId: 1, startDate: '2026-11-01', endDate: '2026-11-01',
    search: '  ЗАЛ_% & #1 ', waiterSearch: ' ЎЗБЕК ', beforeId: 777 };
  const query = new URLSearchParams(paymentQuery(values));
  assert.equal(query.get('search'), 'ЗАЛ_% & #1');
  assert.equal(query.get('waiter_search'), 'ЎЗБЕК');
  assert.equal(query.get('limit'), '50');
  assert.equal(query.get('before_id'), '777');
});

test('export keeps the filters and drops the page cursor so every matching receipt is exported', () => {
  const query = new URLSearchParams(paymentQuery({ restaurantId: 4, startDate: '2026-10-01',
    endDate: '2026-11-01', search: 'Stol', waiterSearch: 'Ali', beforeId: 5 }, true));
  assert.equal(query.get('restaurant_id'), '4');
  assert.equal(query.get('waiter_search'), 'Ali');
  assert.equal(query.get('search'), 'Stol');
  assert.equal(query.has('limit'), false);
  assert.equal(query.has('before_id'), false);
});
