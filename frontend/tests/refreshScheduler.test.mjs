import test from 'node:test';
import assert from 'node:assert/strict';
import { createRefreshScheduler, KITCHEN_EVENTS } from '../src/utils/refreshScheduler.js';

test('event bursts refresh once; changes during an in-flight request produce one follow-up', async () => {
  let callback, calls = 0, release;
  const pending = new Promise(resolve => { release = resolve; });
  const scheduler = createRefreshScheduler(async () => { calls++; if (calls === 1) await pending; },
    { setTimer: cb => { callback = cb; return 1; }, clearTimer: () => { callback = null; } });
  for (let i = 0; i < 30; i++) scheduler.schedule();
  const first = callback();
  assert.equal(calls, 1);
  callback = null;
  for (let i = 0; i < 30; i++) scheduler.schedule();
  assert.equal(callback, null);
  release(); await first;
  await callback();
  assert.equal(calls, 2);
  scheduler.dispose();scheduler.schedule();
  assert.equal(scheduler.disposed, true);
});

test('kitchen refresh ignores staff calls and print status while observing business changes', () => {
  for (const type of ['call_waiter', 'print_alert', 'print_ok', 'online_stats']) assert.equal(KITCHEN_EVENTS.has(type), false);
  for (const type of ['order_paid', 'order_updated', 'kitchen_ticket', 'order_cancelled']) assert.equal(KITCHEN_EVENTS.has(type), true);
});
