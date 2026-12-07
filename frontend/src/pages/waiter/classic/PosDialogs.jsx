import { useLanguage } from '../../../context/LanguageContext';

import PortionPriceDialog from '../../../components/PortionPriceDialog';
import { createPortal } from 'react-dom';
import React from 'react';
import { ThermalReceiptModal } from '../../../components/ThermalReceiptModal';
import CheckoutModal from '../../../components/CheckoutModal';
import WaiterTablePicker from '../../../components/WaiterTablePicker';
import ReceiptPrintChoice from '../../../components/ReceiptPrintChoice';
import { tableDisplayName } from '../../../utils/tableDirectory';
import { X } from 'lucide-react';
import WeightDialog from './WeightDialog';
import TransferDialog from './TransferDialog';
import CancelReasonDialog from './CancelReasonDialog';

/** Every dialog of the order screen; each one opens from pos state. */
export default function PosDialogs({ pos }) {
  const { getLocationName } = useLanguage();
  const { activeOrder, canCheckout, checkoutModalOpen, customerDetailsOpen, customerDialogRef, customerName, customerPhone, deliveryAddress, handleCheckoutPaid, handleSaveNotes, handleSavePortion, kitchenNote, kitchenNoteModalOpen, label, loading, mutationStatus, orderPickerRef, orderSearch, orderType, orders, pickCounterOrder, pickTableFromBrowser, receiptChoice, receiptModalOpen, receiptModalTitle, restaurantId, savingSize, selectedTable, selectedZone, setCheckoutModalOpen, setCustomerDetailsOpen, setCustomerName, setCustomerPhone, setDeliveryAddress, setKitchenNote, setKitchenNoteModalOpen, setOrderSearch, setReceiptChoice, setReceiptModalOpen, setSelectedZone, setShowOccupiedTables, setShowOrderPicker, setShowTableBrowser, setSizeModalItem, showOccupiedTables, showOrderPicker, showTableBrowser, showToast, sizeModalItem, startCounterOrderDraft, tableCardActions, tablePickerRef, tables, thermalPrintDocument, thermalReceiptText, useAdminOrderModes } = pos;
  return (
    <>
      {customerDetailsOpen && createPortal(<div className="fixed inset-0 z-[75] bg-black/75 flex items-center justify-center p-3" onClick={event => { if (event.target === event.currentTarget) setCustomerDetailsOpen(false); }}>
        <section ref={customerDialogRef} role="dialog" aria-modal="true" aria-labelledby="pos-customer-title" className="w-full max-w-lg max-h-[85dvh] overflow-y-auto bg-slate-950 text-slate-100 border border-slate-700 rounded-2xl p-4 space-y-4">
          <div className="flex justify-between items-center"><h2 id="pos-customer-title" className="font-bold text-lg">{label('Mijoz ma’lumotlari')}</h2><button aria-label={label('Yopish')} onClick={() => setCustomerDetailsOpen(false)} className="w-11 h-11 flex items-center justify-center rounded-lg hover:bg-slate-800"><X size={22} /></button></div>
          {activeOrder ? <dl className="space-y-3 text-sm">
            <div><dt className="text-slate-400">{label('Mijoz ismi')}</dt><dd className="font-semibold break-words">{activeOrder.customer_name || '—'}</dd></div>
            <div><dt className="text-slate-400">{label('Telefon')}</dt><dd>{activeOrder.customer_phone || '—'}</dd></div>
            {orderType === 'delivery' && <div><dt className="text-slate-400">{label('Manzil')}</dt><dd className="break-words">{activeOrder.delivery_address || '—'}</dd></div>}
          </dl> : <div className="space-y-3">
            <label className="block text-sm text-slate-300">{label('Mijoz ismi')}<input autoComplete="off" value={customerName} onChange={event => setCustomerName(event.target.value)} placeholder={label('Mijoz ismi')} className="block w-full mt-1 px-3 h-12 rounded-xl bg-slate-900 border border-slate-700" /></label>
            <label className="block text-sm text-slate-300">{label('Telefon')}<input type="tel" autoComplete="off" value={customerPhone} onChange={event => setCustomerPhone(event.target.value)} placeholder="+998 90 123 45 67" className="block w-full mt-1 px-3 h-12 rounded-xl bg-slate-900 border border-slate-700" /></label>
            {orderType === 'delivery' && <label className="block text-sm text-slate-300">{label('Manzil')}<textarea value={deliveryAddress} onChange={event => setDeliveryAddress(event.target.value)} rows={2} className="block w-full mt-1 p-3 rounded-xl bg-slate-900 border border-slate-700" /></label>}
          </div>}
          <button onClick={() => setCustomerDetailsOpen(false)} className="w-full min-h-[48px] rounded-xl font-bold bg-emerald-600">{label(activeOrder ? 'Yopish' : 'Davom etish')}</button>
        </section>
      </div>, document.body)}

      {showOrderPicker && createPortal(<div className="fixed inset-0 z-[75] bg-black/75 flex items-center justify-center p-3" onClick={event => { if (event.target === event.currentTarget) setShowOrderPicker(false); }}>
        <section ref={orderPickerRef} role="dialog" aria-modal="true" aria-labelledby="pos-order-picker-title" className="w-full max-w-xl max-h-[85dvh] flex flex-col bg-slate-950 text-slate-100 border border-slate-700 rounded-2xl overflow-hidden">
          <div className="p-4 border-b border-slate-800 shrink-0">
            <div className="flex justify-between items-center mb-3"><h2 id="pos-order-picker-title" className="font-bold text-lg">{label('Buyurtma tanlash')}</h2><button aria-label={label('Yopish')} onClick={() => setShowOrderPicker(false)} className="w-11 h-11 flex items-center justify-center rounded-lg hover:bg-slate-800"><X size={22} /></button></div>
            <input aria-label={label('Buyurtma qidirish')} placeholder={label('Raqam, ism yoki telefon...')} value={orderSearch} onChange={event => setOrderSearch(event.target.value)} className="w-full h-12 rounded-xl px-3 bg-slate-900 border border-slate-700" />
            <button onClick={startCounterOrderDraft} className="mt-3 w-full min-h-[48px] rounded-xl bg-emerald-600 font-bold">{label('+ Yangi zakaz')}</button>
          </div>
          <div className="p-3 space-y-2 overflow-y-auto min-h-0" data-testid="pos-open-orders">
            {orders.filter(order => order.order_type === orderType && !order.is_paid && !['cancelled', 'completed'].includes(order.status) && `${order.order_number} ${order.customer_name || ''} ${order.customer_phone || ''}`.toLowerCase().includes(orderSearch.trim().toLowerCase())).map(order => <button key={order.id} onClick={() => pickCounterOrder(order)} className={`w-full min-h-[64px] p-3 text-left rounded-xl border ${activeOrder?.id === order.id ? 'border-amber-400 bg-amber-500/10' : 'border-slate-700 bg-slate-900 hover:border-emerald-500'}`}>
              <span className="flex justify-between gap-3"><strong>{order.order_number}</strong><span className="font-mono text-emerald-400">{Number(order.total || 0).toLocaleString('uz-UZ')}</span></span>
              <span className="block text-sm text-slate-400 truncate mt-1">{order.customer_name || '—'} {order.customer_phone || ''}</span>
            </button>)}
          </div>
        </section>
      </div>, document.body)}

      {showTableBrowser && <div className="fixed inset-0 z-[70] bg-black/70 backdrop-blur-sm flex items-center justify-center p-3 sm:p-6" onClick={event => { if (event.target === event.currentTarget) setShowTableBrowser(false); }}>
        <section ref={tablePickerRef} role="dialog" aria-modal="true" aria-labelledby="pos-table-picker-title" className="w-full max-w-4xl max-h-[85dvh] flex flex-col rounded-2xl border border-slate-700 bg-slate-950 shadow-2xl overflow-hidden">
          <div className="flex items-center justify-between px-4 py-3 border-b border-slate-800 shrink-0">
            <h2 id="pos-table-picker-title" className="text-xl font-bold">{label('Stol tanlash')}</h2>
            <button type="button" aria-label={label('Yopish')} onClick={() => setShowTableBrowser(false)} className="w-11 h-11 flex items-center justify-center rounded-xl hover:bg-slate-800"><X size={22} /></button>
          </div>
          <WaiterTablePicker tableActions={tableCardActions} showOccupiedDuration occupiedOnly={showOccupiedTables} onOccupiedOnlyChange={useAdminOrderModes ? setShowOccupiedTables : undefined} disabled={useAdminOrderModes && mutationStatus.pending > 0}
            tables={tables} zone={selectedZone} onZone={setSelectedZone} label={label} loading={loading} onSelect={pickTableFromBrowser} />
        </section>
      </div>}

      <WeightDialog pos={pos} />

      {sizeModalItem && (
        <PortionPriceDialog key={sizeModalItem.id} item={sizeModalItem} label={label} saving={savingSize}
          onSave={handleSavePortion} onClose={() => setSizeModalItem(null)} />
      )}

      {/* ─── Kitchen Note Modal (Комент. к кухne) ───────────────────── */}
      {kitchenNoteModalOpen && (
        <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-black/75 backdrop-blur-sm animate-in fade-in">
          <div className="scrollable-dialog bg-slate-900 border border-slate-800 rounded-2xl max-w-sm w-full p-5 shadow-2xl">
            <h3 className="text-sm font-bold text-white mb-2">{label("Oshxonaga izoh (Комент. к кухне)")}</h3>
            <textarea
              rows={3}
              value={kitchenNote}
              onChange={(e) => setKitchenNote(e.target.value)}
              placeholder={label("Masalan: Achchiq bo'lmasin, piyozsiz...")}
              className="w-full p-3 rounded-xl bg-slate-950 border border-slate-800 text-sm text-white focus:outline-none focus:border-teal-500 resize-none mb-4"
            />
            <div className="flex justify-end gap-2">
              <button
                onClick={() => setKitchenNoteModalOpen(false)}
                className="min-h-[44px] px-4 py-2 text-sm text-slate-400 hover:text-white flex items-center"
              >{label("Bekor qilish")}</button>
              <button
                onClick={handleSaveNotes}
                className="min-h-[44px] px-5 py-2 rounded-xl bg-teal-600 text-white font-bold text-sm hover:bg-teal-500 flex items-center"
              >{label("Saqlash")}</button>
            </div>
          </div>
        </div>
      )}

      {receiptChoice && <ReceiptPrintChoice receipt={receiptChoice} label={label} onClose={() => setReceiptChoice(null)}
        onQueued={() => showToast(label('Chek printer navbatiga qo‘shildi.'), 'info')} />}

      {/* ─── Kassa To'lov Oynasi (CheckoutModal) — Faqat Admin/Kassir uchun ─── */}
      {canCheckout && (
        <CheckoutModal
          isOpen={checkoutModalOpen}
          onClose={() => setCheckoutModalOpen(false)}
          order={activeOrder}
          tableLabel={selectedTable ? tableDisplayName(selectedTable, label, getLocationName) : label('Stol buyurtmasi')}
          onPaid={handleCheckoutPaid}
        />
      )}

      <TransferDialog pos={pos} />

      <CancelReasonDialog pos={pos} />

      {/* ─── Xprinter Thermal Receipt Modal ─────────────────────────── */}
      <ThermalReceiptModal
        isOpen={receiptModalOpen}
        onClose={() => setReceiptModalOpen(false)}
        title={receiptModalTitle}
        rawText={thermalReceiptText}
        printDocument={thermalPrintDocument}
        restaurantId={restaurantId}
        paperWidth={80}
      />
    </>
  );
}
