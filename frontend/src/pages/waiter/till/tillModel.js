import { NO_ZONE, tablePickerDirectory, tableStatus, tableZone } from '../../../utils/tableDirectory.js';
import { occupiedStart } from '../../../utils/occupiedDuration.js';
import { isBusy } from '../alipos/tableModel.js';

/** What the AliPos till «Столы» screen shows. Display only: no request, no calculation of bills. */

export const TILL_SCOPES = ['all', 'open', 'mine', 'free'];

const sumOpen = tables => tables.reduce((sum, table) => sum + (isBusy(table) ? Number(table.open_bill_total) || 0 : 0), 0);

/**
 * Tables grouped by zone for the chosen filter. A typed number searches every table, whatever the zone and
 * filter. Zone tabs always count the whole zone, so they do not change when the filter does.
 */
export function tillScreen(tables, { scope = 'all', zone = null, userId, now = Date.now(), query = '' } = {}) {
  const view = tablePickerDirectory(tables, '', false, { scope: 'all', userId, now, query });
  const everything = tablePickerDirectory(tables, '', false, { scope: 'all', userId, now });
  const inZone = value => table => value === NO_ZONE ? !tableZone(table) : tableZone(table) === value;
  const mine = new Set(tablePickerDirectory(tables, '', false, { scope: 'mine', userId, now }).matches.map(table => table.id));
  const free = new Set(tablePickerDirectory(tables, '', false, { scope: 'available', userId, now }).matches.map(table => table.id));
  const keep = { all: () => true, open: isBusy, mine: table => mine.has(table.id), free: table => free.has(table.id) }[scope] || (() => true);

  const zones = everything.zoneOptions.map(({ value, label }) => {
    const items = everything.active.filter(inZone(value));
    return { value, label, total: items.length, occupied: items.filter(isBusy).length };
  });
  // A zone that has gone (renamed, emptied) must not leave the screen empty.
  const chosen = zones.some(entry => entry.value === zone) ? zone : null;
  const matches = view.searching ? view.matches : view.matches.filter(keep).filter(chosen == null ? () => true : inZone(chosen));
  const groups = zones.map(entry => {
    const all = everything.active.filter(inZone(entry.value));
    return { ...entry, sum: sumOpen(all), items: matches.filter(inZone(entry.value)) };
  }).filter(entry => entry.items.length);

  return {
    zones,
    zone: chosen,
    groups,
    searching: view.searching,
    occupied: everything.active.filter(isBusy).length,
    total: everything.active.length,
    openTotal: sumOpen(everything.active),
    counts: { all: everything.active.length, open: everything.active.filter(isBusy).length, mine: mine.size, free: free.size },
  };
}

/** Card colour: «Пречек» orange, any other busy table in the accent colour. */
export function tillKind(table) {
  if (tableStatus(table) === 'maintenance') return 'maintenance';
  if (isBusy(table)) return table.precheck_locked ? 'pre' : 'busy';
  return tableStatus(table) === 'reserved' ? 'reserved' : 'free';
}

/** «04.12 19:47»: when the table's first bill was opened. */
export function openedShort(since) {
  const full = occupiedStart(since);
  return full ? full.replace(/\.\d{4} ·/, '') : '';
}

export function tillWho(table, label) {
  const names = table.assigned_waiter_name ? [table.assigned_waiter_name] : table.serving_waiter_names || [];
  return names.map(name => label(name)).join(', ');
}

/** What a card button can do: a card with several bills must be opened first (the hook explains it). */
export const hasOneBill = table => Boolean(table.active_order_id);

export const cardAmount = table => table.open_bill_due ?? table.open_bill_total ?? 0;
