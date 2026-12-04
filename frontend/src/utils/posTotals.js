// Preview the same percentage calculation as the server while a mutation is queued.
// The successful API response remains authoritative.
// O5: «С собой» lines are left out of the percent unless the order says otherwise
// (restaurant setting saved on the order); a fixed fee stays as typed.
export function previewOrderTotals(order, subtotal, items = order.items) {
  const cents = value => Math.round((value + Number.EPSILON) * 100) / 100;
  const takeaway = order.service_fee_takeaway_items || order.order_type === 'delivery' ? 0
    : (items || []).filter(item => item.is_takeaway).reduce((sum, item) => sum + (Number(item.total_price) || 0), 0);
  const base = Math.max(0, subtotal - takeaway);
  const calculated = Number(order.service_fee_fixed) || cents(base * (Number(order.service_fee_percent) || 0) / 100);
  const fee = subtotal > 0 && order.order_type !== 'takeaway' ? calculated : 0;
  return { subtotal, service_fee_amount: fee, total: cents(subtotal + fee - (Number(order.discount) || 0)) };
}
