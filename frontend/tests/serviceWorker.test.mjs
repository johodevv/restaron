import test from 'node:test';
import assert from 'node:assert/strict';
import vm from 'node:vm';
import { readFileSync } from 'node:fs';
import { registerServiceWorker } from '../src/utils/serviceWorker.js';

function fakeContainer() {
  const calls = [];
  const unregistered = [];
  return {
    calls, unregistered,
    register: async (url, options) => { calls.push([url, options]); return { scope: options.scope }; },
    getRegistrations: async () => [{ unregister: async () => unregistered.push('a') }, { unregister: async () => unregistered.push('b') }],
  };
}
const page = (secure = true) => ({ isSecureContext: secure, document: { readyState: 'complete' }, addEventListener() {} });

test('the production app registers the page guard at the site root', async () => {
  const container = fakeContainer();
  await registerServiceWorker({ env: { PROD: true }, nav: { serviceWorker: container }, win: page() });
  assert.deepEqual(container.calls, [['/sw.js', { scope: '/' }]]);
});

test('development builds and plain-http LAN addresses do not register it', async () => {
  const container = fakeContainer();
  await registerServiceWorker({ env: { PROD: false }, nav: { serviceWorker: container }, win: page() });
  await registerServiceWorker({ env: { PROD: true }, nav: { serviceWorker: container }, win: page(false) });
  await registerServiceWorker({ env: { PROD: true }, nav: {}, win: page() });
  assert.equal(container.calls.length, 0);
});

test('VITE_SERVICE_WORKER=off removes it from devices that already have it', async () => {
  const container = fakeContainer();
  await registerServiceWorker({ env: { PROD: true, VITE_SERVICE_WORKER: 'off' }, nav: { serviceWorker: container }, win: page() });
  assert.equal(container.calls.length, 0);
  assert.deepEqual(container.unregistered, ['a', 'b']);
});

// ---- public/sw.js itself, run in a sandbox with a fake browser around it ----

function loadWorker({ network, saved = '<html lang="uz" data-reason="" data-status="">saved</html>' } = {}) {
  const listeners = {};
  const cache = new Map(saved === null ? [] : [['/offline.html', saved]]);
  const requests = [];
  const sandbox = {
    URL, Request, Response, Headers, Set, Date, Promise, console,
    caches: {
      open: async () => ({
        add: async request => { requests.push(['save', new URL(request.url, 'https://dunyochoyxona.uz').pathname]); },
        match: async key => (cache.has(key) ? new Response(cache.get(key)) : undefined),
      }),
      keys: async () => [],
      delete: async () => true,
    },
    fetch: async request => { requests.push(['fetch', new URL(request.url).pathname]); return network(request); },
  };
  sandbox.self = {
    location: new URL('https://dunyochoyxona.uz/sw.js'),
    registration: {},
    clients: { claim: async () => {} },
    skipWaiting: async () => {},
    addEventListener: (name, fn) => { listeners[name] = fn; },
  };
  vm.runInNewContext(readFileSync(new URL('../public/sw.js', import.meta.url), 'utf8'), sandbox);
  const navigate = async (path, { mode = 'navigate', method = 'GET' } = {}) => {
    let answer = null;
    const request = { url: 'https://dunyochoyxona.uz' + path, mode, method };
    listeners.fetch({ request, preloadResponse: Promise.resolve(undefined), respondWith: p => { answer = p; }, waitUntil() {} });
    return answer && (await answer);
  };
  return { navigate, requests };
}

test('a page that loads is returned exactly as the server sent it', async () => {
  const original = new Response('<html>app</html>', { headers: { 'Content-Type': 'text/html' } });
  const { navigate } = loadWorker({ network: () => original });
  assert.equal(await navigate('/'), original);
});

test('Cloudflare 1033 (530) and a stopped RestAron (502) get our page with the reason', async () => {
  const cf = status => new Response('<html>cloudflare</html>', { status, headers: { 'Content-Type': 'text/html' } });
  for (const [status, reason] of [[530, 'server_offline'], [502, 'server_app_down'], [524, 'server_slow']]) {
    const { navigate } = loadWorker({ network: () => cf(status) });
    const response = await navigate('/?table=abc');
    const html = await response.text();
    assert.equal(response.status, 200);
    assert.match(html, new RegExp(`data-reason="${reason}"`));
    assert.match(html, new RegExp(`data-status="${status}"`));
  }
});

test('no answer at all is handed to the page as a network problem', async () => {
  const { navigate } = loadWorker({ network: () => { throw new TypeError('Failed to fetch'); } });
  assert.match(await (await navigate('/')).text(), /data-reason="network"/);
});

test('API calls, files and non-page requests are never answered by the worker', async () => {
  const { navigate } = loadWorker({ network: () => new Response('{}', { status: 530 }) });
  assert.equal(await navigate('/api/v1/orders/', { mode: 'cors' }), null);
  assert.equal(await navigate('/assets/app.js', { mode: 'no-cors' }), null);
  assert.equal(await navigate('/', { method: 'POST' }), null);
  // An API address opened as a page goes to the network as is, even when it fails.
  assert.equal((await navigate('/api/v1/reports/x.pdf')).status, 530);
});

test('RestAron answering with its own JSON error is not mistaken for an outage', async () => {
  const { navigate } = loadWorker({ network: () => Response.json({ detail: 'x' }, { status: 503 }) });
  assert.equal((await navigate('/')).status, 503);
});

test('when the saved page was cleared, a minimal bilingual page is still shown', async () => {
  const { navigate } = loadWorker({ network: () => new Response('x', { status: 530 }), saved: null });
  const html = await (await navigate('/')).text();
  assert.match(html, /Server bilan aloqa yo'q/);
  assert.match(html, /data-reason="server_offline"/);
});
