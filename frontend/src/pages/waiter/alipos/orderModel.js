import { kitchenSentQuantity } from '../../../utils/kitchenPermissions.js';
import { parsePortion, portionPrice, portionText, roundPortion } from '../../../utils/portionPrice.js';
import { isGramsEntry, isMassUnit, kilogramText } from '../../../utils/weightedItem.js';

/** What the AliPos menu and order screens show. Prices and totals always come from the shared helpers or the server. */

const DRINK_STATIONS = ['bar', 'drink', 'drinks', 'ichimlik', 'ichimliklar', 'choyxona'];
export const isDrink = item => DRINK_STATIONS.includes(String(item?.kitchen_station || '').trim().toLowerCase());
export const isStopped = item => Boolean(item.is_stop_list) || item.is_available === false;

export const MENU_FILTERS = {
  all: () => true,
  featured: item => Boolean(item.is_featured),
  food: item => !isDrink(item),
  drinks: isDrink,
};

const lower = value => String(value || '').toLocaleLowerCase();

/** Category tiles, or the dishes of one category / the «Избранное» list / a search. */
export function menuView(categories, { filter = 'all', categoryId = null, query = '', nameOf = item => item.name } = {}) {
  const keep = MENU_FILTERS[filter] || MENU_FILTERS.all;
  const listed = categories.map(category => ({ category, items: (category.items || []).filter(keep) })).filter(entry => entry.items.length);
  const everything = listed.flatMap(entry => entry.items);
  const text = lower(query).trim();
  if (text) {
    return { mode: 'dishes', category: null, dishes: everything.filter(item => [nameOf(item), item.name, item.name_cyrillic].some(name => lower(name).includes(text))) };
  }
  if (filter === 'featured') return { mode: 'dishes', category: null, dishes: everything };
  const open = listed.find(entry => entry.category.id === categoryId);
  if (open) return { mode: 'dishes', category: open.category, dishes: open.items };
  return { mode: 'categories', category: null, tiles: listed.map(entry => ({ category: entry.category, count: entry.items.length, image: entry.items.find(item => item.image_url)?.image_url || null })) };
}

/** How much of a line the kitchen already has and how much is still new. */
export function lineState(item) {
  const sent = kitchenSentQuantity(item);
  return { sent: roundPortion(sent), fresh: roundPortion(Math.max(0, (Number(item.quantity) || 0) - sent)) };
}

/** Lines under «Гость N» when the order has several guests, otherwise one plain list. */
export function guestGroups(items = [], guestCount = 1) {
  if (guestCount <= 1) return items.length ? [{ guest: null, items }] : [];
  const numbers = [...new Set(items.map(item => item.guest_number || 1))].sort((a, b) => a - b);
  return numbers.map(guest => {
    const own = items.filter(item => (item.guest_number || 1) === guest);
    return { guest, items: own, total: own.reduce((sum, item) => sum + (Number(item.total_price) || 0), 0) };
  });
}

/** The order list behind a tab: «Все» (grouped by guest), one guest, or «С собой». */
export function guestView(items = [], guestCount = 1, tab = 'all') {
  if (tab === 'all') return guestGroups(items, guestCount);
  const shown = items.filter(item => tab === 'takeaway' ? item.is_takeaway : (item.guest_number || 1) === tab);
  return shown.length ? [{ guest: null, items: shown }] : [];
}

/** The sums written on the tabs, from the line totals the server sent. */
export function guestTotals(items = []) {
  const totals = { all: 0, takeaway: 0, guests: {} };
  for (const item of items) {
    const sum = Number(item.total_price) || 0;
    const guest = item.guest_number || 1;
    totals.all += sum;
    if (item.is_takeaway) totals.takeaway += sum;
    totals.guests[guest] = (totals.guests[guest] || 0) + sum;
  }
  return totals;
}

export const guestsWithDishes = (items = []) => [...new Set(items.map(item => item.guest_number || 1))].sort((a, b) => a - b);

/** Where a bill or a guest may be moved: any other working table, free or busy. */
export const moveTargets = (tables = [], currentId) => tables.filter(table => table.id !== currentId && table.is_active !== false
  && !['maintenance', 'reserved'].includes(table.status));

/** The comment of one dish: the ready ones that are marked, in the list's order, then the typed one. */
export function dishNote(comments = [], chosen = [], own = '') {
  return [...comments.filter(comment => chosen.includes(comment.id)).map(comment => comment.text), own.trim()].filter(Boolean).join(', ');
}

export function clock(value) {
  if (!value) return '';
  const time = Date.parse(/(?:Z|[+-]\d{2}:?\d{2})$/i.test(value) ? value : `${value}Z`);
  if (!Number.isFinite(time)) return '';
  return new Intl.DateTimeFormat('en-GB', { timeZone: 'Asia/Tashkent', hour: '2-digit', minute: '2-digit', hourCycle: 'h23' }).format(time);
}

/**
 * The dish window: «Количество» or «Сумма» typed → both, with the same decimal arithmetic the server uses.
 * Dishes sold by the kilogram also take grams. Returns null when it cannot be added or saved.
 */
export function pickPortion(item, price, field, input, max = 50) {
  const grams = field === 'quantity' && Boolean(item.unit) && isMassUnit(item.unit) && isGramsEntry(input);
  const result = portionPrice(price, field, grams ? kilogramText(input) : input);
  return result && result.quantity <= max ? { ...result, grams } : null;
}

/** «−» and «+» of the dish window: whole portions, with a half below one. */
export function stepPortion(input, direction, max = 50) {
  const current = parsePortion(input) ?? 1;
  const next = direction > 0 ? (current < 1 ? 1 : current + 1) : (current > 1 ? Math.max(1, current - 1) : 0.5);
  return portionText(Math.min(max, next));
}

/** The on-screen keypad of the weighed-dish window. The first key after opening replaces the old value. */
export function keypad(current, key, replace = false) {
  const base = replace ? '' : String(current ?? '');
  if (key === 'back') return base.slice(0, -1);
  if (key === ',') return /[.,]/.test(base) ? base : `${base || '0'},`;
  if (base.length >= 12) return base;
  return base === '0' ? key : base + key;
}
