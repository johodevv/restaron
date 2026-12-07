import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { pickShift, shiftRange, defaultDates, reportPeriodMode } from '../src/pages/admin/reports/alipos/reportModel.js';
import { customPeriod } from '../src/pages/admin/reports/periods.js';

const read = file => readFileSync(new URL(`../src/${file}`, import.meta.url), 'utf8');
const periodCode = read('pages/admin/reports/alipos/reportParts.jsx')
  .split('export function usePeriod(')[1].split('/** The AliPoster period row:')[0];
function periodHook(data) {
  return new Function('useRead', 'useMemo', 'appliedRange', 'pickShift', 'shiftRange', 'reportPeriodMode',
    `return function usePeriod(${periodCode}`)(
    () => ({ data }), fn => fn(), (_kind, dates) => ({ dates, range: dates ? customPeriod(dates.from, dates.to) : null }), pickShift, shiftRange, reportPeriodMode);
}

test('reports open by shift and use the same selected shift for the cancellation feed', () => {
  const stateCode = read('pages/admin/reports/alipos/useReportsState.js').replace(/^import .*;\r?\n/gm, '').replace('export function', 'function');
  const state = new Function('useState', 'readTillDesign', 'useAliposMode', 'DEFAULT_SETTINGS', `${stateCode}; return useReportsState('admin');`)(
    value => [typeof value === 'function' ? value() : value, () => {}], () => 'alipos', () => ['light', () => {}], {});
  assert.equal(state.period, 'shift');
  assert.equal(state.shift, '');
  const shifts = [
    { number: 2, is_open: true, opened_at: '2026-12-06T07:00:00Z', closed_at: null },
    { number: 1, is_open: false, opened_at: '2026-12-05T18:00:00Z', closed_at: '2026-12-06T07:00:00Z' },
  ];
  const usePeriod = periodHook(shifts);
  const selected = { ...state, shift: '1' };
  const final = usePeriod('final', selected, 1, 0);
  const cancellations = usePeriod('cancellations', selected, 1, 0);
  assert.deepEqual(cancellations.range, final.range);
  assert.deepEqual(cancellations.range, { from: shifts[1].opened_at, to: shifts[1].closed_at });
  assert.equal(cancellations.picked.number, 1);
  assert.equal(periodHook(null)('cancellations', selected, 1, 0).range, null, 'do not read unfiltered events while shifts load');
  assert.equal(usePeriod('cancellations', { ...selected, shift: '99' }, 1, 0).range, null);
  const dates = defaultDates('final', new Date('2026-12-06T22:00:00Z'));
  assert.equal(usePeriod('cancellations', { ...selected, period: 'filter', dates }, 1, 0).range.from, '2026-12-07T00:00:00+05:00');
  for (const kind of ['days', 'weekdays', 'weekday-dishes', 'abc-xyz']) {
    const analysis = usePeriod(kind, { ...selected, dates }, 1, 0);
    assert.equal(analysis.mode, 'filter');
    assert.equal(analysis.periodOnly, true);
    assert.equal(analysis.picked, null);
    assert.equal(analysis.range.from, '2026-12-07T00:00:00+05:00');
  }
});
