
import React from 'react';
import WaiterTablePicker from '../../../components/WaiterTablePicker';
import CounterOrderPicker from '../../../components/CounterOrderPicker';
import { BellRing, CheckCircle2, AlertCircle, RefreshCw } from 'lucide-react';
import WaiterTopBar from './WaiterTopBar';
import CallsScreen from './CallsScreen';
import ReadyScreen from './ReadyScreen';
import OrderScreen from './OrderScreen';
import PosDialogs from './PosDialogs';
import PrinterAlertLine from '../../../components/PrinterAlertLine';
import ConnectionIndicator from '../../../components/ConnectionIndicator';

/** The current RestAron waiter screen and admin till. Logic lives in ../pos/useWaiterPos.js. */
export default function ClassicWaiterView({ pos, design = 'classic' }) {
  const { activeTab, browsingCounterOrders, browsingTables, calls, compactMenu, createCounterOrder, discardQueue, insideAdminOrder, isPrivileged, label, loadError, loadInitialData, loading, mobileTab, modeSwitchBusy, mutationStatus, openCounterOrder, openTable, openingCounterOrderId, openingTableId, orderReadError, orderType, orders, readyOrders, reloadActiveOrder, retryQueue, selectedZone, setActiveTab, setSelectedZone, setShowOccupiedTables, setTableScope, showOccupiedTables, tableCardActions, tableScope, tables, ui, useAdminOrderModes, user } = pos;
  return (
    <div className="dunyo-pos relative h-full min-h-0 overflow-hidden bg-slate-950 text-slate-100 flex flex-col font-sans select-none" data-menu-layout={compactMenu ? 'compact' : undefined} data-mobile-view={mobileTab} data-testid="pos-workspace" data-waiter-design={design}>
      {/* 3. Ma'lumot yuklanmadi qizil blok + Qayta urinish tugmasi */}
      {loadError && (
        <div className="bg-red-950/95 border-b border-red-700 text-red-200 px-4 py-2.5 flex items-center justify-between gap-4 shadow-lg shrink-0 z-40">
          <div className="flex items-center gap-2 text-xs sm:text-sm font-semibold">
            <AlertCircle className="w-4 h-4 text-red-400 shrink-0" />
            <span>{label("Ma'lumot yuklanmadi:")}{ui(loadError)}</span>
          </div>
          <button
            onClick={() => loadInitialData()}
            className="flex items-center gap-1.5 px-3 py-1 bg-red-600 hover:bg-red-500 text-white rounded-lg text-xs font-bold transition-all shrink-0 active:scale-95 shadow"
          >
            <RefreshCw className="w-3.5 h-3.5" />
            <span>{label("Qayta urinish")}</span>
          </button>
        </div>
      )}

      {/* Printer chop eta olmasa kassaga ogohlantirish (ofitsiantga ko'rinmaydi) */}
      <PrinterAlertLine />

      {/* ─── Yuqori panel ──────────────────────────────────────────── */}
      {!insideAdminOrder && (isPrivileged || activeTab !== 'pos') && <WaiterTopBar pos={pos} />}

      {mutationStatus.pending > 0 && <div role={mutationStatus.error ? 'alert' : 'status'} className={`px-3 py-2 text-xs flex flex-wrap items-center gap-2 ${mutationStatus.error ? 'shrink-0 bg-red-950 text-red-200' : 'absolute bottom-16 left-3 z-30 pointer-events-none rounded-lg shadow-lg bg-slate-800 text-slate-200'}`}>
        <span className="flex-1">{label(mutationStatus.error ? 'Saqlash tasdiqlanmadi. Bajarilmagan amallar navbatda.' : 'Saqlanmoqda...')}{mutationStatus.error?.message && ` ${label(mutationStatus.error.message)}`}</span>
        {mutationStatus.error && <><button type="button" className="min-h-[44px] px-3 rounded-lg bg-emerald-700 font-bold" onClick={retryQueue}>{label('Qayta urinish')}</button>
          <button type="button" className="min-h-[44px] px-3 underline" onClick={discardQueue}>{label('Navbatni bekor qilish')}</button></>}
      </div>}
      {orderReadError && !browsingTables && <div role="alert" className="shrink-0 flex items-center justify-between gap-2 px-3 py-2 bg-red-950 text-red-200 text-xs">
        <span>{label('Hisob yuklanmadi. Taom qo‘shishdan oldin qayta urining.')}</span>
        <button type="button" className="min-h-[44px] px-3 font-bold underline" onClick={reloadActiveOrder}>{label('Qayta urinish')}</button>
      </div>}

      {/* ─── Main Content Tabs ───────────────────────────────────────── */}
      {activeTab === 'calls' ? (
        <CallsScreen pos={pos} />
      ) : activeTab === 'ready' ? (
        <ReadyScreen pos={pos} />
      ) : useAdminOrderModes && browsingCounterOrders && orderType !== 'table' ? (
        <CounterOrderPicker orders={orders} type={orderType} label={label} loading={loading} openingOrderId={openingCounterOrderId} disabled={modeSwitchBusy} onCreate={createCounterOrder} onSelect={openCounterOrder} />
      ) : browsingTables && orderType === 'table' ? (
        <WaiterTablePicker tableActions={tableCardActions} showOccupiedDuration occupiedOnly={showOccupiedTables} onOccupiedOnlyChange={useAdminOrderModes ? setShowOccupiedTables : undefined} disabled={mutationStatus.pending > 0}
          userId={user?.role === 'waiter' ? user.id : undefined} scope={tableScope}
          onScopeChange={user?.role === 'waiter' ? setTableScope : undefined} openingTableId={openingTableId}
          headingActions={!isPrivileged && <div className="flex gap-2">
            <ConnectionIndicator />
            <button type="button" aria-label={`${label('Tayyor')} (${readyOrders.length})`} onClick={() => setActiveTab('ready')} className="relative min-w-[44px] min-h-[44px] rounded-xl bg-emerald-900 border border-emerald-500 flex items-center justify-center text-emerald-200"><CheckCircle2 size={20} />{readyOrders.length > 0 && <span className="absolute -top-1 -right-1 bg-emerald-500 text-slate-950 rounded-full px-1.5 text-xs font-bold">{readyOrders.length}</span>}</button>
            {user?.role !== 'cashier' && <button type="button" aria-label={`${label('Chaqiruvlar')}${calls.length ? ` (${calls.length})` : ''}`} onClick={() => setActiveTab('calls')} className="relative min-w-[44px] min-h-[44px] rounded-xl bg-slate-800 border border-slate-600 flex items-center justify-center text-slate-200"><BellRing size={20} />{calls.length > 0 && <span className="absolute -top-1 -right-1 bg-red-600 text-white rounded-full px-1.5 text-xs font-bold">{calls.length}</span>}</button>}
          </div>} tables={tables} zone={selectedZone} onZone={setSelectedZone} label={label} loading={loading} onSelect={openTable} />
      ) : (
        <OrderScreen pos={pos} />
      )}

      <PosDialogs pos={pos} />
    </div>
  );
}
