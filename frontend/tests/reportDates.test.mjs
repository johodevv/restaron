import test from 'node:test';
import assert from 'node:assert/strict';
import { tashkentDate, reportDateRange } from '../src/utils/reportDates.js';

test('Tashkent reports cross midnight, month and year on the restaurant calendar', () => {
  const previous = process.env.TZ;
  try {
    for (const zone of ['UTC', 'Asia/Tashkent', 'America/Los_Angeles', 'Pacific/Kiritimati']) {
      process.env.TZ = zone;
      for (const [instant, date] of [
        ['2026-10-31T18:59:59Z', '2026-10-31'],
        ['2026-10-31T19:00:00Z', '2026-11-01'],
        ['2026-10-31T19:30:00Z', '2026-11-01'],
        ['2026-10-31T23:59:59Z', '2026-11-01'],
        ['2026-11-01T00:00:00Z', '2026-11-01'],
        ['2026-12-31T19:00:00Z', '2027-01-01'],
      ]) {
        assert.equal(tashkentDate(new Date(instant)), date, `${zone}: ${instant}`);
        assert.deepEqual(reportDateRange('today', new Date(instant)), { start: date, end: date });
        assert.deepEqual(reportDateRange('this_month', new Date(instant)), {
          start: `${date.slice(0, 8)}01`, end: date,
        });
      }
      for (const [instant, date] of [
        ['2026-12-31T19:30:00Z', '2026-12-31'],
        ['2024-02-29T19:30:00Z', '2024-02-29'],
        ['2026-02-28T19:30:00Z', '2026-02-28'],
      ]) assert.deepEqual(reportDateRange('yesterday', new Date(instant)), { start: date, end: date });
    }
  } finally {
    if (previous === undefined) delete process.env.TZ;
    else process.env.TZ = previous;
  }
});
