import { canDecreaseOrderItem, canDeleteOrderItem } from '../../../utils/kitchenPermissions.js';
import { guestsWithDishes, lineState } from '../alipos/orderModel.js';

/** What the AliPos till order screen shows and which buttons it offers. The server calculates and decides. */

/** Under «Гость N» when there are several guests. An empty guest is listed too, so dishes can be added to it. */
export function tillGroups(items = [], guestCount = 1) {
  if (guestCount <= 1) return items.length ? [{ guest: null, items, total: 0 }] : [];
  const numbers = new Set([...Array.from({ length: guestCount }, (_, index) => index + 1), ...guestsWithDishes(items)]);
  return [...numbers].sort((a, b) => a - b).map(guest => {
    const own = items.filter(item => (item.guest_number || 1) === guest);
    return { guest, items: own, total: own.reduce((sum, item) => sum + (Number(item.total_price) || 0), 0) };
  });
}

const NONE = { plus: false, minus: false, quantity: false, comment: false, guest: false, takeaway: false, remove: false };

/** The buttons under the order, for the chosen line. `locked` = «пречек», `sending` = on its way to the kitchen. */
export function lineTools(item, { user, locked = false, sending = false, saving = false, guestCount = 1 } = {}) {
  if (!item || locked || sending) return NONE;
  const unsaved = String(item.id).startsWith('pending:');
  const settled = !unsaved && !saving;
  // The kitchen already has it: its comment and «С собой» can no longer change.
  const unsent = lineState(item).sent === 0;
  return {
    plus: true,
    minus: canDecreaseOrderItem(user, item),
    quantity: settled,
    comment: settled && unsent,
    guest: settled && guestCount > 1,
    takeaway: settled && unsent,
    remove: !saving && canDeleteOrderItem(user, item),
  };
}

/** A dish comment is a list «a, b»: a ready comment is put in or taken out of it. */
export const noteParts = note => String(note || '').split(',').map(part => part.trim()).filter(Boolean);
export function toggleNotePart(note, text) {
  const parts = noteParts(note);
  return (parts.includes(text) ? parts.filter(part => part !== text) : [...parts, text]).join(', ');
}

/** A typed sum or percent: spaces and a comma are accepted; anything else is null. */
export function typedNumber(text, max = 10_000_000_000) {
  const clean = String(text ?? '').replace(/\s/g, '').replace(',', '.');
  if (!/^\d+(\.\d{1,2})?$/.test(clean)) return null;
  const value = Number(clean);
  return value <= max ? value : null;
}

/** Category tiles take one of six colours in turn. */
export const categoryTone = index => (index % 6) + 1;

/**
 * What is left to pay after an advance, as the server counted it. While a tap is still saving, the screen's
 * preview has a new total but not yet a new rest, so none is shown.
 */
export const restDue = (order, saving) => !saving && order?.advance_amount > 0 && order.amount_due != null ? order.amount_due : null;

export const waiterOf = (order, table) => order?.waiter_id ?? table?.assigned_waiter_id ?? null;
