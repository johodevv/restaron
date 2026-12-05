import test from 'node:test';
import assert from 'node:assert/strict';
import api from '../src/utils/api.js';
import { connectionMonitor } from '../src/utils/connectionStatus.js';

function setup(t, fetch) {
  const original = Object.fromEntries(['fetch', 'localStorage', 'sessionStorage', 'window'].map(key => [key, globalThis[key]]));
  const saved = new Map();
  globalThis.localStorage = { getItem: () => null };
  globalThis.sessionStorage = { getItem: key => saved.get(key) || null, setItem: (key, value) => saved.set(key, value) };
  globalThis.window = { location: { protocol: 'https:' }, dispatchEvent() {} };
  globalThis.fetch = fetch;
  t.after(() => Object.assign(globalThis, original));
}

const cloudflare = status => new Response('<html>Cloudflare</html>', { status, headers: { 'Content-Type': 'text/html', 'cf-ray': 'test' } });

test('a Cloudflare 1033 page names the server computer, and a later reply clears it', async t => {
  let reply = cloudflare(530);
  setup(t, async () => reply);
  await assert.rejects(api.get('/tables/'), error =>
    error.code === 'gateway_unreachable' && error.reason === 'server_offline' && error.status === 530 &&
    /Server kompyuteri bilan aloqa yo'q/.test(error.message));
  assert.deepEqual([connectionMonitor.getState().status, connectionMonitor.getState().reason], ['down', 'server_offline']);
  reply = Response.json([]);
  assert.deepEqual(await api.get('/tables/'), []);
  assert.equal(connectionMonitor.getState().status, 'ok');
});

test('a tunnel 502 says the program stopped and keeps the unknown-result warning for writes', async t => {
  setup(t, async () => cloudflare(502));
  await assert.rejects(api.post('/orders/1/send-to-kitchen', {}), error =>
    error.reason === 'server_app_down' && /JavaPos dasturi javob bermayapti/.test(error.message) &&
    /Natija noma.lum/.test(error.message));
  assert.equal(connectionMonitor.getState().reason, 'server_app_down');
  connectionMonitor.noteContact();
});

test("RestAron's own error is contact, not a lost connection", async t => {
  setup(t, async () => Response.json({ detail: 'Qarz tarixi saqlanmadi. Qayta urining.' }, { status: 503 }));
  connectionMonitor.noteFailure('server_offline');
  await assert.rejects(api.post('/debts/', {}), { status: 503 });
  assert.equal(connectionMonitor.getState().status, 'ok');
});

test('a refusal that carries details reads as its sentence, not as JSON', async t => {
  const message = "Smena yopilmadi: 9 ta to'lanmagan buyurtma bor. Avval ularning hisobini yoping yoki bekor qiling, keyin Z-hisobotni qayta bosing.";
  setup(t, async () => Response.json({ detail: { error_code: 'OPEN_UNPAID_ORDERS_EXIST', message, open_orders_count: 9 } }, { status: 400 }));
  await assert.rejects(api.post('/receipts/shift-report', {}), error => error.message === message && error.response.data.detail.open_orders_count === 9);
});
