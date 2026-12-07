import test from 'node:test';
import assert from 'node:assert/strict';
import { createServerClock, serverClock } from '../src/utils/serverClock.js';
import { occupiedDuration } from '../src/utils/occupiedDuration.js';
import api from '../src/utils/api.js';

const opened = '2026-12-06T12:07:43Z';
const serverTime = Date.parse('2026-12-06T12:08:43Z');
const headers = time => new Headers({ 'X-RestAron-Time': String(time) });

for (const hours of [5, -5]) test(`new table is one minute old when device differs by ${hours} hours`, () => {
  let tick = 100, wall = serverTime + hours * 3600000;
  const clock = createServerClock({ tick: () => tick, wall: () => wall });
  clock.sync(headers(serverTime), tick);
  assert.equal(occupiedDuration(opened, clock.now()).totalMinutes, 1);
  // Changing the phone's time while the panel is open cannot change the timer.
  wall += 12 * 3600000;
  tick += 60000;
  assert.equal(occupiedDuration(opened, clock.now()).totalMinutes, 2);
});

test('clock sync updates mounted timers and ignores missing, invalid, cached and older replies', () => {
  let tick = 100;
  const clock = createServerClock({ tick: () => tick, wall: () => 0 });
  let updates = 0;
  const unsubscribe = clock.subscribe(() => updates++);
  clock.sync(headers(serverTime), 0, tick);
  assert.equal(updates, 1);
  assert.equal(clock.now(), serverTime + 50);
  tick = 300;
  clock.sync(headers(serverTime + 250), 200, tick);
  assert.equal(clock.now(), serverTime + 300);
  for (const invalid of [new Headers(), headers('bad'), headers(0),
    new Headers({ 'x-restaron-time': String(serverTime + 999999), age: '30' })]) {
    clock.sync(invalid, 300, tick);
  }
  clock.sync(headers(serverTime - 500000), 100, tick); // slower old request
  assert.equal(clock.now(), serverTime + 300);
  clock.sync(headers(serverTime + 5000), 300, tick);
  assert.equal(updates, 2);
  unsubscribe();
  clock.sync(headers(serverTime + 10000), 300, tick);
  assert.equal(updates, 2);
});

test('successful API reads synchronize timers using origin time, not a proxy Date header', async t => {
  const original = { fetch: globalThis.fetch, localStorage: globalThis.localStorage, sessionStorage: globalThis.sessionStorage };
  t.after(() => Object.assign(globalThis, original));
  globalThis.localStorage = { getItem: () => null };
  globalThis.sessionStorage = { getItem: () => '{}' };
  const origin = Date.now() - 5 * 3600000;
  globalThis.fetch = async () => new Response('[]', { headers: {
    'content-type': 'application/json', 'x-restaron-time': String(origin), date: new Date().toUTCString(),
  } });
  assert.deepEqual(await api.get('/tables/?restaurant_id=1'), []);
  assert.ok(Math.abs(serverClock.now() - origin) < 1000);
});
