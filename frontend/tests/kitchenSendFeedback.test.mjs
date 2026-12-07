import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { shouldReturnToTables } from '../src/pages/waiter/waiterNavigation.js';
import { latestOrder } from '../src/utils/orderSync.js';

// Exercise the real hook's async action without mounting a browser or a printer.
const source = readFileSync(new URL('../src/pages/waiter/pos/useKitchenSend.js', import.meta.url), 'utf8')
  .replace(/^import .*;\r?\n/gm, '').replace('export function useKitchenSend', 'function useKitchenSend');
const makeHook = new Function('api', 'useState', 'useRef', 'useEffect', 'shouldReturnToTables', 'latestOrder', 'tableDisplayName', 'setTimeout', 'setInterval', 'clearInterval', `${source}\nreturn useKitchenSend;`);
const order = { id: 42, items: [{ id: 7, quantity: 1, sent_quantity: 1 }] };

function fixture(post) {
  const notices = [];
  const calls = [];
  const returned = [];
  const notifications = [];
  const refreshes = [];
  const ctx = {
    activeOrder: order, activeOrderRef: { current: order }, mountedRef: { current: true },
    selectionKey: 'table:8', selectionKeyRef: { current: 'table:8' },
    feeSaveLock: { current: false }, browsingTablesRef: { current: false }, orderType: 'table',
    orderQueueRef: { current: Promise.resolve() }, mutationQueueRef: { current: {} },
    setKitchenEditNotice: value => notices.push(value),
    kitchenNote: 'First round only',
    setKitchenNote: value => { ctx.kitchenNote = typeof value === 'function' ? value(ctx.kitchenNote) : value; },
    showToast: (...args) => notifications.push(args),
    user: { role: 'admin' }, useAdminOrderModes: true, selectedTable: { id: 8 },
    label: text => text, ui: text => text, fetchVersionRef: { current: 0 },
    setActiveOrder: value => { ctx.activeOrderRef.current = value; },
    setOrderLoading: () => {}, setOrders: update => update([order]),
    setBrowsingTables: value => returned.push(value),
    loadInitialData: options => refreshes.push(options),
  };
  const hook = makeHook({ post: async (...args) => { calls.push(args); return post(); } },
    initial => [typeof initial === 'function' ? initial() : initial, () => {}],
    initial => ({ current: initial }), () => {}, shouldReturnToTables, latestOrder, () => 'Zal 8', () => 0, () => 0, () => {})(ctx);
  return { ctx, calls, notices, returned, notifications, refreshes, send: hook.handleSendToKitchen };
}

test('no new dishes: one request, inline feedback, no automatic reprint', async () => {
  const f = fixture(() => ({ nothing_new: true }));
  await f.send(false);
  assert.equal(f.calls.length, 1);
  assert.equal(f.calls[0][0], '/orders/42/send-to-kitchen?pos=true');
  assert.equal(f.notices.length, 1);
  assert.equal(f.notices[0].scope, 'table:8');
  assert.match(f.notices[0].message, /Yangi taom yo‘q/);
  assert.deepEqual(f.notifications, []);
  assert.deepEqual(f.returned, []);
});

test('an in-flight send cannot be duplicated by double-clicking', async () => {
  let resolve;
  const result = new Promise(done => { resolve = done; });
  const f = fixture(() => result);
  const first = f.send(false);
  await Promise.resolve();
  await f.send(false);
  resolve({ nothing_new: true });
  await first;
  assert.equal(f.calls.length, 1);
});

test('a late empty-send response cannot show feedback on a different table', async () => {
  let resolve;
  const result = new Promise(done => { resolve = done; });
  const f = fixture(() => result);
  const pending = f.send(false);
  f.ctx.selectionKeyRef.current = 'table:9';
  resolve({ nothing_new: true });
  await pending;
  assert.deepEqual(f.notices, []);
});

test('admin and waiter return to the table list after a queued kitchen ticket', async () => {
  for (const role of ['admin', 'waiter']) {
    const f = fixture(() => ({ order, tickets: [{ job_id: 99 }] }));
    f.ctx.user.role = role;
    f.ctx.useAdminOrderModes = role === 'admin';
    await f.send(false);
    assert.deepEqual(f.returned, [true], role);
    assert.equal(f.calls.length, 1);
    assert.deepEqual(f.refreshes, [{ includeMenu: false, showLoading: false }]);
  }
});

test('failed or unrouted kitchen sends keep the order open', async () => {
  for (const post of [() => { throw new Error('Network unavailable'); }, () => ({ order, tickets: [] })]) {
    const f = fixture(post);
    await f.send(false);
    assert.deepEqual(f.returned, []);
    assert.equal(f.notifications.length, 1);
  }
});

test('a late kitchen acceptance cannot pull staff away from a different table', async () => {
  let resolve;
  const result = new Promise(done => { resolve = done; });
  const f = fixture(() => result);
  const pending = f.send(false);
  f.ctx.selectionKeyRef.current = 'table:9';
  resolve({ order, tickets: [{ job_id: 99 }] });
  await pending;
  assert.deepEqual(f.returned, []);
  assert.equal(f.ctx.kitchenNote, 'First round only');
});

test('a successful send clears the round note, while a failed or empty send keeps it', async () => {
  const f = fixture(() => ({ order: { ...order, kitchen_note: null }, tickets: [{ job_id: 99 }] }));
  await f.send(false);
  assert.equal(f.ctx.kitchenNote, '');
  for (const response of [() => ({ nothing_new: true }), () => { throw new Error('Offline'); }]) {
    const failed = fixture(response);
    await failed.send(false);
    assert.equal(failed.ctx.kitchenNote, 'First round only');
  }
});

test('a new unsaved note typed during the request is preserved', async () => {
  let resolve;
  const result = new Promise(done => { resolve = done; });
  const f = fixture(() => result);
  const sending = f.send(false);
  // Real ctx holds the render's original value; the React state can change.
  let currentDraft = 'Next round draft';
  f.ctx.setKitchenNote = update => { currentDraft = update(currentDraft); };
  resolve({ order: { ...order, kitchen_note: null }, tickets: [{ job_id: 99 }] });
  await sending;
  assert.equal(currentDraft, 'Next round draft');
});
