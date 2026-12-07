import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { agoText, durationText, guestCallNote, shiftSummary, tableKind, tableScreen, tableWaiterNames } from '../src/pages/waiter/alipos/tableModel.js';
import { normalizeStaffMode } from '../src/pages/waiter/alipos/aliposMode.js';

const now = Date.parse('2026-12-04T15:00:00Z');
const table = (id, extra = {}) => ({ id, number: id, room: 'Диван', status: 'available', is_active: true, ...extra });
const busy = (id, waiter, extra = {}) => table(id, { status: 'occupied', is_occupied: true, assigned_waiter_id: waiter,
  assigned_waiter_name: waiter === 7 ? 'Азиз' : 'Мадина', active_order_id: id * 10, open_orders_count: 1, ...extra });
const tables = [
  busy(1, 7, { open_bill_total: 123200, occupied_since: '2026-12-04T14:55:00' }),
  table(2),
  busy(3, 8, { open_bill_total: 88000 }),
  busy(4, 7, { open_bill_total: 245000, precheck_at: '2026-12-04T14:00:00', precheck_locked: true }),
  table(5, { room: 'Зал', status: 'reserved' }),
  table(6, { room: '', status: 'maintenance' }),
  table(7, { is_active: false }),
];

test('Мои / Все / Свободные are one list grouped by zone', () => {
  const all = tableScreen(tables, { userId: 7, now });
  assert.deepEqual(all.counts, { mine: 2, all: 6, available: 1 });
  assert.deepEqual(all.groups.map(group => [group.label, group.items.map(item => item.id)]),
    [['Диван', [1, 2, 3, 4]], ['Зал', [5]], ['Zonasiz', [6]]]);
  assert.deepEqual(tableScreen(tables, { scope: 'mine', userId: 7, now }).groups.flatMap(group => group.items.map(item => item.id)), [1, 4]);
  assert.deepEqual(tableScreen(tables, { scope: 'available', userId: 7, now }).groups.flatMap(group => group.items.map(item => item.id)), [2]);
  // A typed number looks through every table, whatever pill is chosen.
  assert.deepEqual(tableScreen(tables, { scope: 'mine', userId: 7, now, query: '5' }).groups.flatMap(group => group.items.map(item => item.id)), [5]);
});

test('card colour: пречек orange, mine in the accent, another waiter soft', () => {
  const { mineIds } = tableScreen(tables, { userId: 7, now });
  assert.deepEqual(tables.slice(0, 6).map(item => tableKind(item, mineIds)), ['mine', 'free', 'other', 'pre', 'reserved', 'maintenance']);
  assert.deepEqual(tableWaiterNames(tables[2], now), ['Мадина']);
  assert.deepEqual(tableWaiterNames(tables[1], now), []);
});

test('zone filters combine with mine/free, retain navigation, and search across zones', () => {
  const room = tableScreen(tables, { zone: 'Диван', scope: 'mine', userId: 7, now });
  assert.deepEqual(room.groups.flatMap(group => group.items.map(item => item.id)), [1, 4]);
  assert.deepEqual(room.zones.map(entry => [entry.value, entry.count]), [['Диван', 4], ['Зал', 1], ['__nozone__', 1]]);
  assert.equal(room.zone, 'Диван');
  const empty = tableScreen(tables, { zone: 'Зал', scope: 'available', userId: 7, now });
  assert.deepEqual(empty.groups, []);
  assert.equal(empty.zones.length, 3);
  assert.deepEqual(tableScreen(tables, { zone: '__nozone__', now }).groups[0].items.map(item => item.id), [6]);
  assert.equal(tableScreen(tables, { zone: 'removed', now }).zone, '');
  const search = tableScreen(tables, { zone: 'Диван', scope: 'mine', userId: 7, query: '5', now });
  assert.deepEqual(search.groups.flatMap(group => group.items.map(item => item.id)), [5]);
  assert.equal(search.zone, 'Диван'); // closing search returns to the chosen zone
});

test('«Смена» adds up the open bills of my tables', () => {
  assert.deepEqual(shiftSummary(tables, 7, now), { openTotal: 368200, mine: 2, occupied: 3, total: 6 });
});

test('times are written as short as on the AliPos cards', () => {
  const label = text => text;
  assert.equal(durationText('2026-12-04T14:55:00', now, label), '05 daq');
  assert.equal(durationText('2026-12-04T13:45:00Z', now, label), '1 soat 15 daq');
  assert.equal(durationText(null, now, label), '');
  assert.equal(agoText('2026-12-04T14:59:40', now, label), 'hozirgina');
  assert.equal(agoText('2026-12-04T14:58:00', now, label), '2 daqiqa oldin');
  assert.equal(agoText('2026-12-04T12:00:00', now, label), '3 soat oldin');
});

test('the AliPos screens are light unless the device chose dark, and every colour has both', () => {
  assert.equal(normalizeStaffMode(null), 'light');
  assert.equal(normalizeStaffMode('dark'), 'dark');
  const css = readFileSync(new URL('../src/pages/waiter/alipos/alipos.css', import.meta.url), 'utf8');
  for (const selector of ['.ap[data-ap-accent="green"]', '.ap[data-ap-accent="blue"]', '.ap[data-ap-mode="dark"]',
    '.ap[data-ap-mode="dark"][data-ap-accent="green"]', '.ap[data-ap-mode="dark"][data-ap-accent="blue"]']) {
    assert.ok(css.includes(`${selector} {`), selector);
  }
  const defined = new Set(css.match(/--ap-[a-z]+(?=:)/g));
  for (const [, name] of css.matchAll(/var\((--ap-[a-z]+)\)/g)) assert.ok(defined.has(name) || name === '--ap-swatch', name);
  // Every rule stays inside the new screens, so the classic and guest pages are untouched.
  const selectors = css.replace(/\/\*[\s\S]*?\*\//g, '').match(/[^{}]+(?=\{)/g);
  for (const group of selectors) for (const one of group.split(',')) assert.match(one.trim(), /^(\.ap|\[aria-checked)/, one.trim());
});

test('the standard call sentence is translated, a guest’s own words are kept', () => {
  assert.equal(guestCallNote("Stol #12 da ofitsiant yordami so'ralmoqda"), '');
  assert.equal(guestCallNote('Choy olib keling'), 'Choy olib keling');
  assert.equal(guestCallNote(null), '');
});
