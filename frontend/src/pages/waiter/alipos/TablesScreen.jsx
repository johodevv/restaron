import { useLanguage } from '../../../context/LanguageContext';
import React, { useEffect, useMemo, useRef, useState } from 'react';
import { Bell, Lock, Search, X } from 'lucide-react';
import { NO_ZONE, tableDisplayName } from '../../../utils/tableDirectory';
import { ConnectionButton, IconButton, ModeButton, Pills, useNow } from './AliposFrame';
import { dayMonth, durationText, isBusy, money, tableKind, tableScreen, tableWaiterNames } from './tableModel';

/** Stollar: Мои / Все / Свободные, grouped by zone. Tapping a table opens its bill, or the menu if it is free. */
export default function TablesScreen({ pos, mode, onToggleMode, asList, zone = '', onZone }) {
  const { getLocationName } = useLanguage();
  const { calls, label, loading, mutationStatus, openTable, openingTableId, readyOrders, setActiveTab, setMobileTab, setTableScope, tableScope, tables, ui, user } = pos;
  const now = useNow();
  const [searching, setSearching] = useState(false);
  const [query, setQuery] = useState('');
  const scrollRef = useRef(null);
  const scope = tableScope === 'mine' || tableScope === 'available' ? tableScope : 'all';
  const screen = useMemo(() => tableScreen(tables, { scope, zone, userId: user?.id, now, query }), [tables, scope, zone, user?.id, now, query]);
  useEffect(() => { if (scrollRef.current) scrollRef.current.scrollTop = 0; }, [zone, scope, query]);
  const name = user?.full_name ? label(user.full_name) : user?.username || label('Ofitsiant');
  const notices = calls.length + readyOrders.length;
  const closeSearch = () => { setSearching(false); setQuery(''); };
  // A busy table opens on its bill, a free one on the menu (the hook's default).
  const open = async table => {
    await openTable(table);
    if (isBusy(table)) setMobileTab('cart');
  };
  const empty = loading ? 'Yuklanmoqda...' : screen.searching ? 'Bunday raqamli stol topilmadi'
    : scope === 'mine' ? 'Sizda ochiq stol yo‘q' : scope === 'available' ? 'Bo‘sh stol yo‘q' : 'Stol yo‘q';

  return <>
    <header className="ap-head">
      <span className="ap-avatar" aria-hidden="true">{name.charAt(0).toLocaleUpperCase()}</span>
      <div className="ap-grow">
        <h1 className="ap-title ap-title--sm">{name}</h1>
        <p className="ap-sub">{label('Ofitsiant')} · {dayMonth(now)}</p>
      </div>
      <IconButton label={label('Stol qidirish')} aria-pressed={searching} onClick={() => searching ? closeSearch() : setSearching(true)}><Search size={19} aria-hidden="true" /></IconButton>
      <IconButton label={label('Bildirishnomalar')} badge={notices} data-testid="ap-bell" onClick={() => setActiveTab(calls.length || !readyOrders.length ? 'calls' : 'ready')}><Bell size={19} aria-hidden="true" /></IconButton>
      <ConnectionButton ui={ui} />
      <ModeButton mode={mode} onToggle={onToggleMode} label={label} />
    </header>
    {searching && <div className="ap-search">
      <input type="search" inputMode="numeric" autoFocus value={query} onChange={event => setQuery(event.target.value)}
        placeholder={label('Stol raqami bo‘yicha qidirish')} aria-label={label('Stol raqami bo‘yicha qidirish')} />
      <IconButton label={label('Qidiruvni tozalash')} onClick={closeSearch}><X size={18} aria-hidden="true" /></IconButton>
    </div>}
    <Pills label={label('Stol filtri')} value={scope} onChange={setTableScope} items={[
      { value: 'mine', text: label('Meniki'), count: screen.counts.mine },
      { value: 'all', text: label('Hammasi'), count: screen.counts.all },
      { value: 'available', text: label('Bo‘shlar'), count: screen.counts.available },
    ]} />
    {!screen.searching && screen.zones.length > 0 && <Pills className="ap-pills ap-pills--zones" label={label('Zonalar')}
      data-testid="table-zone-filters" value={screen.zone} onChange={onZone} items={[
        { value: '', text: label('Barcha zonalar'), count: screen.counts.all },
        ...screen.zones.map(entry => ({ value: entry.value,
          text: entry.value === NO_ZONE ? label(entry.label) : getLocationName(entry.label), count: entry.count })),
      ]} />}
    <div ref={scrollRef} className="ap-scroll" data-testid="ap-tables">
      {screen.groups.map(group => <section key={group.value} aria-label={getLocationName(group.label)}>
        <h2 className="ap-zone">{getLocationName(group.label)}</h2>
        <div className={asList ? 'ap-list' : 'ap-grid'}>
          {group.items.map(table => <TableCard key={table.id} table={table} kind={tableKind(table, screen.mineIds)} now={now} label={label}
            userId={user?.id} opening={openingTableId === table.id} disabled={mutationStatus.pending > 0 || openingTableId != null} onOpen={open} />)}
        </div>
      </section>)}
      {!screen.groups.length && <p className="ap-empty">{label(empty)}</p>}
    </div>
  </>;
}

function TableCard({ table, kind, now, label, userId, opening, disabled, onOpen }) {
  const { getLocationName } = useLanguage();
  const busy = isBusy(table);
  const names = tableWaiterNames(table, now);
  const who = busy && table.assigned_waiter_id === userId ? label('Mening stolim')
    : names.map(value => label(value)).join(', ');
  const state = kind === 'maintenance' ? 'Ta’mirda' : kind === 'reserved' ? 'Bron qilingan' : "Bo'sh";
  return <button type="button" className={`ap-table ap-table--${kind}`} data-table-id={table.id} data-kind={kind}
    disabled={kind === 'maintenance' || disabled} onClick={() => onOpen(table)}>
    <span className="ap-table-top">
      <b>{tableDisplayName(table, label, getLocationName)}</b>
      {busy && table.open_orders_count > 1 && <span className="ap-badge" data-testid="table-orders-count">{label('{0} ta buyurtma').replace('{0}', table.open_orders_count)}</span>}
    </span>
    {busy ? <>
      {table.open_bill_total != null && <strong data-testid="table-bill-total">{money(table.open_bill_total)}</strong>}
      {table.open_bill_due != null && table.open_bill_due !== table.open_bill_total && <em data-testid="table-bill-due">{label('Qoldiq')}: {money(table.open_bill_due)}</em>}
      <span className="ap-table-row">
        {kind === 'pre' ? <em data-testid="table-precheck"><Lock size={12} aria-hidden="true" />{label('Пречек')}</em> : <em data-testid="table-waiter">{who}</em>}
        <em data-testid="table-opened-at">{durationText(table.occupied_since, now, label)}</em>
      </span>
    </> : <span className="ap-table-row ap-table-row--idle">
      <em className={`ap-state ap-state--${kind}`}><i aria-hidden="true" />{label(state)}</em>
      {who && <em data-testid="table-waiter">{who}</em>}
    </span>}
    {opening && <span role="status" className="ap-opening">{label('Stol ochilmoqda...')}</span>}
  </button>;
}
