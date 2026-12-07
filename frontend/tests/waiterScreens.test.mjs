import test from 'node:test';
import assert from 'node:assert/strict';
import { readdirSync, readFileSync } from 'node:fs';
import { fileURLToPath } from 'node:url';
import { shouldReturnToTables, isOrderBackToMenu } from '../src/pages/waiter/waiterNavigation.js';

test('Back from a bare order exits towards tables, while a sheet or menu Back remains local', () => {
  const cart = { tab: 'pos', browsing: false, mobile: 'cart', table: 39, overlay: null, dialog: null };
  const menu = { ...cart, mobile: 'menu', overlay: 'old-category' };
  assert.equal(isOrderBackToMenu(cart, menu), true);
  assert.equal(isOrderBackToMenu({ ...cart, overlay: 'bill' }, menu), false);
  assert.equal(isOrderBackToMenu({ ...cart, dialog: 'note' }, menu), false);
  assert.equal(isOrderBackToMenu(menu, { ...menu, overlay: null }), false);
  assert.equal(isOrderBackToMenu(cart, { ...menu, table: 1 }), false);
});
import { readTillDesign, readWaiterDesign, TILL_DESIGN_KEY, WAITER_DESIGN_KEY } from '../src/pages/waiter/waiterDesign.js';

test('after «На кухню» staff returns to tables only when the server accepts a kitchen ticket', () => {
  const sent = { role: 'waiter', orderType: 'table', ticketCount: 1 };
  assert.equal(shouldReturnToTables(sent), true);
  assert.equal(shouldReturnToTables({ ...sent, ticketCount: 0 }), false, 'saved but no ticket: stay and look');
  assert.equal(shouldReturnToTables({ ...sent, nothingNew: true }), false, 'nothing new: stay');
  assert.equal(shouldReturnToTables({ ...sent, orderType: 'takeaway' }), false);
  for (const role of ['admin', 'cashier', 'developer']) assert.equal(shouldReturnToTables({ ...sent, role }), true, role);
  assert.equal(shouldReturnToTables({ ...sent, adminModes: true }), true, 'the admin till also returns to its tables');
  assert.equal(shouldReturnToTables({ ...sent, role: 'chef' }), false);
});

function memory(initial = {}) {
  const data = { ...initial };
  return { data, getItem: key => data[key] ?? null, setItem: (key, value) => { data[key] = String(value); } };
}

test('every device shows the AliPos waiter design; classic only when a device asks for it', () => {
  assert.equal(readWaiterDesign({ search: '', storage: memory() }), 'alipos');
  const storage = memory();
  assert.equal(readWaiterDesign({ search: '?design=classic', storage }), 'classic');
  assert.equal(storage.data[WAITER_DESIGN_KEY], 'classic');
  assert.equal(readWaiterDesign({ search: '', storage }), 'classic', 'the device remembers the old design');
  assert.equal(readWaiterDesign({ search: '?design=alipos', storage }), 'alipos');
  assert.equal(readWaiterDesign({ search: '?design=weird', storage: memory({ [WAITER_DESIGN_KEY]: 'weird' }) }), 'alipos');
  assert.equal(readWaiterDesign({ search: '', storage: memory({ restaron_waiter_design: 'classic' }) }), 'alipos',
    'a classic choice saved while AliPos was opt-in does not hold the device back');
  const blocked = { getItem() { throw new Error('blocked'); }, setItem() { throw new Error('blocked'); } };
  assert.equal(readWaiterDesign({ search: '?design=classic', storage: blocked }), 'classic');
  assert.equal(readWaiterDesign({ search: '', storage: blocked }), 'alipos');
});

test('the admin till shows the AliPos design on every device; its own switch is kept apart from the waiter one', () => {
  const storage = memory();
  assert.equal(readTillDesign({ search: '', storage }), 'alipos');
  assert.equal(readTillDesign({ search: '?design=classic', storage }), 'alipos', 'the waiter switch does not move the till');
  assert.equal(readTillDesign({ search: '?till=classic', storage }), 'classic');
  assert.equal(storage.data[TILL_DESIGN_KEY], 'classic');
  assert.equal(storage.data[WAITER_DESIGN_KEY], undefined, 'the till switch leaves the waiter design alone');
  assert.equal(readTillDesign({ search: '', storage: memory({ [WAITER_DESIGN_KEY]: 'classic' }) }), 'alipos');
  assert.equal(readTillDesign({ search: '', storage: memory({ restaron_till_design: 'classic' }) }), 'alipos');
  assert.equal(readTillDesign({ search: '?till=alipos', storage }), 'alipos');
  const dashboard = readFileSync(new URL('../src/pages/waiter/WaiterDashboard.jsx', import.meta.url), 'utf8');
  assert.match(dashboard, /pos\.isPrivileged\s*\? till === 'alipos' \? <AliposTillView/);
  assert.match(dashboard, /<UnsentOrderExit pos=\{pos\} \/>/);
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
