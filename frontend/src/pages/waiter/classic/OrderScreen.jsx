import { useLanguage } from '../../../context/LanguageContext';

import React from 'react';
import { tableDisplayName } from '../../../utils/tableDirectory';
import { CheckCircle2, ArrowLeft } from 'lucide-react';
import OrderPanel from './OrderPanel';
import MenuPanel from './MenuPanel';

/** Inside a table or counter order: phone navigation, the bill and the menu side by side. */
export default function OrderScreen({ pos }) {
  const { getLocationName } = useLanguage();
  const { activeOrder, insideAdminOrder, isPrivileged, label, goToTables, mobileTab, modeSwitchBusy, mutationStatus, orderListBackLabel, orderType, readyOrders, selectAdminOrderMode, selectedTable, setActiveTab, setBrowsingTables, setMobileTab } = pos;
  return (
        <div className="flex-1 flex flex-col min-h-0 overflow-hidden">
          <nav aria-label={label('Buyurtma ko‘rinishi')} className="pos-mobile-navigation lg:hidden shrink-0 flex items-center gap-2 px-2 py-1.5 border-b border-slate-700 bg-slate-950">
            {insideAdminOrder && <button type="button" aria-label={orderListBackLabel} title={orderListBackLabel} disabled={modeSwitchBusy} onClick={() => selectAdminOrderMode(orderType)} className="min-w-[44px] min-h-[44px] rounded-xl bg-slate-800 flex items-center justify-center disabled:opacity-50"><ArrowLeft size={20} /></button>}
            {!isPrivileged && <button type="button" aria-label={label('Stollarga qaytish')} disabled={mutationStatus.pending > 0} onClick={goToTables} className="min-w-[44px] min-h-[44px] rounded-xl bg-slate-800 flex items-center justify-center disabled:opacity-40"><ArrowLeft size={20} /></button>}
            {!isPrivileged && readyOrders.length > 0 && <button type="button" aria-label={`${label('Tayyor')} (${readyOrders.length})`} onClick={() => setActiveTab('ready')} className="relative min-w-[44px] min-h-[44px] rounded-xl bg-emerald-900 border border-emerald-500 flex items-center justify-center text-emerald-200"><CheckCircle2 size={20} /><span className="absolute -top-1 -right-1 bg-emerald-500 text-slate-950 rounded-full px-1.5 text-xs font-bold">{readyOrders.length}</span></button>}
            <span className="flex-1 min-w-0 text-xs font-bold truncate">
              {orderType === 'table' ? tableDisplayName(selectedTable, label, getLocationName) : activeOrder?.order_number || label('+ Yangi zakaz')}
            </span>
            <button type="button" aria-pressed={mobileTab === 'menu'} onClick={() => setMobileTab('menu')} className={`min-h-[44px] px-3 rounded-xl text-sm font-bold ${mobileTab === 'menu' ? 'bg-emerald-700 text-white' : 'bg-slate-800 text-slate-300'}`}>{label('Taomlar')}</button>
            <button type="button" aria-pressed={mobileTab === 'cart'} onClick={() => setMobileTab('cart')} className={`min-h-[44px] px-3 rounded-xl text-sm font-bold ${mobileTab === 'cart' ? 'bg-emerald-700 text-white' : 'bg-slate-800 text-slate-300'}`}>{label('Buyurtma')} ({activeOrder?.items?.length ?? 0})</button>
          </nav>
          <div className="flex-1 flex flex-col lg:flex-row overflow-hidden min-h-0">
            <OrderPanel pos={pos} />

            <MenuPanel pos={pos} />
        </div>
      </div>
  );
}
