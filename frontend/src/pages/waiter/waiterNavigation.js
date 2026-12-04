/**
 * Owner decision (AliPos): after «На кухню» a waiter goes back to the tables list — but only when
 * the kitchen really got the order. Nothing new, a save without any ticket, or an error keeps the
 * order open so the waiter sees what happened. The admin till (POSView) never jumps.
 */
export function shouldReturnToTables({ role, adminModes = false, orderType, nothingNew = false, ticketCount = 0 }) {
  return role === 'waiter' && !adminModes && orderType === 'table' && !nothingNew && ticketCount > 0;
}
