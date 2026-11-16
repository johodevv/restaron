import test from 'node:test';
import assert from 'node:assert/strict';
import { occupiedDuration, occupiedStart } from '../src/utils/occupiedDuration.js';

test('occupied duration uses UTC with or without suffix, spans days and never goes negative', () => {
  const now=Date.parse('2026-11-01T11:25:00Z');
  assert.deepEqual(occupiedDuration('2026-11-01T10:00:00Z',now),{hours:1,minutes:25,totalMinutes:85});
  assert.deepEqual(occupiedDuration('2026-11-01T10:00:00',now),{hours:1,minutes:25,totalMinutes:85});
  assert.equal(occupiedDuration('2026-10-31T10:00:00+00:00',now).hours,25);
  assert.equal(occupiedDuration('2026-11-02T10:00:00Z',now).totalMinutes,0);
  assert.equal(occupiedDuration(null,now),null);
  assert.equal(occupiedDuration('invalid',now),null);
});

test('the opening timestamp always uses Tashkent, including UTC midnight rollover and old suffix-free values', () => {
  assert.equal(occupiedStart('2026-11-15T22:34:00Z'), '16.11.2026 · 03:34');
  assert.equal(occupiedStart('2026-11-15T22:34:00'), '16.11.2026 · 03:34');
  assert.equal(occupiedStart('2026-11-16T03:34:00+05:00'), '16.11.2026 · 03:34');
  assert.equal(occupiedStart(null), null);
  assert.equal(occupiedStart('invalid'), null);
});
