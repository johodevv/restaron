import test from 'node:test';
import assert from 'node:assert/strict';
import { PRINTER_STATES, applyPrinterStatus, blockingPrinters, checkedTime, connectionWarning, describeState, transportOf } from '../src/utils/printerStatus.js';
import { readFileSync } from 'node:fs';

const labels = new Map(JSON.parse(readFileSync(new URL('../src/utils/interfaceLabels.json', import.meta.url), 'utf8'))
  .map(([uz, ru, en]) => [uz, { ru, en }]));

const rows = [
  { slot: 'customer', label: 'Kassa / Mijoz cheki', printer: '10.0.0.5:9100', state: 'ok', blocking: false },
  { slot: 'kitchen1', label: '1-Oshxona', printer: '10.0.0.6:9100', state: 'ok', blocking: false },
  { slot: 'kitchen2', label: '2-Oshxona', printer: null, state: 'unknown', blocking: false },
  { slot: 'bar', label: 'Bar', printer: '10.0.0.5:9100', state: 'ok', blocking: false },
];

test('a websocket status updates every slot on that printer and keeps the slot names', () => {
  const next = applyPrinterStatus(rows, '10.0.0.5:9100',
    { state: 'paper_out', blocking: true, target: '10.0.0.5:9100', label: 'x', slot: 'y' });
  assert.deepEqual(next.map(row => row.state), ['paper_out', 'ok', 'unknown', 'paper_out']);
  assert.equal(next[3].slot, 'bar');
  assert.equal(next[0].label, 'Kassa / Mijoz cheki');
  assert.equal(applyPrinterStatus(rows, undefined, { state: 'ok' }), rows);
  assert.equal(applyPrinterStatus(rows, '10.0.0.5:9100', undefined), rows);
});

test('the till warning lists each blocking physical printer once', () => {
  const next = applyPrinterStatus(rows, '10.0.0.5:9100', { state: 'cover_open', blocking: true });
  assert.deepEqual(blockingPrinters(next).map(row => row.slot), ['customer']);
  assert.deepEqual(blockingPrinters(rows), []);
});

test('every state has a tone and Russian and English texts', () => {
  for (const [state, [text]] of Object.entries(PRINTER_STATES)) {
    assert.ok(['good', 'warn', 'bad', 'idle'].includes(describeState(state).tone), state);
    assert.ok(labels.get(text)?.ru && labels.get(text)?.en, state);
  }
  assert.equal(labels.get(describeState('paper_out').text).ru, 'нет бумаги');
  assert.equal(describeState('something new').text, 'Hali tekshirilmagan');
});

test('check time is shown in Tashkent time', () => {
  assert.equal(checkedTime('2026-12-04T07:05:09+00:00'), '12:05:09');
  assert.equal(checkedTime(null), '—');
  assert.equal(checkedTime('bad'), '—');
});

test('the till printer is expected on USB and the kitchen printers on the network', () => {
  assert.equal(transportOf('192.168.1.201'), 'lan');
  assert.equal(transportOf(' 192.168.1.201:9100 '), 'lan');
  assert.equal(transportOf('XP-Q80A (Copy 1)'), 'usb');
  assert.equal(transportOf('300.1.1.1'), 'usb');
  assert.equal(transportOf(''), null);
  assert.equal(connectionWarning('customer', 'XP-Q80A'), null);
  assert.equal(connectionWarning('kitchen1', '192.168.1.201'), null);
  assert.equal(connectionWarning('kitchen2', ''), null);
  assert.equal(connectionWarning('bar', 'XP-Q80A'), null);
  for (const [slot, value] of [['customer', '192.168.1.5'], ['kitchen1', 'XP-Q80A'], ['kitchen2', 'XP-Q80A']]) {
    const warning = connectionWarning(slot, value);
    assert.ok(labels.get(warning)?.ru && labels.get(warning)?.en, slot);
  }
});
