import { roundPortion } from './portionPrice.js';
import { kitchenSentQuantity } from './kitchenPermissions.js';

export function menuQuantity(items, menuId) {
  const lines = (items || []).filter(item => item.menu_item_id === menuId);
  let total = 0, sent = 0;
  for (const item of lines) {
    total += Math.max(0, Number(item.quantity) || 0);
    sent += kitchenSentQuantity(item);
  }
  // Distinct notes/sizes/weighted prices must retain their individual lines.
  const editable = lines.filter(item => !item.is_weighted && Number(item.quantity) > kitchenSentQuantity(item));
  const decrement = editable.at(-1) || null;
  return { total: roundPortion(total), sent: roundPortion(sent), fresh: roundPortion(Math.max(0, total - sent)), decrement };
}

export function unsentLineCount(items = []) {
  return (items ?? []).filter(item => item.quantity > kitchenSentQuantity(item)).length;
}
