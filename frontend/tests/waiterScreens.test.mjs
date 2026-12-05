import test from 'node:test';
import assert from 'node:assert/strict';
import { readdirSync, readFileSync } from 'node:fs';
import { fileURLToPath } from 'node:url';
import { shouldReturnToTables } from '../src/pages/waiter/waiterNavigation.js';
import { readTillDesign, readWaiterDesign, TILL_DESIGN_KEY, WAITER_DESIGN_KEY } from '../src/pages/waiter/waiterDesign.js';

test('after «На кухню» only a waiter at a table whose order reached the kitchen goes back to the tables', () => {
  const sent = { role: 'waiter', orderType: 'table', ticketCount: 1 };
  assert.equal(shouldReturnToTables(sent), true);
  assert.equal(shouldReturnToTables({ ...sent, ticketCount: 0 }), false, 'saved but no ticket: stay and look');
  assert.equal(shouldReturnToTables({ ...sent, nothingNew: true }), false, 'nothing new: stay');
  assert.equal(shouldReturnToTables({ ...sent, orderType: 'takeaway' }), false);
  for (const role of ['admin', 'cashier', 'developer']) assert.equal(shouldReturnToTables({ ...sent, role }), false, role);
  assert.equal(shouldReturnToTables({ ...sent, adminModes: true }), false, 'the admin till never jumps');
});

function memory(initial = {}) {
  const data = { ...initial };
  return { data, getItem: key => data[key] ?? null, setItem: (key, value) => { data[key] = String(value); } };
}

test('a device keeps the waiter design it was switched to; classic by default', () => {
  assert.equal(readWaiterDesign({ search: '', storage: memory() }), 'classic');
  const storage = memory();
  assert.equal(readWaiterDesign({ search: '?design=alipos', storage }), 'alipos');
  assert.equal(storage.data[WAITER_DESIGN_KEY], 'alipos');
  assert.equal(readWaiterDesign({ search: '', storage }), 'alipos');
  assert.equal(readWaiterDesign({ search: '?design=classic', storage }), 'classic');
  assert.equal(readWaiterDesign({ search: '?design=weird', storage: memory({ [WAITER_DESIGN_KEY]: 'weird' }) }), 'classic');
  const blocked = { getItem() { throw new Error('blocked'); }, setItem() { throw new Error('blocked'); } };
  assert.equal(readWaiterDesign({ search: '?design=alipos', storage: blocked }), 'alipos');
  assert.equal(readWaiterDesign({ search: '', storage: blocked }), 'classic');
});

test('the admin till has its own switch (?till=alipos), kept apart from the waiter one; classic by default', () => {
  const storage = memory();
  assert.equal(readTillDesign({ search: '', storage }), 'classic');
  assert.equal(readTillDesign({ search: '?design=alipos', storage }), 'classic', 'the waiter switch does not move the till');
  assert.equal(readTillDesign({ search: '?till=alipos', storage }), 'alipos');
  assert.equal(storage.data[TILL_DESIGN_KEY], 'alipos');
  assert.equal(storage.data[WAITER_DESIGN_KEY], undefined, 'the till switch leaves the waiter design alone');
  assert.equal(readTillDesign({ search: '', storage: memory({ [WAITER_DESIGN_KEY]: 'alipos' }) }), 'classic');
  assert.equal(readTillDesign({ search: '?till=classic', storage }), 'classic');
  const dashboard = readFileSync(new URL('../src/pages/waiter/WaiterDashboard.jsx', import.meta.url), 'utf8');
  assert.match(dashboard, /pos\.isPrivileged\) return till === 'alipos' \? <AliposTillView/);
});

test('waiter screens never talk to the server themselves: every request goes through pos/useWaiterPos', () => {
  for (const folder of ['classic', 'alipos', 'till']) {
    const dir = new URL(`../src/pages/waiter/${folder}/`, import.meta.url);
    for (const name of readdirSync(fileURLToPath(dir))) {
      const code = readFileSync(new URL(name, dir), 'utf8');
      assert.doesNotMatch(code, /utils\/api['"]|\bfetch\(|createPosMutationQueue|\bapi\./, `${folder}/${name}`);
    }
  }
});
