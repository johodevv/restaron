import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { tableFromSavedOrder } from '../src/utils/tableOrderSync.js';
import { createRefreshScheduler } from '../src/utils/refreshScheduler.js';

const table = { id: 1, open_orders_count: 1, active_order_id: 7, active_order_version: 2,
  is_occupied: true, open_bill_total: 33600, deposit_amount: 1000 };
const order = { id: 7, table_id: 1, version: 3, total: 16800, status: 'preparing', waiter_name: 'Waiter' };

test('remote changes use the committed bill total, with deposit, and ignore older versions', () => {
  const fresh = tableFromSavedOrder(table, order);
  assert.equal(fresh.open_bill_total, 16800);
  assert.equal(fresh.open_bill_due, 15800);
  assert.equal(fresh.active_order_version, 3);
  assert.equal(tableFromSavedOrder(fresh, { ...order, version: 2, total: 99999 }), fresh);
  assert.equal(tableFromSavedOrder({ ...table, open_orders_count: 2, active_order_id: null }, order), null);
  assert.equal(tableFromSavedOrder(table, { ...order, id: 8 }), null);
  const closed = tableFromSavedOrder(fresh, { ...order, version: 4, status: 'cancelled' });
  assert.equal(closed.is_occupied, false);
  assert.equal(closed.open_bill_total, null);
  assert.equal(closed.open_orders_count, 0);
});

const source = readFileSync(new URL('../src/pages/waiter/pos/usePosData.js', import.meta.url), 'utf8')
  .replace(/^import .*;\r?\n/gm, '').replace('export function usePosData', 'function usePosData');

async function harness(t, get) {
  const state = [], effects = [], listeners = new Map();
  const useState = initial => { const index = state.length; state.push(initial); return [initial, next => { state[index] = typeof next === 'function' ? next(state[index]) : next; }]; };
  const factory = new Function('useState', 'useRef', 'useCallback', 'useEffect', 'api', 'createRefreshScheduler', 'tableFromSavedOrder', 'confetti', `${source}\nreturn usePosData;`);
  const hook = factory(useState, initial => ({ current: initial }), callback => callback,
    effect => effects.push(effect), { get }, (load, options) => createRefreshScheduler(load, { ...options, delay: 0 }), tableFromSavedOrder, () => {});
  const pos = hook({ restaurantId: 1, user: { role: 'admin' }, showToast() {}, addEventListener(type, callback) {
    if (!listeners.has(type)) listeners.set(type, new Set()); listeners.get(type).add(callback);
    return () => listeners.get(type).delete(callback);
  } });
  const cleanup = effects.map(effect => effect());
  t.after(() => cleanup.forEach(dispose => dispose?.()));
  const wait = () => new Promise(resolve => setTimeout(resolve, 15));
  await wait();
  return { pos, tables: () => state[0], wait,
    emit: event => listeners.get('*')?.forEach(callback => callback(event)) };
}

test('websocket updates a single-bill card synchronously without another HTTP request', async t => {
  const reads = [];
  const h = await harness(t, async path => { reads.push(path); return path.startsWith('/pos/state') ? { tables: [table] } : []; });
  h.emit({ type: 'order_updated', order });
  assert.equal(h.tables()[0].open_bill_total, 16800);
  h.emit({ type: 'order_updated', order: { ...order, version: 2, total: 99999 } });
  h.emit({ type: 'order_updated', order });
  await h.wait();
  assert.equal(h.tables()[0].open_bill_total, 16800);
  assert.equal(reads.filter(path => path.startsWith('/tables/')).length, 0);
  // The local mutation acknowledgement also works without a live connection.
  h.pos.syncSavedOrder({ ...order, version: 4, total: 5000 });
  assert.equal(h.tables()[0].open_bill_total, 5000);
});

test('multiple bills coalesce to one table read and cannot use a stale in-flight aggregate', async t => {
  let finish, reads = 0;
  const multi = { ...table, open_orders_count: 2, active_order_id: null, active_order_version: null };
  const h = await harness(t, async path => {
    if (path.startsWith('/pos/state')) return { tables: [multi] };
    if (path.startsWith('/tables/')) {
      if (++reads === 1) return new Promise(resolve => { finish = resolve; });
      return { ...multi, open_bill_total: 12345 };
    }
    return [];
  });
  h.emit({ type: 'order_updated', order });
  await h.wait();
  h.emit({ type: 'order_updated', order: { ...order, version: 4, total: 5000 } });
  finish({ ...multi, open_bill_total: 99999 });
  await h.wait(); await h.wait();
  assert.equal(h.tables()[0].open_bill_total, 12345);
  assert.equal(reads, 2);
});

test('a periodic snapshot started before a new event cannot roll back the card', async t => {
  let finish, calls = 0;
  const h = await harness(t, async path => {
    if (path.startsWith('/pos/state')) {
      if (++calls === 1) return { tables: [table] };
      return new Promise(resolve => { finish = resolve; });
    }
    return [];
  });
  h.pos.loadInitialData({ includeMenu: false, showLoading: false });
  await h.wait();
  h.emit({ type: 'order_updated', order });
  finish({ tables: [table] });
  await h.wait();
  assert.equal(h.tables()[0].open_bill_total, 16800);
});
