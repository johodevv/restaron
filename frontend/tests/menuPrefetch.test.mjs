import test from 'node:test';
import assert from 'node:assert/strict';
import { prefetchCustomerMenu, takePrefetchedMenu } from '../src/utils/menuPrefetch.js';

function setup(t) {
  const original = Object.fromEntries(['fetch', 'localStorage', 'sessionStorage', 'window'].map(key => [key, globalThis[key]]));
  const calls = [];
  globalThis.localStorage = { getItem: () => null };
  globalThis.sessionStorage = { getItem: () => null, setItem() {} };
  globalThis.window = { location: { protocol: 'http:' }, dispatchEvent() {} };
  globalThis.fetch = async url => {
    calls.push(url);
    return new Response(JSON.stringify([{ id: 1, items: [] }]), { headers: { 'Content-Type': 'application/json' } });
  };
  t.after(() => Object.assign(globalThis, original));
  return calls;
}

test('the menu requested during the QR scan is used once by the menu screen', async t => {
  const calls = setup(t);
  prefetchCustomerMenu(7, 1000);
  prefetchCustomerMenu(7, 1500);
  assert.equal(calls.length, 1);
  assert.match(calls[0], /\/menu\/customer\/7$/);
  assert.deepEqual(await takePrefetchedMenu(7, 2000), [{ id: 1, items: [] }]);
  assert.equal(takePrefetchedMenu(7, 2100), null);
});

test('an old prefetched menu is not shown to the guest', t => {
  setup(t);
  prefetchCustomerMenu(8, 0);
  assert.equal(takePrefetchedMenu(8, 31000), null);
});
