import test from 'node:test';
import assert from 'node:assert/strict';
import { createPosMutationQueue, projectPosOrder } from '../src/utils/posMutationQueue.js';

const menu = { id: 1, name: 'Non', price: 5000 };
const base = { id: 1, service_fee_percent: 12, items: [{ id: 10, menu_item_id: 1, quantity: 1, unit_price: 5000, total_price: 5000 }] };
const add = () => ({ kind: 'add', menu, quantity: 1 });
const tick = () => new Promise(resolve => setImmediate(resolve));
const deferred = () => { let resolve; const promise = new Promise(done => { resolve = done; }); return { promise, resolve }; };

test('rapid taps are projected immediately, coalesced and retain exact final count', async () => {
  const gate = deferred(), calls = [], views = [];
  const q = createPosMutationQueue({ onChange: (_, order) => views.push(order), execute: async (intent, order) => {
    calls.push(intent.quantity); await gate.promise; return projectPosOrder(order, [intent]);
  } });
  let idle;
  idle = q.enqueue('t:1', base, add(), 'first'); await tick();
  for (let i = 0; i < 20; i++) idle = q.enqueue('t:1', base, add(), `k${i}`);
  assert.equal(views.at(-1).items[0].quantity, 22);
  assert.equal(views.at(-1).total, 123200);
  gate.resolve(); await idle;
  assert.deepEqual(calls, [1, 20]);
  assert.equal(views.at(-1).items[0].quantity, 22);
  // First acknowledgement still has the remaining twenty taps projected.
  assert.equal(views.at(-2).items[0].quantity, 22);
  assert.equal(base.items[0].quantity, 1);
});

test('unknown create result pauses later taps; retry keeps the same key and creates only once', async () => {
  const keys = [], errors = [], views = []; let failed = false, created = 0;
  const cached = new Map();
  const q = createPosMutationQueue({ onChange: (_, order) => views.push(order), onError: error => errors.push(error),
    execute: async (intent, order, key) => {
      keys.push(key);
      if (cached.has(key)) return cached.get(key);
      if (!order) { created++; order = { ...base, items: [] }; }
      const result = projectPosOrder(order, [intent]); cached.set(key, result);
      if (!failed) { failed = true; throw new Error('response lost after commit'); }
      return result;
    } });
  const idle = q.enqueue('t:1', null, add(), 'create-key'); await tick();
  q.enqueue('t:1', null, add(), 'next-key'); await tick();
  assert.equal(keys.length, 1); assert.equal(errors.length, 1); assert.ok(q.error);
  q.retry(); await idle;
  assert.equal(created, 1);
  assert.deepEqual(keys, ['create-key', 'create-key', 'next-key']);
  assert.equal(views.at(-1).items[0].quantity, 2);
});

test('switching tables cannot apply a queued response to another table', async () => {
  const views = [];
  const q = createPosMutationQueue({ onChange: (scope, order) => views.push([scope, order]), execute: async (intent, order) => projectPosOrder(order, [intent]) });
  q.enqueue('a', base, add(), 'a');
  await q.enqueue('b', { ...base, id: 2 }, add(), 'b');
  assert.equal(views.filter(([scope]) => scope === 'a').at(-1)[1].id, 1);
  assert.equal(views.filter(([scope]) => scope === 'b').at(-1)[1].id, 2);
});

test('batches respect API limits and do not merge across a reversal or weighted additions', async () => {
  const calls = [];
  const q = createPosMutationQueue({ onChange() {}, execute: async (intent, order) => { calls.push(intent); return projectPosOrder(order, [intent]); } });
  for (let i = 0; i < 120; i++) q.enqueue('a', base, add(), `k${i}`);
  q.enqueue('a', base, { kind: 'delta', itemId: 10, delta: -1 }, 'minus');
  q.enqueue('a', base, { kind: 'delta', itemId: 10, delta: 1 }, 'plus');
  q.enqueue('a', base, { ...add(), menu: { ...menu, is_weighted: true } }, 'w1');
  await q.enqueue('a', base, { ...add(), menu: { ...menu, is_weighted: true } }, 'w2');
  assert.deepEqual(calls.slice(0, 3).map(i => i.quantity), [50, 50, 20]);
  assert.equal(calls.length, 7);
});

test('weighted preview preserves a manually entered amount when quantity changes', () => {
  const order = { ...base, items: [{ id: 10, is_weighted: true, quantity: 1, unit_price: 120000, manual_price: 180000, total_price: 180000, weight: 1.5 }] };
  const result = projectPosOrder(order, [{ kind: 'delta', itemId: 10, delta: 1 }]);
  assert.equal(result.items[0].quantity, 2);
  assert.equal(result.items[0].total_price, 180000);
});

test('discarding unexecuted intentions releases waiters without sending later jobs', async () => {
  let calls = 0;
  const q = createPosMutationQueue({ onChange() {}, execute: async () => { calls++; throw new Error('offline'); } });
  const idle = q.enqueue('a', base, add(), 'a'); await tick();
  q.enqueue('a', base, add(), 'b'); q.discard(); await idle;
  assert.equal(calls, 1); assert.equal(q.pending, 0); assert.equal(q.error, null);
});

test('half a loaf previews half the price and the matching service fee', () => {
  const projected = projectPosOrder(base, [{ kind: 'delta', itemId: 10, delta: -0.5 }]);
  assert.equal(projected.items[0].quantity, 0.5);
  assert.equal(projected.items[0].total_price, 2500);
  assert.equal(projected.total, 2800);
});

test('a cut with a cancel reason is never merged into a neighbouring minus tap', async () => {
  const gate = deferred(), calls = [];
  const order = { ...base, items: [{ ...base.items[0], quantity: 5, total_price: 25000 }] };
  const q = createPosMutationQueue({ onChange: () => {}, execute: async (intent, current) => {
    calls.push({ delta: intent.delta, reason: intent.reason?.reason_id ?? null }); await gate.promise; return projectPosOrder(current, [intent]);
  } });
  const minus = reason => ({ kind: 'delta', itemId: 10, delta: -1, reason });
  q.enqueue('t:1', order, minus(null), 'a'); await tick();
  q.enqueue('t:1', order, minus(null), 'b');
  q.enqueue('t:1', order, minus({ reason_id: 7 }), 'c');
  const idle = q.enqueue('t:1', order, minus({ reason_id: 8 }), 'd');
  gate.resolve(); await idle;
  assert.deepEqual(calls, [{ delta: -1, reason: null }, { delta: -1, reason: null }, { delta: -1, reason: 7 }, { delta: -1, reason: 8 }]);
});

test('a takeaway tap is its own line and request, never merged into the table line', async () => {
  const gate = deferred(), calls = [], views = [];
  const q = createPosMutationQueue({ onChange: (_, order) => views.push(order), execute: async (intent, current) => {
    calls.push([intent.quantity, !!intent.isTakeaway]); await gate.promise; return projectPosOrder(current, [intent]);
  } });
  const tap = isTakeaway => ({ kind: 'add', menu, quantity: 1, isTakeaway });
  q.enqueue('t:1', base, tap(false), 'a'); await tick();
  q.enqueue('t:1', base, tap(false), 'b');
  q.enqueue('t:1', base, tap(true), 'c');
  const idle = q.enqueue('t:1', base, tap(true), 'd');
  const lines = views.at(-1).items;
  assert.deepEqual(lines.map(line => [line.quantity, !!line.is_takeaway]), [[3, false], [2, true]]);
  gate.resolve(); await idle;
  assert.deepEqual(calls, [[1, false], [1, false], [2, true]]);
});

test('O10: a dish with a comment is its own line and request; the same comment merges', async () => {
  const { normalizeDishNote } = await import('../src/utils/posMutationQueue.js');
  const gate = deferred(), calls = [], views = [];
  const q = createPosMutationQueue({ onChange: (_, order) => views.push(order), execute: async (intent, current) => {
    calls.push([intent.quantity, intent.note || null]); await gate.promise; return projectPosOrder(current, [intent]);
  } });
  const tap = note => ({ kind: 'add', menu, quantity: 1, note: normalizeDishNote(note) });
  q.enqueue('t:1', base, tap(null), 'a'); await tick();
  q.enqueue('t:1', base, tap('  Piyozsiz '), 'b');
  q.enqueue('t:1', base, tap('Piyozsiz'), 'c');
  const idle = q.enqueue('t:1', base, tap('Tuzi   kam'), 'd');
  assert.deepEqual(views.at(-1).items.map(line => [line.quantity, line.special_note ?? null]),
    [[2, null], [2, 'Piyozsiz'], [1, 'Tuzi kam']]);
  assert.equal(new Set(views.at(-1).items.map(line => line.id)).size, 3);
  gate.resolve(); await idle;
  assert.deepEqual(calls, [[1, null], [2, 'Piyozsiz'], [1, 'Tuzi kam']]);
});

test('O10: dish comments are tidied and empty ones mean no comment', async () => {
  const { normalizeDishNote, DISH_NOTE_MAX } = await import('../src/utils/posMutationQueue.js');
  for (const empty of [null, undefined, '', '   ', '\n\t']) assert.equal(normalizeDishNote(empty), null);
  assert.equal(normalizeDishNote(' Piyozsiz,\n tuzi  kam '), 'Piyozsiz, tuzi kam');
  assert.equal(normalizeDishNote('x'.repeat(400)).length, DISH_NOTE_MAX);
});

test('O10: a minus on a commented line finds that line, not the plain one', () => {
  const order = { ...base, items: [
    { id: 10, menu_item_id: 1, quantity: 2, unit_price: 5000, total_price: 10000 },
    { id: 11, menu_item_id: 1, quantity: 1, unit_price: 5000, total_price: 5000, special_note: 'Piyozsiz' },
  ] };
  const projected = projectPosOrder(order, [{ kind: 'delta', itemId: 11, delta: -1, note: 'Piyozsiz' }]);
  assert.deepEqual(projected.items.map(line => [line.id, line.quantity]), [[10, 2]]);
});
