import test from 'node:test';
import assert from 'node:assert/strict';
import { quickReportDates } from '../src/pages/admin/reports/alipos/reportModel.js';
import { reportDateRange } from '../src/utils/reportDates.js';
import { visibleReportWarnings } from '../src/pages/admin/reports/reportWarnings.js';

test('old report shortcuts include full Tashkent days across month and year boundaries', () => {
  const now = new Date('2026-12-31T19:15:00Z');
  assert.deepEqual(quickReportDates('yesterday', now), { from: '2026-12-31T00:00', to: '2027-01-01T00:00' });
  assert.deepEqual(quickReportDates('7d', now), { from: '2026-12-26T00:00', to: '2027-01-02T00:00' });
  assert.deepEqual(quickReportDates('this_month', now), { from: '2027-01-01T00:00', to: '2027-01-02T00:00' });
  assert.deepEqual(quickReportDates('yesterday', new Date('2024-03-01T01:00:00Z')), { from: '2024-02-29T00:00', to: '2024-03-01T00:00' });
  assert.deepEqual(reportDateRange('all', now), { start: '', end: '' });
});

test('removed calculation explanations stay hidden, genuine historical data warnings remain', () => {
  const missing = 'Ayrim eski moliyaviy summalar yo‘q. Tegishli jami nol deb ko‘rsatilmaydi.';
  assert.deepEqual(visibleReportWarnings([
    'Taom savdosi satr narxidan; umumiy chegirma va xizmat ulushi taomga taxminiy taqsimlanmagan.',
    'Kategoriya savdosi taom satrlari summasidan; umumiy chegirma va xizmat alohida hisoblanadi.',
    'Ayrim eski bekor qilishlarda summa qayd etilmagan; bekor summasi to‘liq emas.',
    missing,
  ]), [missing]);
});
