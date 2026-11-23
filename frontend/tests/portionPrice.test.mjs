import test from 'node:test';
import assert from 'node:assert/strict';
import { parsePortion, portionPrice, portionText } from '../src/utils/portionPrice.js';

test('bread shortcuts, typed quarters and amount entry use the same unit price', () => {
  for (const [input, quantity, amount] of [['0,25', 0.25, 1250], ['0.5', 0.5, 2500], ['1', 1, 5000], ['1.5', 1.5, 7500], ['2', 2, 10000]]) {
    assert.deepEqual(portionPrice(5000, 'quantity', input), { quantity, amount });
  }
  assert.deepEqual(portionPrice(5000, 'amount', '3000'), { quantity: 0.6, amount: 3000 });
  assert.deepEqual(portionPrice(15000, 'amount', '5000'), { quantity: 0.333333333, amount: 5000 });
  assert.equal(portionPrice(10.01, 'quantity', '0.5').amount, 5.01);
});

test('invalid entries cannot be saved, including amounts that cannot be represented', () => {
  for (const value of ['', '0', '-2', '1e2', '1.2.3', '501', '0.0000000001']) {
    assert.equal(portionPrice(5000, 'quantity', value), null);
  }
  assert.equal(portionPrice(0, 'amount', '3000'), null);
  assert.equal(portionPrice(100000000, 'amount', '0.01'), null);
});

test('calculated quantities round-trip through manually edited and returned portions', () => {
  for (const quantity of [0.6, 0.333333333, 0.000000001, 1, 10]) {
    assert.equal(parsePortion(portionText(quantity)), quantity);
  }
  assert.equal(parsePortion('0,6'), 0.6);
  assert.equal(parsePortion('0.0000000001'), null);
});
