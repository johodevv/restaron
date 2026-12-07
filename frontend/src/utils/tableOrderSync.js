// Only a known single bill can replace its table's total. Multiple or unknown
// bills require the authoritative table aggregate, never a guessed subtraction.
export function tableFromSavedOrder(table, order) {
  if (!order?.table_id || table.id !== order.table_id || !Number.isFinite(Number(order.total))) return null;
  const same = table.active_order_id === order.id;
  if (same && Number(table.active_order_version || 0) > Number(order.version || 0)) return table;
  const closed = order.is_paid || ['cancelled', 'paid'].includes(String(order.status).toLowerCase());
  if (!(same && table.open_orders_count === 1) &&
      !(table.open_orders_count === 0 && !table.is_occupied && !table.active_order_id && !closed)) return null;
  if (closed) return { ...table, status: 'available', is_occupied: false,
    active_order_id: null, active_order_version: null, open_orders_count: 0,
    occupied_since: null, open_bill_total: null, open_bill_due: null,
    assigned_waiter_id: null, assigned_waiter_name: null, assignment_expires_at: null,
    serving_waiter_names: [], precheck_locked: false, precheck_at: null };
  return { ...table, status: 'occupied', is_occupied: true, active_order_id: order.id,
    active_order_version: order.version, open_orders_count: 1,
    open_bill_total: Number(order.total), open_bill_due: Math.max(0, Number(order.total) - Number(table.deposit_amount || 0)),
    occupied_since: table.occupied_since || order.created_at,
    precheck_locked: Boolean(order.precheck_locked), precheck_at: order.precheck_at ?? null,
    assigned_waiter_id: table.assigned_waiter_id ?? order.waiter_id,
    assigned_waiter_name: table.assigned_waiter_name || order.waiter_name,
    serving_waiter_names: order.waiter_name ? [order.waiter_name] : table.serving_waiter_names };
}
