import test from 'node:test';
import assert from 'node:assert/strict';
import { tableDirectory, tablePickerDirectory, normalizeQrBaseUrl, qrAddressKind, resolveQrBaseUrl } from '../src/utils/tableDirectory.js';

const tables = [
  { id: 1, number: 2, room: 'Zal', status: 'occupied', is_active: true },
  { id: 2, number: 12, room: 'Terrassa', status: 'available', is_active: true },
  { id: 3, number: 2, room: 'Terrassa', status: 'reserved', is_active: true },
  { id: 4, number: 61, room: null, status: 'maintenance', is_active: true },
  { id: 5, number: 3, room: 'Zal', status: 'available', is_active: false },
];

test('occupied picker spans zones and includes live occupancy flags, excluding inactive and reserved-only tables', () => {
  const fixture = [...tables,
    { id: 6, number: 2, room: 'Xona', status: 'available', is_occupied: true },
    { id: 7, number: 3, room: 'Xona', status: 'occupied', is_active: false },
    { id: 8, number: 4, room: null, status: 'occupied' },
  ];
  const result = tablePickerDirectory(fixture, 'Terrassa', true);
  assert.deepEqual(result.matches.map(table => table.id), [1, 6, 8]);
  assert.equal(result.occupiedCount, 3);
  assert.deepEqual(result.zoneOptions, tableDirectory(fixture, []).zoneOptions);
});

test('occupied picker count and results update when tables open and close, including an empty result', () => {
  const available = tables.map(table => ({ ...table, status: 'available', is_occupied: false }));
  assert.deepEqual(tablePickerDirectory(available, 'Zal', true).matches, []);
  assert.equal(tablePickerDirectory(available, 'Zal', true).occupiedCount, 0);
  const changed = available.map(table => table.id === 2 ? { ...table, is_occupied: true } : table);
  const result = tablePickerDirectory(changed, 'Zal', true);
  assert.deepEqual(result.matches.map(table => table.id), [2]);
  assert.equal(result.occupiedCount, 1);
});

test('default picker keeps the original zone filtering and all its table statuses', () => {
  const result = tablePickerDirectory(tables, 'Terrassa');
  assert.deepEqual(result.matches, tableDirectory(tables, [], { zone: 'Terrassa' }).matches);
  assert.deepEqual(result.matches.map(table => table.id), [3, 2]);
  assert.equal(result.occupiedCount, 1);
});

test('number search prioritises exact matches and keeps same-number tables in different rooms', () => {
  const result = tableDirectory(tables, [], { query: '#2' });
  assert.deepEqual(result.matches.map(table => table.id), [1, 3, 2]);
  assert.deepEqual(result.groups.map(group => group.label), ['Zal', 'Terrassa']);
});
test('combined room, number and status filters count only the current search', () => {
  const result = tableDirectory(tables, [], { query: '2', zone: 'Terrassa', status: 'reserved' });
  assert.deepEqual(result.matches.map(table => table.id), [3]);
  assert.equal(result.counts.all, 2);
  assert.equal(result.counts.available, 1);
  assert.equal(result.counts.reserved, 1);
});
test('unregistered room names remain separate; no-zone and maintenance are not labelled available', () => {
  const result = tableDirectory(tables, [{ name: 'Zal' }], {});
  assert.deepEqual(result.groups.map(group => group.label), ['Zal', 'Terrassa', 'Zonasiz']);
  assert.equal(result.counts.maintenance, 1);
  assert.equal(result.active.length, 4);
  assert.deepEqual(tableDirectory(tables, [], { zone: '__nozone__' }).matches.map(table => table.id), [4]);
});
test('a persisted public QR domain survives transient server IP changes', () => {
  assert.equal(resolveQrBaseUrl('https://qr.example.test', { public_url: 'http://10.0.0.7:8000' }, 'http://localhost:8000'), 'https://qr.example.test');
  assert.equal(resolveQrBaseUrl('http://127.0.0.1:8000', { public_url: 'https://qr.example.test' }, 'http://localhost:8000'), 'https://qr.example.test');
});
test('QR address classification distinguishes LAN, loopback and temporary tunnels', () => {
  assert.equal(qrAddressKind('http://127.0.0.1:8000'), 'loopback');
  assert.equal(qrAddressKind('http://10.27.63.36:8000'), 'local');
  assert.equal(qrAddressKind('http://172.31.2.3:8000'), 'local');
  assert.equal(qrAddressKind('https://demo.trycloudflare.com'), 'temporary');
  assert.equal(qrAddressKind('https://qr.example.test'), 'public');
  assert.equal(qrAddressKind('javascript:alert(1)'), 'invalid');
});
test('QR addresses reject scripts, credentials, queries and fragments', () => {
  assert.equal(normalizeQrBaseUrl(' https://qr.example.test/ '), 'https://qr.example.test');
  for (const value of ['javascript:alert(1)', 'https://user:password@qr.example.test', 'https://qr.example.test/?table=wrong', 'https://qr.example.test/#test']) assert.throws(() => normalizeQrBaseUrl(value));
});

test('a typed table number finds the table in any zone and puts the exact number first', () => {
  const tables = [
    { id: 1, number: 4, room: 'Zal', status: 'available' },
    { id: 2, number: 14, room: 'Zal', status: 'occupied', is_occupied: true },
    { id: 3, number: 46, room: 'Terrassa', status: 'available' },
    { id: 4, number: 40, room: 'Terrassa', status: 'available', is_active: false },
  ];
  const byNumber = tablePickerDirectory(tables, 'Zal', false, { query: '46' });
  assert.equal(byNumber.searching, true);
  assert.deepEqual(byNumber.matches.map(t => t.id), [3]);
  assert.deepEqual(tablePickerDirectory(tables, 'Terrassa', false, { query: '4' }).matches.map(t => t.id), [1, 2, 3]);
  assert.deepEqual(tablePickerDirectory(tables, 'Zal', false, { query: '  ' }).matches.map(t => t.id), [1, 2]);
  assert.equal(tablePickerDirectory(tables, 'Zal', false, { query: '99' }).matches.length, 0);
});

test('an occupied table opens for every waiter; an empty table being opened stays with that waiter', async () => {
  const { tableHasAccount, tableAccessWarning } = await import('../src/utils/tableDirectory.js');
  assert.equal(tableHasAccount({ open_orders_count: 1 }), true);
  assert.equal(tableHasAccount({ status: 'occupied' }), true);
  assert.equal(tableHasAccount({ status: 'available', open_orders_count: 0, assigned_waiter_id: 7 }), false);
  assert.ok(tableAccessWarning({ assigned_waiter_id: 7, assigned_waiter_name: 'Ali' }, 2).includes('Ali'));
});
