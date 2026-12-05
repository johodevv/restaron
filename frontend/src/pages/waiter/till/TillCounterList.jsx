import React, { useState } from 'react';
import { Clock, Plus, Search, User, UserRound, X } from 'lucide-react';
import { counterOrderLabels, openCounterOrders } from '../../../utils/counterOrders';
import { money } from '../alipos/tableModel';
import { openedShort } from './tillModel';

/** «С собой» / «Доставка»: the open orders as cards, and a new one. */
export default function TillCounterList({ pos }) {
  const { createCounterOrder, label, loading, modeSwitchBusy, openCounterOrder, openingCounterOrderId, orderType, orders } = pos;
  const [query, setQuery] = useState('');
  const open = openCounterOrders(orders, orderType);
  const text = query.trim().toLocaleLowerCase();
  const matches = text ? open.filter(order => [order.order_number, order.customer_name, order.customer_phone].some(value => String(value || '').toLocaleLowerCase().includes(text))) : open;
  const busy = modeSwitchBusy || openingCounterOrderId != null;

  return <>
    <header className="till-head">
      <h1 className="ap-title" lang="ru">{counterOrderLabels[orderType]}</h1>
      <div className="till-search">
        <Search size={16} aria-hidden="true" />
        <input type="search" value={query} onChange={event => setQuery(event.target.value)} placeholder={label('Raqam, ism yoki telefon...')} aria-label={label('Buyurtma qidirish')} />
        {query && <button type="button" aria-label={label('Qidiruvni tozalash')} onClick={() => setQuery('')}><X size={16} aria-hidden="true" /></button>}
      </div>
    </header>
    <div className="ap-scroll" data-testid="till-counter">
      <div className="till-grid">
        <button type="button" className="till-card till-card--new" data-testid="till-counter-new" disabled={busy} onClick={createCounterOrder}>
          <Plus size={26} aria-hidden="true" /><b>{label('Yangi buyurtma')}</b>
        </button>
        {matches.map(order => <div key={order.id} className="till-card" data-order-id={order.id}>
          <button type="button" className="till-card-open" disabled={busy} aria-busy={openingCounterOrderId === order.id} onClick={() => openCounterOrder(order)}>
            <b>{order.order_number || `#${order.id}`}</b>
            <em><Clock size={12} aria-hidden="true" />{openedShort(order.created_at)}</em>
            {(order.customer_name || order.customer_phone) && <em><UserRound size={12} aria-hidden="true" />{[order.customer_name, order.customer_phone].filter(Boolean).join(' · ')}</em>}
            {order.waiter_name && <em><User size={12} aria-hidden="true" />{label(order.waiter_name)}</em>}
            <strong>{money(order.total)} <small>{label('so‘m')}</small></strong>
            {openingCounterOrderId === order.id && <span role="status" className="ap-opening">{label('Hisob yuklanmoqda...')}</span>}
          </button>
        </div>)}
      </div>
      {!matches.length && text && <p className="ap-empty">{label('Buyurtma topilmadi')}</p>}
      {loading && <p role="status" className="ap-empty">{label('Yuklanmoqda...')}</p>}
    </div>
  </>;
}
