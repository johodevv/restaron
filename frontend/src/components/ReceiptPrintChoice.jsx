import { useUiLabel } from '../context/LanguageContext';
import React, { useRef, useState } from 'react';
import api from '../utils/api';
import { useDialogFocus } from '../hooks/useDialogFocus';

export default function ReceiptPrintChoice({ receipt, label, onClose, onQueued }) {
  const ui = useUiLabel();
  const [printing, setPrinting] = useState(false);
  const [error, setError] = useState('');
  const lock = useRef(false);
  const close = () => { if (!lock.current) onClose(); };
  const dialogRef = useDialogFocus(true, close);
  const print = async () => {
    if (lock.current) return;
    lock.current = true; setPrinting(true); setError('');
    try {
      if (!receipt.receipt_id) throw new Error(label('Chekni arxivdan chiqaring.'));
      const result = await api.post(`/orders/${receipt.order_id}/checkout-print`, { receipt_id: receipt.receipt_id },
        { idempotent: true });
      onQueued(result); onClose();
    } catch (error) { setError(error.message); }
    finally { lock.current = false; setPrinting(false); }
  };
  return <div className="fixed inset-0 z-[80] bg-black/80 p-4 flex items-center justify-center">
    <section ref={dialogRef} role="dialog" aria-modal="true" aria-labelledby="receipt-choice-title" className="w-full max-w-sm max-h-[90dvh] overflow-y-auto rounded-2xl bg-slate-900 border border-slate-600 p-5 shadow-2xl">
      <p className="text-emerald-300 text-sm mb-2">{label('Hisob naqd to‘langan deb yopildi.')}</p>
      <h2 id="receipt-choice-title" className="text-xl font-bold mb-4">{label('Chek chiqarilsinmi?')}</h2>
      {error && <p role="alert" className="text-red-200 text-sm mb-4">{ui(error)}</p>}
      <div className="grid grid-cols-2 gap-3">
        <button type="button" disabled={printing} onClick={print} className="min-h-[48px] rounded-xl bg-emerald-600 text-white font-bold disabled:opacity-40">{label(printing ? 'Saqlanmoqda...' : 'Ha')}</button>
        <button type="button" disabled={printing} onClick={close} className="min-h-[48px] rounded-xl bg-slate-700 text-white font-bold disabled:opacity-40">{label('Yo‘q')}</button>
      </div>
    </section>
  </div>;
}
