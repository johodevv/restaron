import React, { useState } from 'react';
import { Circle, CircleDot } from 'lucide-react';
import { useNavigationOverlay } from '../../../hooks/useNavigationOverlay';
import { tableDisplayName } from '../../../utils/tableDirectory';
import Sheet from '../alipos/Sheet';
import { money } from '../alipos/tableModel';
import { cardAmount } from './tillModel';

/** «Отменить заказ»: the whole bill of one table, with a reason from the admin's list. */
export function TillCancelDialog({ pos, table, onClose }) {
  const { cancelReasons, cancellingOrderId, cancelTableOrder, label, loadCancelReasons } = pos;
  const [chosenId, setChosenId] = useState(null);
  const [comment, setComment] = useState('');
  useNavigationOverlay('till-cancel', true, open => { if (!open) onClose(); });
  const chosen = cancelReasons.find(reason => reason.id === chosenId);
  const needsComment = Boolean(chosen?.comment_required);
  const ready = chosen && (!needsComment || comment.trim().length >= 3) && cancellingOrderId == null;
  const confirm = async () => {
    // The window stays open if the server refuses (a cashier cannot cancel a bill the kitchen has).
    if (await cancelTableOrder(table, { reason_id: chosen.id, reason_comment: comment.trim() || null })) onClose();
  };
  return <Sheet center title={label('Buyurtmani bekor qilish')} sub={`${tableDisplayName(table, label)} · ${money(cardAmount(table))} ${label('so‘m')}`}
    onClose={onClose} closeLabel={label('Yopish')} data-testid="till-cancel-dialog">
    {cancelReasons.length === 0 && <>
      <p className="ap-notice ap-bad">{label('Sabablar ro‘yxati yuklanmadi.')}</p>
      <button type="button" className="ap-btn ap-btn--soft" onClick={loadCancelReasons}>{label('Qayta urinish')}</button>
    </>}
    <div className="ap-choices" role="radiogroup" aria-label={label('Bekor qilish sababi')}>
      {cancelReasons.map(reason => {
        const on = reason.id === chosenId;
        const Icon = on ? CircleDot : Circle;
        return <button key={reason.id} type="button" role="radio" aria-checked={on} className="ap-choice" onClick={() => setChosenId(reason.id)}>
          <Icon size={19} aria-hidden="true" /><span className="ap-grow"><b>{label(reason.name)}</b>{reason.write_off && <em className="ap-warn">{label('Hisobdan chiqariladi')}</em>}</span>
        </button>;
      })}
    </div>
    {chosen && <textarea className="ap-textarea" rows={2} maxLength={300} value={comment} onChange={event => setComment(event.target.value)}
      aria-label={label(needsComment ? 'Izoh (majburiy)' : 'Izoh (ixtiyoriy)')} placeholder={label(needsComment ? 'Izoh (majburiy)' : 'Izoh (ixtiyoriy)')} />}
    <div className="ap-two">
      <button type="button" className="ap-btn ap-btn--soft" onClick={onClose}>{label('Orqaga')}</button>
      <button type="button" className="ap-btn ap-btn--danger" data-testid="till-cancel-confirm" disabled={!ready} onClick={confirm}>{label('Buyurtmani bekor qilish')}</button>
    </div>
  </Sheet>;
}

/** The card's ✓ closes the bill as paid in cash at once, so it asks first. */
export function TillCashDialog({ pos, table, onClose }) {
  const { label, tableCardActions } = pos;
  useNavigationOverlay('till-cash', true, open => { if (!open) onClose(); });
  return <Sheet center title={label('Naqd to‘landi — yopish')} sub={tableDisplayName(table, label)} onClose={onClose} closeLabel={label('Yopish')} data-testid="till-cash-dialog">
    <p className="till-amount" data-testid="till-cash-amount">{money(cardAmount(table))} {label('so‘m')}</p>
    <p className="ap-notice">{label('Hisob naqd to‘lov bilan yopiladi.')}</p>
    <div className="ap-two">
      <button type="button" className="ap-btn ap-btn--soft" onClick={onClose}>{label('Orqaga')}</button>
      <button type="button" className="ap-btn ap-btn--pri" data-testid="till-cash-confirm" disabled={tableCardActions?.busyTableId != null}
        onClick={() => { onClose(); tableCardActions.onCheckout(table); }}>{label('Naqd yopish')}</button>
    </div>
  </Sheet>;
}
