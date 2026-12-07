import { NO_ZONE, tablePickerDirectory, tableStatus, tableWaiterId, tableZone } from '../../../utils/tableDirectory.js';
import { occupiedDuration } from '../../../utils/occupiedDuration.js';

/** What the AliPos tables, shift and notification screens show. Display only: no request, no calculation of bills. */

export const isBusy = table => Boolean(table.is_occupied) || tableStatus(table) === 'occupied';

/** Мои / Все / Свободные as one list grouped by zone; a typed number searches every table. */
export function tableScreen(tables, { scope = 'all', zone = '', userId, now = Date.now(), query = '' } = {}) {
  const view = tablePickerDirectory(tables, '', false, { scope, userId, now, query });
  const mine = scope === 'mine' && !view.searching ? view : tablePickerDirectory(tables, '', false, { scope: 'mine', userId, now });
  // Keep all zones available when a scope is empty. A renamed/removed zone
  // falls back to all zones; searching still finds numbers across every zone.
  const chosen = view.zoneOptions.some(entry => entry.value === zone) ? zone : '';
  const groups = view.zoneOptions.map(({ value, label }) => ({
    value, label,
    items: view.matches.filter(table => value === NO_ZONE ? !tableZone(table) : tableZone(table) === value),
  })).filter(group => group.items.length && (view.searching || !chosen || group.value === chosen));
  return {
    zones: view.zoneOptions,
    zone: chosen,
    groups,
    searching: view.searching,
    mineIds: new Set(mine.matches.map(table => table.id)),
    counts: { mine: view.mineCount, all: view.active.length, available: view.availableCount },
  };
}

/** Card colour: «Пречек» orange, my table in the accent colour, another waiter's table soft. */
export function tableKind(table, mineIds) {
  if (tableStatus(table) === 'maintenance') return 'maintenance';
  if (isBusy(table)) return table.precheck_locked ? 'pre' : mineIds.has(table.id) ? 'mine' : 'other';
  return tableStatus(table) === 'reserved' ? 'reserved' : 'free';
}

export function tableWaiterNames(table, now = Date.now()) {
  if (tableWaiterId(table, now) != null && table.assigned_waiter_name) return [table.assigned_waiter_name];
  return isBusy(table) ? table.serving_waiter_names || [] : [];
}

/** Mening ochiq summam va stollarim (Смена): the totals the table cards already show, added up. */
export function shiftSummary(tables, userId, now = Date.now()) {
  const view = tablePickerDirectory(tables, '', false, { scope: 'mine', userId, now });
  return {
    openTotal: view.matches.reduce((sum, table) => sum + (Number(table.open_bill_total) || 0), 0),
    mine: view.matches.length,
    occupied: view.active.filter(isBusy).length,
    total: view.active.length,
  };
}

const fill = (text, ...values) => values.reduce((result, value, index) => result.replace(`{${index}}`, value), text);

export function durationText(since, now, label) {
  const spent = occupiedDuration(since, now);
  if (!spent) return '';
  return spent.hours ? fill(label('{0} soat {1} daq'), spent.hours, spent.minutes)
    : fill(label('{0} daq'), String(spent.minutes).padStart(2, '0'));
}

export function agoText(since, now, label) {
  const spent = occupiedDuration(since, now);
  if (!spent) return '';
  if (spent.totalMinutes < 1) return label('hozirgina');
  return spent.hours ? fill(label('{0} soat oldin'), spent.hours) : fill(label('{0} daqiqa oldin'), spent.minutes);
}

/** A guest's own words, or '' when the call carries only the server's standard sentence (then it is translated). */
export const guestCallNote = note => /^Stol #\d+ da ofitsiant yordami so'ralmoqda$/.test(note || '') ? '' : note || '';

export const money = value => Number(value || 0).toLocaleString('ru-RU');

export const dayMonth = now => new Intl.DateTimeFormat('en-GB', { timeZone: 'Asia/Tashkent', day: '2-digit', month: '2-digit' })
  .format(now).replace('/', '.');
