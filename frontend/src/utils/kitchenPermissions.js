export const canCancelKitchenItems = user => ['admin', 'developer'].includes(user?.role);

export function kitchenSentQuantity(item) {
  const quantity = Math.max(0, Number(item?.quantity) || 0);
  const sent = Math.max(0, Number(item?.sent_quantity) || 0, Number(item?.prepared_quantity) || 0);
  if (sent) return Math.min(quantity, sent);
  return item?.sent_to_kitchen || item?.sent_to_kitchen_at ? quantity : 0;
}

// Any waiter may add to another waiter's occupied table; there they change only their own lines.
export const helpsAtTable = (user, order) => user?.role === 'waiter' && order?.waiter_id != null && order.waiter_id !== user.id;
export const ownsOrderLine = (user, order, item) => !helpsAtTable(user, order) || (item?.added_by_user_id != null && item.added_by_user_id === user?.id);

export const canDeleteOrderItem = (user, item, order) => ownsOrderLine(user, order, item) && ((canCancelKitchenItems(user) || user?.role === 'waiter') || kitchenSentQuantity(item) === 0);
export const canDecreaseOrderItem = (user, item, order) => ownsOrderLine(user, order, item) && ((canCancelKitchenItems(user) || user?.role === 'waiter') || Number(item?.quantity) > kitchenSentQuantity(item));
