import React, { useMemo, useState } from 'react';
import { ArrowRightLeft, Ban, Check, Clock, Lock, Printer, Search, Users, X } from 'lucide-react';
import { tableDisplayName } from '../../../utils/tableDirectory';
import { useNow } from '../alipos/AliposFrame';
import { isBusy, money } from '../alipos/tableModel';
import { TillCancelDialog, TillCashDialog } from './TillDialogs';
import { hasOneBill, openedShort, tillKind, tillScreen, tillWho } from './tillModel';

const SCOPES = [['all', 'Hammasi'], ['open', 'Ochiq'], ['mine', 'Meniki'], ['free', 'Bo‘shlar']];

/** The till's «Столы»: zones, filters and the cards with cancel, «пречек», move and cash close. */
export default function TillTables({ pos, view, onView }) {
  const { cancellingOrderId, cancelTableOrder, label, loadCancelReasons, loading, mutationStatus, openTable, openingTableId, tableCardActions, tables, ui, user } = pos;
  const now = useNow();
  const [asking, setAsking] = useState(null); // { kind: 'cancel' | 'cash', tableId }
  const { scope, zone, query } = view;
  const screen = useMemo(() => tillScreen(tables, { scope, zone, userId: user?.id, now, query }), [tables, scope, zone, user?.id, now, query]);
  const busyAction = tableCardActions?.busyTableId != null || cancellingOrderId != null || openingTableId != null || mutationStatus.pending > 0;
  const asked = asking && tables.find(table => table.id === asking.tableId && isBusy(table));

  const cancel = table => {
    // Several bills on one table: the hook explains that the bill must be picked inside the table.
    if (!hasOneBill(table)) { cancelTableOrder(table, null); return; }
    loadCancelReasons();
    setAsking({ kind: 'cancel', tableId: table.id });
  };
  const cash = table => {
    if (!hasOneBill(table)) { tableCardActions.onCheckout(table); return; }
    setAsking({ kind: 'cash', tableId: table.id });
  };
  const empty = loading ? 'Yuklanmoqda...' : screen.searching ? 'Bunday raqamli stol topilmadi'
    : scope === 'mine' ? 'Sizda ochiq stol yo‘q' : scope === 'free' ? 'Bo‘sh stol yo‘q' : scope === 'open' ? 'Band stol yo‘q' : 'Stol yo‘q';

  return <>
    <header className="till-head">
      <h1 className="ap-title">{label('Stollar')}</h1>
      <div className="till-search">
        <Search size={16} aria-hidden="true" />
        <input type="search" inputMode="numeric" value={query} onChange={event => onView({ query: event.target.value })}
          placeholder={label('Stol raqami bo‘yicha qidirish')} aria-label={label('Stol raqami bo‘yicha qidirish')} />
        {query && <button type="button" aria-label={label('Qidiruvni tozalash')} onClick={() => onView({ query: '' })}><X size={16} aria-hidden="true" /></button>}
      </div>
    </header>
    <div className="till-bar">
      <nav className="till-zones" aria-label={label('Zonalar')}>
        {screen.zones.map(entry => <button key={entry.value} type="button" className="ap-pill" aria-pressed={screen.zone === entry.value}
          data-zone={entry.value} onClick={() => onView({ zone: screen.zone === entry.value ? null : entry.value, query: '' })}>
          {label(entry.label)}<span>{entry.occupied}/{entry.total}</span>
        </button>)}
      </nav>
      <nav className="till-scopes" aria-label={label('Stol filtri')}>
        {SCOPES.map(([value, text]) => <button key={value} type="button" aria-pressed={scope === value} data-scope={value}
          onClick={() => onView({ scope: value, query: '' })}>{label(text)} <span>{screen.counts[value]}</span></button>)}
      </nav>
    </div>
    <div className="ap-scroll" data-testid="till-tables">
      {screen.groups.map(group => <section key={group.value} aria-label={label(group.label)}>
        <h2 className="till-zline"><span>{label(group.label)}</span><i aria-hidden="true" />
          <span>{ui('{0} band · {1} so‘m', group.occupied, money(group.sum))}</span></h2>
        <div className="till-grid">
          {group.items.map(table => <TillCard key={table.id} table={table} label={label} ui={ui} actions={tableCardActions}
            opening={openingTableId === table.id} locked={busyAction} onOpen={openTable} onCancel={cancel} onCash={cash} />)}
        </div>
      </section>)}
      {!screen.groups.length && <p className="ap-empty">{label(empty)}</p>}
    </div>
    <footer className="till-foot">
      <span>{label('Band')} <b data-testid="till-occupied">{screen.occupied}/{screen.total}</b></span>
      <span className="till-space" />
      <span className="till-legend"><i aria-hidden="true" />{label('Band')}</span>
      <span className="till-legend till-legend--pre"><i aria-hidden="true" />{label('Пречек')}</span>
    </footer>
    {asked && asking.kind === 'cancel' && <TillCancelDialog pos={pos} table={asked} onClose={() => setAsking(null)} />}
    {asked && asking.kind === 'cash' && <TillCashDialog pos={pos} table={asked} onClose={() => setAsking(null)} />}
  </>;
}

function TillCard({ table, label, ui, actions, opening, locked, onOpen, onCancel, onCash }) {
  const busy = isBusy(table);
  const kind = tillKind(table);
  const name = tableDisplayName(table, label);
  const who = tillWho(table, label);
  const count = table.open_orders_count > 1 ? label('{0} ta buyurtma').replace('{0}', table.open_orders_count) : '';
  const state = kind === 'maintenance' ? 'Ta’mirda' : kind === 'reserved' ? 'Bron qilingan' : "Bo'sh";
  const act = (testid, Icon, title, onClick) => <button type="button" data-testid={testid} title={label(title)}
    aria-label={`${label(title)}: ${name}`} disabled={locked} onClick={() => onClick(table)}><Icon size={19} aria-hidden="true" /></button>;

  return <div className={`till-card till-card--${kind}`} data-table-id={table.id} data-kind={kind}>
    <button type="button" className="till-card-open" aria-label={name} disabled={kind === 'maintenance' || locked} onClick={() => onOpen(table)}>
      <b>{name}</b>
      {busy ? <>
        {(count || who) && <em data-testid="table-waiter"><Users size={12} aria-hidden="true" />{[count, who].filter(Boolean).join(' · ')}</em>}
        {openedShort(table.occupied_since) && <em data-testid="table-opened-at"><Clock size={12} aria-hidden="true" />{openedShort(table.occupied_since)}</em>}
        {table.open_bill_total != null && <strong data-testid="table-bill-total">{money(table.open_bill_total)} <small>{label('so‘m')}</small></strong>}
        {table.open_bill_due != null && table.open_bill_due !== table.open_bill_total && <em data-testid="table-bill-due">{label('Qoldiq')}: {money(table.open_bill_due)}</em>}
        {kind === 'pre' && <em data-testid="table-precheck"><Lock size={12} aria-hidden="true" />{label('Пречек')}</em>}
      </> : <span className={`ap-state ap-state--${kind}`}><i aria-hidden="true" />{label(state)}</span>}
      {opening && <span role="status" className="ap-opening">{label('Stol ochilmoqda...')}</span>}
    </button>
    {busy && actions && <div className="till-acts" aria-label={label('Stol amallari')}>
      {act('till-cancel', Ban, 'Buyurtmani bekor qilish', onCancel)}
      {act('till-print', Printer, 'Joriy hisob chekini chiqarish', actions.onPrint)}
      {act('till-transfer', ArrowRightLeft, 'Ko‘chirish / qo‘shish / almashtirish', actions.onTransfer)}
      <span className="till-space" />
      {act('till-cash', Check, 'Naqd to‘landi — yopish', onCash)}
    </div>}
  </div>;
}
