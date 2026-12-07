import { useLanguage } from '../../../context/LanguageContext';
import React from 'react';
import { Check, ChevronLeft } from 'lucide-react';
import { tableDisplayName } from '../../../utils/tableDirectory';
import { ConnectionButton, IconButton, Pills, useNow } from './AliposFrame';
import { agoText, guestCallNote } from './tableModel';

/** Guests calling a waiter and dishes the kitchen has finished. */
export default function NotificationsScreen({ pos }) {
  const { getLocationName } = useLanguage();
  const { activeTab, allItems, calls, getDishName, handleDeliverOrder, handleResolveCall, label, readyOrders, setActiveTab, ui, user } = pos;
  const now = useNow();
  const tab = activeTab === 'ready' || user?.role === 'cashier' ? 'ready' : 'calls';
  const tableName = row => row.table_number != null ? tableDisplayName({ room: row.room, number: row.table_number }, label, getLocationName)
    : `${label('Stol #')}${row.table_id ?? ''}`;
  const dishes = order => (order.items || []).map(item =>
    `${getDishName(allItems.find(dish => dish.id === item.menu_item_id) || { name: item.menu_item_name }) || ui('Taom')} × ${item.quantity}`).join(', ');

  return <>
    <header className="ap-head">
      <IconButton label={label('Orqaga')} onClick={() => setActiveTab('pos')}><ChevronLeft size={20} aria-hidden="true" /></IconButton>
      <div className="ap-grow"><h1 className="ap-title">{label('Bildirishnomalar')}</h1></div>
      <ConnectionButton ui={ui} />
    </header>
    <Pills label={label('Bildirishnomalar')} value={tab} onChange={setActiveTab} items={[
      ...(user?.role === 'cashier' ? [] : [{ value: 'calls', text: label('Chaqiruvlar'), count: calls.length }]),
      { value: 'ready', text: label('Tayyorlar'), count: readyOrders.length },
    ]} />
    <div className="ap-scroll">
      {tab === 'calls' ? <>
        {calls.map(call => <article key={call.id} className="ap-card" data-testid="ap-call">
          <div className="ap-row"><b>{tableName(call)}</b><em>{agoText(call.created_at, now, label)}</em></div>
          <p>{guestCallNote(call.note) || ui('Ofitsiant yordami so\'ralmoqda')}</p>
          <button type="button" className="ap-btn ap-btn--pri" onClick={() => handleResolveCall(call.id)}><Check size={17} aria-hidden="true" />{label('Qabul qildim')}</button>
        </article>)}
        {!calls.length && <p className="ap-empty">{label("Hozircha yangi chaqiruvlar yo'q")}</p>}
      </> : <>
        {readyOrders.map(order => <article key={order.id} className="ap-card" data-testid="ap-ready">
          <div className="ap-row"><b>{tableName(order)}</b><em>{order.order_number}</em></div>
          <p>{label('Tayyor: {0}').replace('{0}', dishes(order))}</p>
          <button type="button" className="ap-btn ap-btn--soft" onClick={() => handleDeliverOrder(order.id)}><Check size={17} aria-hidden="true" />{label('Yetkazib berdim')}</button>
        </article>)}
        {!readyOrders.length && <p className="ap-empty">{label("Hozirda oshxonada tayyor buyurtma yo'q")}</p>}
      </>}
    </div>
  </>;
}
