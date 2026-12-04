import React, { useEffect, useRef, useState } from 'react';
import { createPortal } from 'react-dom';
import { X } from 'lucide-react';
import { useDialogFocus } from '../../../hooks/useDialogFocus';
import { portionText } from '../../../utils/portionPrice';

/** O4: why is a dish the kitchen already has being cancelled? Opens from pos.cancelRequest. */
export default function CancelReasonDialog({ pos }) {
  const { cancelRequest } = pos;
  if (!cancelRequest) return null;
  // A fresh dialog per request, so a choice never carries over to the next dish.
  return <ReasonPicker key={`${cancelRequest.item.id}:${cancelRequest.cutQuantity}`} pos={pos} request={cancelRequest} />;
}

function ReasonPicker({ pos, request }) {
  const { allItems, cancelReasons, closeCancelReason, confirmCancelReason, getLocalizedName, label, loadCancelReasons } = pos;
  const [chosenId, setChosenId] = useState(null);
  const [comment, setComment] = useState('');
  const dialogRef = useDialogFocus(true, closeCancelReason);
  const commentRef = useRef(null);
  const chosen = cancelReasons.find(reason => reason.id === chosenId);
  const needsComment = !!chosen?.comment_required;
  const ready = chosen && (!needsComment || comment.trim().length >= 3);
  // The comment box is below the list: bring it into view, and type straight away when it is required.
  useEffect(() => {
    if (!chosenId || !commentRef.current) return;
    commentRef.current.scrollIntoView({ block: 'nearest' });
    if (needsComment) commentRef.current.focus();
  }, [chosenId, needsComment]);
  const { item, cutQuantity, amount } = request;
  const name = getLocalizedName(allItems.find(entry => entry.id === item.menu_item_id) || { name: item.menu_item_name }) || label('Taom');

  const confirm = () => {
    if (!ready) return;
    confirmCancelReason({ reason_id: chosen.id, reason_comment: comment.trim() || null });
  };

  return createPortal(
    <div className="fixed inset-0 z-[80] bg-black/80 flex items-end sm:items-center justify-center p-3"
      onClick={event => { if (event.target === event.currentTarget) closeCancelReason(); }}>
      <section ref={dialogRef} role="dialog" aria-modal="true" aria-labelledby="pos-cancel-reason-title" data-testid="cancel-reason-dialog"
        className="w-full max-w-md max-h-[90dvh] flex flex-col bg-slate-950 text-slate-100 border border-slate-700 rounded-2xl overflow-hidden">
        <header className="flex items-start justify-between gap-3 p-4 border-b border-slate-800 shrink-0">
          <div className="min-w-0">
            <h2 id="pos-cancel-reason-title" className="font-bold text-lg">{label('Bekor qilish sababi')}</h2>
            <p className="text-sm text-slate-400 break-words">{name} · × {portionText(cutQuantity)}
              {amount > 0 && <> · <span className="font-mono">{Number(amount).toLocaleString('uz-UZ')}</span></>}</p>
            <p className="text-xs text-amber-300 mt-1">{label('Bu taom oshxonaga yuborilgan.')}</p>
          </div>
          <button type="button" aria-label={label('Yopish')} onClick={closeCancelReason}
            className="w-11 h-11 shrink-0 flex items-center justify-center rounded-xl hover:bg-slate-800"><X size={22} /></button>
        </header>

        <div className="p-3 space-y-2 overflow-y-auto min-h-0" role="radiogroup" aria-labelledby="pos-cancel-reason-title">
          {cancelReasons.length === 0 && <div className="p-3 text-sm text-slate-400 space-y-3">
            <p>{label('Sabablar ro‘yxati yuklanmadi.')}</p>
            <button type="button" onClick={loadCancelReasons} className="min-h-[44px] px-4 rounded-xl bg-slate-800 font-semibold">{label('Qayta urinish')}</button>
          </div>}
          {cancelReasons.map(reason => (
            <button key={reason.id} type="button" role="radio" aria-checked={reason.id === chosenId}
              onClick={() => setChosenId(reason.id)}
              className={`w-full min-h-[52px] px-4 py-3 rounded-xl border text-left flex items-center justify-between gap-3 ${
                reason.id === chosenId ? 'border-rose-500 bg-rose-500/15' : 'border-slate-700 bg-slate-900 hover:bg-slate-800'}`}>
              <span className="font-semibold break-words">{label(reason.name)}</span>
              {reason.write_off && <span className="text-xs text-amber-300 shrink-0">{label('Hisobdan chiqariladi')}</span>}
            </button>
          ))}
          {chosen && <label className="block text-sm text-slate-300 pt-1">
            {label(needsComment ? 'Izoh (majburiy)' : 'Izoh (ixtiyoriy)')}
            <textarea ref={commentRef} rows={2} value={comment} maxLength={300} onChange={event => setComment(event.target.value)}
              className="block w-full mt-1 p-3 rounded-xl bg-slate-900 border border-slate-700 text-slate-100 resize-none" />
          </label>}
        </div>

        <footer className="grid grid-cols-2 gap-2 p-3 border-t border-slate-800 shrink-0">
          <button type="button" onClick={closeCancelReason} className="min-h-[52px] rounded-xl bg-slate-800 font-bold">{label('Orqaga')}</button>
          <button type="button" onClick={confirm} disabled={!ready}
            className="min-h-[52px] rounded-xl bg-rose-600 font-bold disabled:opacity-40">{label('Taomni bekor qilish')}</button>
        </footer>
      </section>
    </div>, document.body);
}
