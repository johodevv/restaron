import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { pickShift, shiftRange, defaultDates, reportPeriodMode } from '../src/pages/admin/reports/alipos/reportModel.js';
import { customPeriod } from '../src/pages/admin/reports/periods.js';
import { createServerClock, serverClock } from '../src/utils/serverClock.js';

const read = file => readFileSync(new URL(`../src/${file}`, import.meta.url), 'utf8');
const periodCode = read('pages/admin/reports/alipos/reportParts.jsx')
  .split('export function usePeriod(')[1].split('/** The AliPoster period row:')[0];
function periodHook(data, clock = serverClock) {
  return new Function('useRead', 'useMemo', 'appliedRange', 'pickShift', 'shiftRange', 'reportPeriodMode', 'serverClock',
    `return function usePeriod(${periodCode}`)(
    () => ({ data }), fn => fn(), (_kind, dates) => ({ dates, range: dates ? customPeriod(dates.from, dates.to) : null }), pickShift, shiftRange, reportPeriodMode, clock);
}

test('open shift report uses server time when the device clock is five hours behind', () => {
  const opened = '2026-12-07T19:00:00Z';
  const serverNow = Date.parse('2026-12-07T19:13:00Z');
  const deviceNow = Date.parse('2026-12-07T14:13:00Z');
  const clock = createServerClock({ tick: () => 100, wall: () => deviceNow });
  clock.sync(new Headers({ 'x-restaron-time': String(serverNow) }), 100, 100);
  const range = shiftRange({ opened_at: opened, closed_at: null }, clock.now());
  assert.ok(Date.parse(range.to) > Date.parse(range.from));
  assert.equal(range.to, '2026-12-07T19:14:00.000Z');
  const deviceWall = Date.now;
  try {
    Date.now = () => deviceNow;
    const usePeriod = periodHook([{ number: 1, is_open: true, opened_at: opened, closed_at: null }], clock);
    const selected = usePeriod('categories', { period: 'shift', shift: '', dates: defaultDates('final', new Date(serverNow)) }, 1, 0);
    assert.equal(selected.range.to, range.to);
    assert.equal(selected.error, '');
  } finally { Date.now = deviceWall; }
  const closed = { opened_at: opened, closed_at: '2026-12-07T19:05:00Z' };
  assert.equal(shiftRange(closed, deviceNow).to, closed.closed_at);
});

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
