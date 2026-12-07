import { useLanguage } from '../../../context/LanguageContext';

import React from 'react';
import WaiterTablePicker from '../../../components/WaiterTablePicker';
import { tableDisplayName } from '../../../utils/tableDirectory';
import { X, ArrowRightLeft } from 'lucide-react';

/** Move / add to another bill / swap two busy tables. */
export default function TransferDialog({ pos }) {
  const { getLocationName } = useLanguage();
  const { activeOrder, handleMergeAccounts, handleTransferTable, isPrivileged, label, mergePreview, selectedTable, setMergePreview, setSwapMode, setTransferModalOpen, setTransferZone, swapMode, tables, transferDialogRef, transferLoading, transferModalOpen, transferZone } = pos;
  return (
    <>
      {transferModalOpen && selectedTable && (
        <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-black/80 backdrop-blur-sm animate-in fade-in">
          <div ref={transferDialogRef} role="dialog" aria-modal="true" aria-labelledby="table-transfer-title" className="bg-slate-900 border border-slate-800 rounded-3xl max-w-4xl w-full p-4 shadow-2xl h-[85dvh] flex flex-col min-h-0">
            <div className="flex items-center justify-between pb-2 border-b border-slate-800 mb-3">
              <div className="flex items-center gap-2">
                <ArrowRightLeft className="w-4 h-4 text-amber-400" />
                <h3 id="table-transfer-title" className="text-white font-extrabold text-sm sm:text-base">{label('Ko‘chirish / qo‘shish / almashtirish')}</h3>
              </div>
              <button
                type="button"
                disabled={transferLoading}
                onClick={() => setTransferModalOpen(false)}
                className="min-w-[44px] min-h-[44px] rounded-xl bg-slate-800 text-slate-400 hover:text-white flex items-center justify-center"
              >
                <X className="w-4 h-4" />
              </button>
            </div>

            <p className="shrink-0 mb-3 font-semibold text-emerald-300">{tableDisplayName(selectedTable, label, getLocationName)}{activeOrder?.order_number ? ` · ${activeOrder.order_number}` : ''}</p>
            {!mergePreview && isPrivileged && <div className="grid grid-cols-2 gap-2 mb-3 shrink-0">
              <button type="button" disabled={transferLoading} aria-pressed={!swapMode} onClick={() => setSwapMode(false)} className={`min-h-[44px] rounded-xl text-sm px-2 ${!swapMode ? 'bg-emerald-700' : 'bg-slate-800'}`}>{label('Ko‘chirish / hisoblarni qo‘shish')}</button>
              <button type="button" disabled={transferLoading} aria-pressed={swapMode} onClick={() => setSwapMode(true)} className={`min-h-[44px] rounded-xl text-sm px-2 ${swapMode ? 'bg-cyan-700' : 'bg-slate-800'}`}>{label('Ikki band stolni almashtirish')}</button>
            </div>}
            {mergePreview?.action === 'swap' ? <div className="flex-1 min-h-0 overflow-y-auto p-3 space-y-4">
              <p className="text-lg font-bold">{mergePreview.source_label} ↔ {mergePreview.target_label}</p>
              <p>{mergePreview.source_number}: {mergePreview.source_total.toLocaleString('ru-RU')} {label("so'm")}</p>
              <p>{mergePreview.target_number}: {mergePreview.target_total.toLocaleString('ru-RU')} {label("so'm")}</p>
              <p className="text-sm text-slate-300">{label('Hisoblar, ofitsiantlar va avanslar o‘z stoli bilan almashadi. Summalar o‘zgarmaydi.')}</p>
              <button type="button" disabled={transferLoading} onClick={handleMergeAccounts} className="w-full min-h-[48px] rounded-xl bg-cyan-700 font-bold disabled:opacity-40">{label(transferLoading ? 'Saqlanmoqda...' : 'Stollarni almashtirish')}</button>
              <button type="button" disabled={transferLoading} onClick={() => setMergePreview(null)} className="w-full min-h-[44px] underline">{label('Boshqa stol tanlash')}</button>
            </div> : mergePreview ? <div className="flex-1 min-h-0 overflow-y-auto p-3 space-y-4 text-slate-200">
              <p className="font-bold text-base">{mergePreview.source_label} → {mergePreview.target_label}</p>
              <p className="text-xs text-slate-400">{mergePreview.source_number} → {mergePreview.target_number}</p>
              <p>{label('Qabul qiluvchi stolning xizmat foizi va ofitsianti qo‘llanadi.')}</p>
              <dl className="space-y-3 text-sm">
                <div className="flex justify-between gap-3"><dt>{label('Ofitsiant')}</dt><dd>{mergePreview.waiter_name || '—'}</dd></div>
                <div className="flex justify-between gap-3"><dt>{label('Xizmat haqi')}</dt><dd>{mergePreview.service_fee_percent}%</dd></div>
                <div className="flex justify-between gap-3"><dt>{label('Avvalgi jami')}</dt><dd>{(mergePreview.source_total + mergePreview.target_total).toLocaleString('uz-UZ')}</dd></div>
                <div className="flex justify-between gap-3 text-xl font-bold text-white"><dt>{label('Yangi jami')}</dt><dd>{mergePreview.total.toLocaleString('uz-UZ')}</dd></div>
                <div className="flex justify-between gap-3"><dt>{label('Avans')}</dt><dd>{mergePreview.deposit_amount.toLocaleString('uz-UZ')}</dd></div>
                <div className="flex justify-between gap-3"><dt>{label('To‘lash qoldi')}</dt><dd>{mergePreview.amount_due.toLocaleString('uz-UZ')}</dd></div>
              </dl>
              <button type="button" disabled={transferLoading} onClick={handleMergeAccounts} className="w-full min-h-[48px] rounded-xl bg-emerald-700 font-bold disabled:opacity-40">{label(transferLoading ? 'Saqlanmoqda...' : 'Hisoblarni birlashtirish')}</button>
              <button type="button" disabled={transferLoading} onClick={() => setMergePreview(null)} className="w-full min-h-[44px] underline">{label('Boshqa stol tanlash')}</button>
            </div> : <>
            <p className="text-sm text-slate-300 mb-3">{label(swapMode ? 'Almashtiriladigan band stolni tanlang.' : 'Bo‘sh stolga ko‘chiring yoki band stol hisobiga qo‘shing.')}</p>

            <WaiterTablePicker tables={tables.filter(table => table.id !== selectedTable.id && (!swapMode || table.open_orders_count > 0))} zone={transferZone} onZone={setTransferZone} label={label} loading={false} disabled={transferLoading} transfer onSelect={table => handleTransferTable(table.id)} />
            </>}

            <div className="flex justify-end">
              <button
                type="button"
                disabled={transferLoading}
                onClick={() => setTransferModalOpen(false)}
                className="min-h-[44px] px-5 py-2 rounded-xl bg-slate-800 text-sm text-slate-300 font-bold hover:bg-slate-700 flex items-center"
              >{label("Bekor qilish")}</button>
            </div>
          </div>
        </div>
      )}
    </>
  );
}
