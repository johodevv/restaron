import { useLanguage } from '../context/LanguageContext';
import React, { useMemo, useEffect, useState } from 'react';
import { tableDisplayName, tablePickerDirectory, tableWaiterId, tableZone } from '../utils/tableDirectory';
import { occupiedStart } from '../utils/occupiedDuration';
import { X, Printer, ArrowRightLeft } from 'lucide-react';

export default function WaiterTablePicker({ tables, zone, onZone, onSelect, label, loading, disabled = false, transfer = false, headingActions, occupiedOnly = false, onOccupiedOnlyChange, userId, scope = 'zone', onScopeChange, openingTableId, showOccupiedDuration = false, tableActions }) {
  const { getLocationName } = useLanguage();
  const showingOccupied = !!onOccupiedOnlyChange && occupiedOnly;
  const [now, setNow] = useState(Date.now);
  useEffect(() => {
    const update = () => setNow(Date.now());
    const timer = setInterval(update, 15000);
    document.addEventListener('visibilitychange', update);
    window.addEventListener('focus', update);
    return () => {
      clearInterval(timer);
      document.removeEventListener('visibilitychange', update);
      window.removeEventListener('focus', update);
    };
  }, []);
  const [query, setQuery] = useState('');
  const directory = useMemo(() => tablePickerDirectory(tables, zone, showingOccupied, {scope,userId,now,query}), [tables, zone, showingOccupied, scope, userId, now, query]);
  const scopedTitle = scope === 'mine' ? 'Stollarim' : scope === 'available' ? 'Bo‘sh stollar' : scope === 'all' ? 'Barcha stollar' : null;
  const currentTitle = directory.searching ? 'Qidiruv natijasi' : showingOccupied ? 'Band stollar' : scopedTitle || directory.zoneOptions.find(option => option.value === zone)?.label || 'Zonalar';
  useEffect(() => {
    if (!directory.zoneOptions.length) return;
    if (!directory.zoneOptions.some(option => option.value === zone)) onZone(directory.zoneOptions[0].value);
  }, [directory.zoneOptions.map(option => option.value).join('\n'), zone, onZone]);
  return <section className="flex-1 flex flex-col min-h-0 overflow-hidden bg-slate-950" aria-label={label('Stollar')} data-testid="waiter-table-picker">
    <div className="px-4 pt-4 pb-3 shrink-0">
      <div className="flex items-center justify-between gap-2"><h1 className="text-xl font-bold">{label('Stol tanlang')}</h1>{headingActions}</div>
      <p className="text-sm text-slate-400 mt-1">{label('Avval zona, keyin stolni tanlang')}</p>
      <div className="relative mt-3">
        <input type="search" inputMode="numeric" value={query} onChange={event => setQuery(event.target.value)}
          placeholder={label('Stol raqami bo‘yicha qidirish')} aria-label={label('Stol raqami bo‘yicha qidirish')}
          className="w-full min-h-[48px] rounded-xl bg-slate-800 border border-slate-700 px-4 pr-12 text-base text-white placeholder-slate-400 focus:outline-none focus:border-emerald-400 [&::-webkit-search-cancel-button]:appearance-none" />
        {query && <button type="button" onClick={() => setQuery('')} aria-label={label('Qidiruvni tozalash')}
          className="absolute right-1 top-1/2 -translate-y-1/2 min-h-[44px] min-w-[44px] flex items-center justify-center text-slate-300"><X size={20} /></button>}
      </div>
    </div>
    {onScopeChange && <nav aria-label={label('Stol filtri')} className="grid grid-cols-1 gap-2 px-4 pb-3 shrink-0">
      {[[ 'mine', 'Stollarim', directory.mineCount ]].map(([value,text,count]) =>
        <button key={value} type="button" aria-pressed={scope === value} onClick={() => onScopeChange(value)}
          className={`min-h-[48px] rounded-xl px-2 py-2 text-sm font-bold border ${scope === value ? 'bg-emerald-700 border-emerald-400 text-white' : 'bg-slate-800 border-slate-700 text-slate-200'}`}>
          {label(text)} <span className="ml-1 inline-block rounded-md bg-black/25 px-1.5 py-0.5 text-xs">{count}</span>
        </button>)}
    </nav>}
    <div className="flex flex-col lg:flex-row flex-1 min-h-0 overflow-hidden">
      <nav aria-label={label('Zonalar')} className="flex lg:flex-col gap-2 px-4 pb-3 overflow-x-auto lg:w-52 lg:overflow-y-auto lg:shrink-0 border-b lg:border-b-0 lg:border-r border-slate-800">
        {onOccupiedOnlyChange && <button type="button" aria-pressed={showingOccupied} onClick={() => onOccupiedOnlyChange(true)} className={`min-h-[52px] shrink-0 px-4 rounded-xl font-bold text-base flex items-center justify-between gap-3 border ${showingOccupied ? 'bg-emerald-700 border-emerald-400 text-white' : 'bg-slate-800 border-slate-700 text-slate-200'}`}>
          <span>{label('Band stollar')}</span><span className="text-xs opacity-75">{directory.occupiedCount}</span>
        </button>}
        {directory.zoneOptions.map(option => <button key={option.value} type="button" aria-pressed={!showingOccupied && !scopedTitle && zone === option.value} onClick={() => { onOccupiedOnlyChange?.(false); onScopeChange?.('zone'); onZone(option.value); }} className={`min-h-[52px] shrink-0 px-4 rounded-xl font-bold text-base flex items-center justify-between gap-3 border ${!showingOccupied && !scopedTitle && zone === option.value ? 'bg-emerald-700 border-emerald-400 text-white' : 'bg-slate-800 border-slate-700 text-slate-200'}`}>
          <span>{getLocationName(option.label)}</span><span className="text-xs opacity-75">{option.count}</span>
        </button>)}
      </nav>
      <div className="flex flex-col flex-1 min-h-0 min-w-0">
        <div className="p-4 pb-2 shrink-0">
          <p className="text-sm text-slate-300 font-semibold">{directory.zoneOptions.some(option => option.label === currentTitle) ? getLocationName(currentTitle) : label(currentTitle)} · {directory.matches.length} {label('ta stol')}</p>
        </div>
        <div className="overflow-y-auto overscroll-contain p-4 pt-2 min-h-0" data-testid="waiter-zone-tables">
          <div className="grid grid-cols-2 gap-2 sm:gap-3 sm:grid-cols-[repeat(auto-fill,minmax(min(100%,208px),1fr))]">
            {(zone || showingOccupied || scopedTitle || directory.searching) && directory.matches.map(table => {
              const busy = table.is_occupied || table.status === 'occupied';
              const maintenance = table.status === 'maintenance';
              const reserved = table.status === 'reserved';
              const owner = tableWaiterId(table, now);
              const blocked = userId != null && owner != null && owner !== userId;
              const start = busy ? occupiedStart(table.occupied_since) : null;
              const waiterName = owner != null && table.assigned_waiter_name
                ? table.assigned_waiter_name : busy ? (table.serving_waiter_names || []).join(', ') : null;
              const prechecked = busy && !!table.precheck_locked; // O6: «Пречек» printed — orange like AliPos
              const actionDisabled = disabled || openingTableId != null || tableActions?.busyTableId != null;
              return <div key={table.id} data-table-id={table.id} className={`flex min-w-0 flex-col min-h-[96px] sm:min-h-[152px] rounded-2xl text-left border-2 overflow-hidden ${maintenance ? 'bg-slate-800 border-slate-600 opacity-50' : prechecked ? 'bg-orange-950/60 border-orange-500' : busy ? 'bg-slate-800 border-red-500' : reserved ? 'bg-slate-800 border-amber-500' : 'bg-slate-800 border-emerald-500'}`}>
                <button type="button" disabled={maintenance || actionDisabled} onClick={() => onSelect(table)} aria-label={tableDisplayName(table, label, getLocationName)} className="w-full flex-1 flex flex-col text-left active:scale-[.98] disabled:cursor-wait">
                <strong className={`block w-full px-2.5 sm:px-4 py-1.5 break-words text-lg sm:text-2xl text-white ${prechecked ? 'bg-orange-700' : busy ? 'bg-slate-700' : ''}`}>{tableDisplayName(table, label, getLocationName)}</strong>
                <span className="block w-full px-2.5 sm:px-4 pb-2">
                {(showingOccupied || transfer || scopedTitle) && !tableZone(table) && <span className="block mt-1 text-sm text-slate-300">{label('Zonasiz')}</span>}
                {busy && table.open_orders_count > 1 && <span data-testid="table-orders-count" className="block w-fit mt-2 px-2 py-0.5 rounded-md bg-sky-600 text-xs font-black text-white">{label('{0} ta buyurtma').replace('{0}', table.open_orders_count)}</span>}
                {prechecked && <span data-testid="table-precheck" className="block w-fit mt-2 px-2 py-0.5 rounded-md bg-orange-500 text-xs font-black text-white">{label('Пречек')}{table.precheck_locked ? ' 🔒' : ''}</span>}
                {showOccupiedDuration && busy && start && <span data-testid="table-opened-at" className="block mt-2 text-xs text-slate-300">{start}</span>}
                {busy && table.open_bill_total != null && <span data-testid="table-bill-total" className="block w-fit ml-auto mt-2 px-2 py-1 rounded-md bg-slate-700 text-lg font-bold text-white tabular-nums">{Number(table.open_bill_total).toLocaleString('ru-RU')}</span>}
                {busy && table.open_bill_due != null && table.open_bill_due !== table.open_bill_total && <span data-testid="table-bill-due" className="block mt-1 text-right text-sm text-emerald-200">{label('Qoldiq')}: {Number(table.open_bill_due).toLocaleString('ru-RU')}</span>}
                {openingTableId === table.id && <span role="status" className="block text-sm text-emerald-200">{label('Stol ochilmoqda...')}</span>}
                {(!busy || transfer) && <span className={`block mt-2 text-sm font-semibold ${busy ? 'text-red-300' : reserved ? 'text-amber-300' : 'text-emerald-300'}`}>{label(maintenance ? 'Ta’mirda' : busy ? 'Bandga qo‘shish' : reserved ? 'Bron qilingan' : "Bo'sh")}</span>}
                </span>
                </button>
                {busy && tableActions && <div className="grid grid-cols-3 gap-px sm:gap-1 border-t border-slate-600 p-0.5 sm:p-1.5" aria-label={label('Stol amallari')}>
                  {[
                    ['Naqd to‘landi — yopish', X, tableActions.onCheckout, 'text-amber-300 bg-amber-500/15'],
                    ['Joriy hisob chekini chiqarish', Printer, tableActions.onPrint, 'text-slate-100 bg-slate-700'],
                    ['Ko‘chirish / qo‘shish / almashtirish', ArrowRightLeft, tableActions.onTransfer, 'text-cyan-200 bg-cyan-500/15'],
                  ].map(([title, Icon, action, style]) => <button key={title} type="button" title={label(title)} aria-label={`${label(title)}: ${tableDisplayName(table, label, getLocationName)}`} disabled={actionDisabled} onClick={() => action(table)} className={`min-h-[44px] min-w-0 flex items-center justify-center rounded-lg disabled:opacity-40 ${style}`}><Icon size={22} /></button>)}
                </div>}
                {waiterName && <div data-testid="table-waiter" className={`px-3 py-1 bg-slate-700 text-center text-sm font-semibold break-words ${blocked ? 'text-amber-200' : 'text-slate-100'}`}>{label(waiterName)}</div>}
              </div>;
            })}
          </div>
          {!directory.matches.length && <p className="py-10 text-center text-slate-400">{label(loading ? 'Yuklanmoqda...' : directory.searching ? 'Bunday raqamli stol topilmadi' : showingOccupied ? 'Band stol yo‘q' : "Bu zonada stol yo'q")}</p>}
        </div>
      </div>
    </div>
  </section>;
}
