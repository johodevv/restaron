import test from 'node:test';
import assert from 'node:assert/strict';
import {
  createConnectionMonitor, reasonForStatus, isLocalHost, LAST_CONTACT_KEY, HEALTH_PATH, EDGE_PATH,
} from '../src/utils/connectionStatus.js';

const flush = () => new Promise(resolve => setImmediate(resolve));

function clock(start = 1_000_000) {
  let t = start, seq = 0;
  const timers = new Map();
  return {
    now: () => t,
    later: (fn, ms) => { const id = ++seq; timers.set(id, { at: t + ms, fn }); return id; },
    cancelLater: id => { timers.delete(id); },
    nextDelay: () => Math.min(...[...timers.values()].map(timer => timer.at - t)),
    async advance(ms) {
      t += ms;
      for (const [id, timer] of [...timers]) {
        if (timer.at <= t) { timers.delete(id); timer.fn(); }
      }
      await flush(); await flush();
    },
  };
}

function memoryStorage(initial = {}) {
  const data = new Map(Object.entries(initial));
  return { getItem: key => (data.has(key) ? data.get(key) : null), setItem: (key, value) => data.set(key, String(value)), data };
}

function monitor({ replies = [], apiBase = 'https://dunyochoyxona.uz', online = () => true, storage = memoryStorage() } = {}) {
  const c = clock();
  const calls = [];
  const queue = [...replies];
  const fetcher = async url => {
    calls.push(url);
    const next = queue.length > 1 ? queue.shift() : queue[0];
    const reply = typeof next === 'function' ? next(url) : next;
    if (reply instanceof Error) throw reply;
    return reply;
  };
  const m = createConnectionMonitor({ fetcher, now: c.now, later: c.later, cancelLater: c.cancelLater, storage, online, apiBase });
  return { m, c, calls, storage };
}

const status = (code, type = 'text/html') => new Response('x', { status: code, headers: { 'Content-Type': type } });
const alive = () => Response.json({ status: 'alive' });
const offline = () => new TypeError('Failed to fetch');

test('statuses map to the reason staff need to hear', () => {
  for (const code of [530, 521, 522, 523]) assert.equal(reasonForStatus(code), 'server_offline');
  assert.equal(reasonForStatus(502), 'server_app_down');
  assert.equal(reasonForStatus(520), 'server_app_down');
  assert.equal(reasonForStatus(503, 'text/html'), 'server_app_down');
  assert.equal(reasonForStatus(504), 'server_slow');
  assert.equal(reasonForStatus(524), 'server_slow');
  // RestAron's own answers (JSON) are never a connection problem.
  assert.equal(reasonForStatus(503, 'application/json'), null);
  assert.equal(reasonForStatus(500, 'application/json'), null);
  assert.equal(reasonForStatus(404), null);
  assert.equal(reasonForStatus(200), null);
});

test('local addresses are told apart from the public domain', () => {
  for (const host of ['localhost', '127.0.0.1', '192.168.1.10', '10.0.0.5', '172.16.4.2', '172.31.0.1', 'kassa.local', '[::1]', 'app.localhost'])
    assert.equal(isLocalHost(host), true, host);
  for (const host of ['dunyochoyxona.uz', '172.32.0.1', '8.8.8.8', '', 'local.uz'])
    assert.equal(isLocalHost(host), false, host);
});

test('the monitor sends nothing until the app starts it', async () => {
  const { m, calls } = monitor({ replies: [alive()] });
  m.noteFailure('server_offline');
  await m.requestCheck();
  assert.equal(calls.length, 0);
  assert.equal(m.getState().reason, 'server_offline');
  m.noteContact();
  assert.equal(m.getState().status, 'ok');
});

test('server PC off: 530 is reported, checked every 5 s, and cleared when it answers', async () => {
  const { m, c, calls, storage } = monitor({ replies: [status(530), status(530), alive()] });
  m.start();
  await m.requestCheck();
  assert.deepEqual([m.getState().status, m.getState().reason], ['down', 'server_offline']);
  assert.equal(calls[0], 'https://dunyochoyxona.uz' + HEALTH_PATH);
  assert.equal(c.nextDelay(), 5000);
  await c.advance(5000);
  assert.equal(m.getState().reason, 'server_offline');
  await c.advance(5000);
  const state = m.getState();
  assert.equal(state.status, 'ok');
  assert.equal(state.restoredAt, c.now());
  assert.equal(storage.data.get(LAST_CONTACT_KEY), String(c.now()));
  assert.equal(calls.length, 3);
  assert.equal(c.nextDelay(), Infinity);  // no polling while the server answers
});

test('server PC on but RestAron stopped: 502 says so, then the reason follows the server', async () => {
  const { m, c } = monitor({ replies: [status(502), status(530)] });
  m.start();
  await m.requestCheck();
  assert.equal(m.getState().reason, 'server_app_down');
  const since = m.getState().since;
  await c.advance(5000);
  assert.equal(m.getState().reason, 'server_offline');
  assert.equal(m.getState().since, since);  // still the same outage
});

test('no answer at all: the Cloudflare edge tells a dead phone from a dead server', async () => {
  const edgeUp = monitor({ replies: [url => (url.endsWith(EDGE_PATH) ? status(200, 'text/plain') : offline())] });
  edgeUp.m.start();
  await edgeUp.m.requestCheck();
  assert.equal(edgeUp.m.getState().reason, 'server_unreachable');
  assert.ok(edgeUp.calls.some(url => url.endsWith(EDGE_PATH)));

  const edgeDown = monitor({ replies: [offline()] });
  edgeDown.m.start();
  await edgeDown.m.requestCheck();
  assert.equal(edgeDown.m.getState().reason, 'device_offline');
});

test('a local address that does not answer means the server PC or the Wi-Fi, not the internet', async () => {
  const { m, calls } = monitor({ apiBase: 'http://192.168.1.10:8000', replies: [offline()] });
  m.start();
  await m.requestCheck();
  assert.equal(m.getState().reason, 'lan_unreachable');
  assert.ok(!calls.some(url => url.endsWith(EDGE_PATH)));
});

test('an offline device is reported at once and a late reply cannot hide it', async () => {
  let isOnline = false;
  const { m, calls } = monitor({ replies: [alive()], online: () => isOnline });
  m.start();
  assert.equal(m.getState().reason, 'device_offline');
  m.noteContact();
  assert.equal(m.getState().status, 'down');
  await m.requestCheck();  // the health reply itself is ignored while the device says offline
  assert.equal(m.getState().reason, 'device_offline');
  isOnline = true;
  await m.requestCheck();
  assert.equal(m.getState().status, 'ok');
  assert.equal(calls.length, 2);
});

test('long outages are checked every 15 s after the first minute', async () => {
  const { m, c } = monitor({ replies: [status(530)] });
  m.start();
  await m.requestCheck();
  for (let i = 0; i < 12; i++) await c.advance(5000);
  assert.equal(c.nextDelay(), 15000);
});

test('many failed requests at once start one check', async () => {
  let release;
  const { m, calls } = monitor({ replies: [() => new Promise(resolve => { release = () => resolve(alive()); })] });
  m.start();
  const checks = [m.requestCheck(), m.requestCheck(), m.requestCheck()];
  await flush();
  assert.equal(calls.length, 1);
  release();
  await Promise.all(checks);
  assert.equal(m.getState().status, 'ok');
});

test('RestAron answering with its own error still counts as contact', async () => {
  const { m } = monitor({ replies: [status(500, 'application/json')] });
  m.start();
  m.noteFailure('server_slow');
  await m.requestCheck();
  assert.equal(m.getState().status, 'ok');
});

test('last contact time is saved at most every 15 s and read back by the next page', async () => {
  const storage = memoryStorage({ [LAST_CONTACT_KEY]: '123' });
  const { m, c } = monitor({ storage, replies: [alive()] });
  assert.equal(m.getState().lastContactAt, 123);
  m.noteContact();
  const first = storage.data.get(LAST_CONTACT_KEY);
  assert.equal(first, String(c.now()));
  await c.advance(1000);
  m.noteContact();
  assert.equal(storage.data.get(LAST_CONTACT_KEY), first);
  await c.advance(15000);
  m.noteContact();
  assert.equal(storage.data.get(LAST_CONTACT_KEY), String(c.now()));
  m.noteFailure('server_offline');
  assert.equal(m.getState().lastContactAt, c.now());
});

test('browser online/offline events drive the state', async t => {
  const handlers = {};
  const original = globalThis.window;
  globalThis.window = { addEventListener: (name, fn) => { handlers[name] = fn; }, removeEventListener: name => { delete handlers[name]; } };
  t.after(() => { globalThis.window = original; });
  const { m, calls } = monitor({ replies: [alive()] });
  m.start();
  handlers.offline();
  assert.equal(m.getState().reason, 'device_offline');
  handlers.online();
  await flush(); await flush();
  assert.equal(m.getState().status, 'ok');
  assert.equal(calls.length, 1);
  m.stop();
  assert.equal(handlers.online, undefined);
});
