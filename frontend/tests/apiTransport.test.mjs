import test from 'node:test';
import assert from 'node:assert/strict';
import api from '../src/utils/api.js';

function setup(t, fetch) {
  const original = Object.fromEntries(['fetch', 'localStorage', 'sessionStorage', 'window'].map(key => [key, globalThis[key]]));
  const saved = new Map();
  globalThis.localStorage = { getItem: () => null };
  globalThis.sessionStorage = { getItem: key => saved.get(key) || null, setItem: (key, value) => saved.set(key, value) };
  globalThis.window = { location: { protocol: 'http:' }, dispatchEvent() {} };
  globalThis.fetch = fetch;
  t.after(() => Object.assign(globalThis, original));
  return saved;
}

test('a transient closed connection retries GET and returns the recovered data', async t => {
  let calls = 0;
  setup(t, async () => {
    if (++calls === 1) throw new TypeError('Failed to fetch');
    return new Response(JSON.stringify({ orders: [1] }), { headers: { 'Content-Type': 'application/json' } });
  });
  assert.deepEqual(await api.get('/orders/'), { orders: [1] });
  assert.equal(calls, 2);
});

test('a checkout connection retry uses the exact same operation key', async t => {
  const keys = [];
  const saved = setup(t, async (url, options) => {
    keys.push(options.headers['Idempotency-Key']);
    if (keys.length === 1) throw new TypeError('Failed to fetch');
    return new Response(JSON.stringify({ paid: true }), { headers: { 'Content-Type': 'application/json' } });
  });
  assert.deepEqual(await api.post('/orders/10/checkout', { cash_amount: 10000 }), { paid: true });
  assert.equal(keys.length, 2);
  assert.ok(keys[0]);
  assert.equal(keys[0], keys[1]);
  assert.deepEqual(JSON.parse(saved.get('restaron_pending_operations')), {});
});

test('an unresolved manual debt keeps its key across a new login for the same user', async t => {
  const keys = [];
  let fail = true;
  const saved = setup(t, async (url, options) => {
    keys.push(options.headers['Idempotency-Key']);
    if (fail) throw new TypeError('Response lost');
    return new Response('{"id":42}', { headers: { 'Content-Type': 'application/json' } });
  });
  let token = 'test.'+btoa(JSON.stringify({ sub:'7', jti:'first' }))+'.signature';
  globalThis.localStorage.getItem = key => key === 'token' ? token : null;
  const body = { customer_name:'Test', customer_phone:'+998900000001', amount:10000 };
  await assert.rejects(api.post('/debts/', body));
  assert.ok(keys[0]);
  assert.equal(new Set(keys).size, 1);
  assert.equal(Object.keys(JSON.parse(saved.get('restaron_pending_operations'))).length, 1);
  token = 'test.'+btoa(JSON.stringify({ sub:'7', jti:'second' }))+'.signature';
  fail = false;
  assert.deepEqual(await api.post('/debts/', body), { id:42 });
  assert.equal(new Set(keys).size, 1);
  assert.deepEqual(JSON.parse(saved.get('restaron_pending_operations')), {});
});

test('an operation without idempotency protection is never retried after an unknown result', async t => {
  let calls = 0;
  setup(t, async () => { calls++; throw new TypeError('Failed to fetch'); });
  await assert.rejects(api.patch('/users/1', { full_name: 'Test' }), error =>
    error.code === 'server_unreachable' && /Natija noma.lum/.test(error.message));
  assert.equal(calls, 1);
});

test('an offline device is reported immediately and a cancelled request is not a timeout', async t => {
  let calls = 0;
  setup(t, async () => { calls++; throw new TypeError('Failed to fetch'); });
  const navigator = Object.getOwnPropertyDescriptor(globalThis, 'navigator');
  Object.defineProperty(globalThis, 'navigator', { configurable: true, value: { onLine: false } });
  t.after(() => navigator ? Object.defineProperty(globalThis, 'navigator', navigator) : delete globalThis.navigator);
  await assert.rejects(api.get('/orders/'), { code: 'client_offline' });
  assert.equal(calls, 1);
  const controller = new AbortController();
  controller.abort();
  await assert.rejects(api.get('/orders/', { signal: controller.signal }), { name: 'AbortError' });
});

test('gateway errors differ from a server response with an explicit cause', async t => {
  setup(t, async url => url.endsWith('/send-to-kitchen')
    ? new Response('<html>Bad Gateway</html>', { status: 502 })
    : Response.json({ detail: 'Bekor qilish tarixi saqlanmadi.' }, { status: 503 }));
  await assert.rejects(api.post('/orders/1/send-to-kitchen', {}), error =>
    error.code === 'gateway_unreachable' && error.status === 502 && /Natija noma.lum/.test(error.message));
  await assert.rejects(api.delete('/orders/1/items/2'), { status: 503, message: 'Bekor qilish tarixi saqlanmadi.' });
});

test('the response body shares the deadline even when headers arrived immediately', async t => {
  t.mock.timers.enable({ apis: ['setTimeout'] });
  let body, signal;
  setup(t, async (url, options) => {
    signal = options.signal;
    return new Response(new ReadableStream({ start(controller) {
      body = controller;
      signal.addEventListener('abort', () => controller.error(new DOMException('Aborted', 'AbortError')), { once: true });
    } }), { headers: { 'Content-Type': 'application/json' } });
  });
  const pending = api.get('/orders/').then(value => ({ value }), error => ({ error }));
  try {
    await new Promise(setImmediate);
    t.mock.timers.tick(15000);
    await new Promise(setImmediate);
    assert.equal(signal.aborted, true, 'headers must not disable the body timeout');
    assert.equal((await pending).error?.isTimeout, true);
  } finally {
    try { body.error(new Error('Test cleanup')); } catch {}
    await pending;
  }
});

test('GET recovers if the connection fails while receiving its body', async t => {
  let calls = 0;
  setup(t, async () => {
    if (++calls === 1) return new Response(new ReadableStream({ start(controller) {
      controller.error(new TypeError('Connection dropped during body'));
    } }), { headers: { 'Content-Type': 'application/json' } });
    return new Response('{"recovered":true}', { headers: { 'Content-Type': 'application/json' } });
  });
  assert.deepEqual(await api.get('/orders/'), { recovered: true });
  assert.equal(calls, 2);
});

test('authenticated CSV requests receive text through the same bounded transport', async t => {
  setup(t, async () => new Response('Chek,Jami\n#1,10000\n', { headers: { 'Content-Type': 'text/csv' } }));
  assert.equal(await api.getText('/stats/payments-export', { timeoutMs: 60000 }), 'Chek,Jami\n#1,10000\n');
});
