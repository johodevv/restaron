import { useLanguage } from '../../../context/LanguageContext';
import React, { useState } from 'react';
import { Circle, CircleDot, FilePlus2, Lock } from 'lucide-react';
import { tableDirectory, tableDisplayName } from '../../../utils/tableDirectory';
import Sheet from './Sheet';
import { clock, guestsWithDishes, moveTargets } from './orderModel';
import { isBusy, money } from './tableModel';

/** Tables to pick from, by zone; a busy one is marked. */
export function TableTargets({ tables, targetId, onPick, disabled, label }) {
  const { getLocationName } = useLanguage();
  return <div className="ap-targets">
    {tableDirectory(tables, []).groups.map(group => <section key={group.value}>
      <h3 className="ap-zone">{getLocationName(group.label)}</h3>
      <div className="ap-grid3">
        {group.items.map(table => <button key={table.id} type="button" className={`ap-target ${isBusy(table) ? 'ap-target--busy' : ''}`} data-table-id={table.id}
          aria-pressed={targetId === table.id} disabled={disabled} onClick={() => onPick(table.id)}>
          {tableDisplayName(table, label, getLocationName)}{isBusy(table) && <em>{label('Band')}</em>}
        </button>)}
      </div>
    </section>)}
  </div>;
}

/** AliPos «N заказ ▾»: the bills of this table, and one more for it. */
export function OrdersSheet({ pos, onClose }) {
  const { activeOrder, label, mutationStatus, newOrderMode, selectTableOrder, sendingToKitchen, startNewTableOrder, tableOrders } = pos;
  const busy = sendingToKitchen || mutationStatus.pending > 0;
  const choose = action => () => { onClose(); action(); };
  return <Sheet title={label('Stoldagi buyurtmalar')} onClose={onClose} closeLabel={label('Yopish')} data-testid="ap-orders-sheet">
    <div className="ap-choices" role="radiogroup" aria-label={label('Stoldagi buyurtmalar')}>
      {tableOrders.map(order => {
        const on = !newOrderMode && activeOrder?.id === order.id;
        const Icon = on ? CircleDot : Circle;
        return <button key={order.id} type="button" role="radio" aria-checked={on} className="ap-choice" data-order-id={order.id}
          disabled={busy} onClick={choose(() => { if (!on) selectTableOrder(order.id); })}>
          <Icon size={19} aria-hidden="true" />
          <span className="ap-grow"><b>{order.order_number}</b><em>{[clock(order.created_at), order.waiter_name ? label(order.waiter_name) : ''].filter(Boolean).join(' · ')}</em></span>
          {order.precheck_locked && <Lock size={15} aria-label={label('Пречек')} />}
          <strong>{money(order.total)}</strong>
        </button>;
      })}
      {newOrderMode && <button type="button" role="radio" aria-checked className="ap-choice" onClick={onClose}>
        <CircleDot size={19} aria-hidden="true" /><span className="ap-grow"><b>{label('Yangi hisob')}</b></span>
      </button>}
    </div>
    {!newOrderMode && activeOrder && <button type="button" className="ap-btn ap-btn--soft" data-testid="ap-order-new" disabled={busy} onClick={choose(startNewTableOrder)}>
      <FilePlus2 size={17} aria-hidden="true" />{label('Stolga yangi buyurtma')}
    </button>}
  </Sheet>;
}

/**
 * Move this bill (`wholeOrder`) or one guest's dishes to another table. Used where moving the whole table
 * does not apply: several bills on it, or only a guest leaving.
 */
export function MoveSheet({ pos, wholeOrder, onClose }) {
  const { getLocationName } = useLanguage();
  const { activeOrder, guestTab, label, moveOrderToTable, mutationStatus, selectedTable, sendingToKitchen, tables, ui } = pos;
  const guests = guestsWithDishes(activeOrder.items);
  const [guest, setGuest] = useState(() => !wholeOrder && guests.includes(guestTab) ? guestTab : null);
  const [targetId, setTargetId] = useState(null);
  const targets = moveTargets(tables, selectedTable.id);
  const target = targets.find(table => table.id === targetId);
  const busy = Boolean(activeOrder.precheck_locked) || sendingToKitchen || mutationStatus.pending > 0;
  const chosen = wholeOrder || guests.includes(guest);
  const title = wholeOrder ? label('Buyurtmani boshqa stolga') : label('Mehmonni boshqa stolga ko‘chirish');
  return <Sheet title={title} sub={`${tableDisplayName(selectedTable, label, getLocationName)} · ${activeOrder.order_number}`} onClose={onClose} closeLabel={label('Yopish')} data-testid="ap-move">
    {!wholeOrder && <div className="ap-chips" role="group" aria-label={label('Mehmonlar')}>
      {guests.map(number => <button key={number} type="button" aria-pressed={guest === number} data-guest={number} onClick={() => setGuest(number)}>{ui('Mehmon {0}', number)}</button>)}
    </div>}
    <TableTargets tables={targets} targetId={targetId} onPick={setTargetId} disabled={busy} label={label} />
    <button type="button" className="ap-btn ap-btn--pri" data-testid="ap-move-go" disabled={!chosen || !target || busy}
      onClick={() => { onClose(); moveOrderToTable(target.id, wholeOrder ? null : guest); }}>
      {!chosen ? label('Mehmonni tanlang') : !target ? label('Stol tanlang') : label('Ko‘chirish: {0}').replace('{0}', tableDisplayName(target, label, getLocationName))}
    </button>
  </Sheet>;
}
