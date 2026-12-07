/**
 * After «На кухню», return staff to the tables once the server has accepted a
 * kitchen ticket. Nothing new, a save without a ticket, or an error stays open.
 */
export function shouldReturnToTables({ role, orderType, nothingNew = false, ticketCount = 0 }) {
  return ['waiter', 'admin', 'cashier', 'developer'].includes(role) && orderType === 'table' && !nothingNew && ticketCount > 0;
}

// The order's Back means tables; returning to the menu is an explicit button.
export function isOrderBackToMenu(current, target) {
  return !current.browsing && current.tab === 'pos' && current.mobile === 'cart'
    && !current.overlay && !current.dialog && !target.browsing && target.tab === 'pos'
    && target.mobile === 'menu' && target.table === current.table;
}
