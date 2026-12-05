import React, { useEffect, useRef, useState } from 'react';
import { Circle, CircleDot, Delete } from 'lucide-react';
import { kitchenSentQuantity } from '../../../utils/kitchenPermissions';
import { tableDisplayName } from '../../../utils/tableDirectory';
import { useNavigationOverlay } from '../../../hooks/useNavigationOverlay';
import { portionText } from '../../../utils/portionPrice';
import { isGramsEntry, parseKilograms } from '../../../utils/weightedItem';
import Sheet, { TakeawaySwitch } from './Sheet';
import QuantityPicker from './QuantityPicker';
import { TableTargets } from './TableOrderSheets';
import { keypad, pickPortion } from './orderModel';
import { isBusy, money } from './tableModel';

/**
 * The AliPos look of the windows the hook opens (weight, quantity, order comment, moving a table, cancel reason).
 * What they save, and when, is decided in pos/useWaiterPos.js.
 */
export default function OrderSheets({ pos }) {
  const { cancelRequest, kitchenNoteModalOpen, selectedTable, sizeModalItem, transferModalOpen, weightModalItem } = pos;
  return <>
    {weightModalItem && <WeightSheet key={weightModalItem.id} pos={pos} />}
    {sizeModalItem && <PortionSheet key={sizeModalItem.id} pos={pos} />}
    {kitchenNoteModalOpen && <NoteSheet pos={pos} />}
    {transferModalOpen && selectedTable && <TransferSheet pos={pos} />}
    {/* Last, so it lies over the window that asked for the cut. A new request starts with nothing chosen. */}
    {cancelRequest && <CancelSheet key={`${cancelRequest.item.id}:${cancelRequest.cutQuantity}`} pos={pos} />}
  </>;
}

const KEYS = ['1', '2', '3', '4', '5', '6', '7', '8', '9', ',', '0', 'back'];

/** A weighed dish: the sum or the weight is typed on the keypad, the other is worked out. */
function WeightSheet({ pos }) {
  const { activeOrder, handleSaveWeight, label, priceValue, savingWeight, setWeightInput, setWeightModalItem, toggleItemTakeaway, weightDialogRef, weightModalItem: item, weightValue } = pos;
  // «С собой» can still change while the kitchen does not have the dish.
  const saved = activeOrder?.items?.find(line => line.id === item.id);
  const canMark = saved && !String(saved.id).startsWith('pending:') && kitchenSentQuantity(saved) === 0 && !activeOrder.precheck_locked;
  const [field, setField] = useState(item.weight && item.manual_price == null ? 'weight' : 'price');
  const replace = useRef(true);
  const unit = item.unit || label('kg');
  const value = field === 'price' ? priceValue : weightValue;
  const type = next => { replace.current = false; setWeightInput(field, next); };
  const close = () => { if (!savingWeight) setWeightModalItem(null); };
  return <Sheet dialogRef={weightDialogRef} title={item.menu_item_name || label('Taom')} sub={`1 ${unit}: ${money(item.unit_price)} ${label('so‘m')}`} onClose={close} data-testid="ap-weight">
    {canMark && <TakeawaySwitch label={label} on={Boolean(saved.is_takeaway)} disabled={savingWeight} onToggle={() => toggleItemTakeaway(saved)} />}
    <div className="ap-seg">
      <button type="button" aria-pressed={field === 'price'} disabled={savingWeight} onClick={() => { replace.current = true; setField('price'); }}>{label('Summa')}</button>
      <button type="button" aria-pressed={field === 'weight'} disabled={savingWeight} onClick={() => { replace.current = true; setField('weight'); }}>{label('Og‘irlik')}</button>
    </div>
    <label className="ap-display">
      <input inputMode="none" data-dialog-autofocus aria-label={label(field === 'price' ? 'Summa' : 'Og‘irlik')} disabled={savingWeight} value={value} placeholder="0"
        onChange={event => type(event.target.value)} onKeyDown={event => { if (event.key === 'Enter') handleSaveWeight(); }} />
      <span>{field === 'price' ? label('so‘m') : unit}</span>
    </label>
    <p className="ap-calc" data-testid="ap-weight-other">
      {field === 'price' ? <>{label('Og‘irlik')}: <b>{weightValue || 0} {unit}</b></>
        : <>{isGramsEntry(weightValue) ? `= ${parseKilograms(weightValue)} ${unit} · ` : ''}{label('Summa')}: <b>{money(String(priceValue).replace(',', '.'))} {label('so‘m')}</b></>}
      {item.quantity > 1 ? ` · ${portionText(item.quantity)}×` : ''}
    </p>
    <div className="ap-keys">
      {KEYS.map(key => <button key={key} type="button" disabled={savingWeight} aria-label={key === 'back' ? label('O‘chirish') : key}
        onClick={() => type(keypad(value, key, replace.current))}>{key === 'back' ? <Delete size={20} aria-hidden="true" /> : key}</button>)}
    </div>
    <div className="ap-two">
      <button type="button" className="ap-btn ap-btn--soft" disabled={savingWeight} onClick={close}>{label('Keyinroq')}</button>
      <button type="button" className="ap-btn ap-btn--pri" data-testid="ap-weight-save" disabled={savingWeight} onClick={handleSaveWeight}>{label(savingWeight ? 'Saqlanmoqda...' : 'Saqlash')}</button>
    </div>
  </Sheet>;
}

/** Changing the quantity (or the sum) of a line already on the order. */
function PortionSheet({ pos }) {
  const { handleSavePortion, label, savingSize, setSizeModalItem, sizeModalItem: item } = pos;
  const [value, setValue] = useState({ field: 'quantity', input: portionText(item.quantity) });
  const result = pickPortion(item, item.unit_price, value.field, value.input, 500);
  return <Sheet title={item.menu_item_name} sub={`${money(item.unit_price)} ${label('so‘m')}`} closeLabel={label('Yopish')} onClose={() => { if (!savingSize) setSizeModalItem(null); }} data-testid="ap-portion">
    <QuantityPicker item={item} price={item.unit_price} value={value} onChange={setValue} max={500} disabled={savingSize} label={label} />
    <button type="button" className="ap-btn ap-btn--pri" data-testid="ap-portion-save" disabled={!result || savingSize} onClick={() => handleSavePortion({ quantity: result.quantity, amount: result.amount })}>
      {label(savingSize ? 'Saqlanmoqda...' : 'Saqlash')}
    </button>
  </Sheet>;
}

function NoteSheet({ pos }) {
  const { handleSaveNotes, kitchenNote, label, setKitchenNote, setKitchenNoteModalOpen } = pos;
  const close = () => setKitchenNoteModalOpen(false);
  return <Sheet title={label('Buyurtmaga izoh')} onClose={close} closeLabel={label('Yopish')} data-testid="ap-note">
    <textarea className="ap-textarea" rows={3} data-dialog-autofocus aria-label={label('Buyurtmaga izoh')} value={kitchenNote} onChange={event => setKitchenNote(event.target.value)}
      placeholder={label("Masalan: Achchiq bo'lmasin, piyozsiz...")} />
    <button type="button" className="ap-btn ap-btn--pri" data-testid="ap-note-save" onClick={handleSaveNotes}>{label('Saqlash')}</button>
  </Sheet>;
}

/** Move the bill to a free table, or add it to the bill of a busy one after seeing the new total. */
function TransferSheet({ pos }) {
  const { handleMergeAccounts, handleTransferTable, label, mergePreview, selectedTable, setMergePreview, setTransferModalOpen, tables, transferDialogRef, transferLoading } = pos;
  const [targetId, setTargetId] = useState(null);
  const targets = tables.filter(table => table.id !== selectedTable.id && table.status !== 'maintenance');
  const target = targets.find(table => table.id === targetId);
  const close = () => { if (!transferLoading) setTransferModalOpen(false); };
  const row = (text, value) => <p className="ap-sum"><span>{label(text)}</span><b>{value}</b></p>;
  return <Sheet dialogRef={transferDialogRef} title={label('{0}ni ko‘chirish').replace('{0}', tableDisplayName(selectedTable, label))} onClose={close} closeLabel={label('Yopish')} data-testid="ap-transfer">
    {mergePreview ? <>
      <p className="ap-merge">{mergePreview.source_label} → {mergePreview.target_label}</p>
      <p className="ap-note ap-note--top">{label('Qabul qiluvchi stolning xizmat foizi va ofitsianti qo‘llanadi.')}</p>
      {row('Ofitsiant', mergePreview.waiter_name ? label(mergePreview.waiter_name) : '—')}
      {row('Xizmat haqi', `${mergePreview.service_fee_percent}%`)}
      {row('Avvalgi jami', money(mergePreview.source_total + mergePreview.target_total))}
      {row('Yangi jami', money(mergePreview.total))}
      {row('Avans', money(mergePreview.deposit_amount))}
      {row('To‘lash qoldi', money(mergePreview.amount_due))}
      <button type="button" className="ap-btn ap-btn--pri" data-testid="ap-merge" disabled={transferLoading} onClick={handleMergeAccounts}>{label(transferLoading ? 'Saqlanmoqda...' : 'Hisoblarni birlashtirish')}</button>
      <button type="button" className="ap-btn ap-btn--soft" disabled={transferLoading} onClick={() => setMergePreview(null)}>{label('Boshqa stol tanlash')}</button>
    </> : <>
      <TableTargets tables={targets} targetId={targetId} onPick={setTargetId} disabled={transferLoading} label={label} />
      <button type="button" className="ap-btn ap-btn--pri" data-testid="ap-transfer-go" disabled={!target || transferLoading} onClick={() => handleTransferTable(target.id)}>
        {transferLoading ? label('Saqlanmoqda...') : !target ? label('Stol tanlang')
          : label(isBusy(target) ? 'Hisobga qo‘shish: {0}' : 'Ko‘chirish: {0}').replace('{0}', tableDisplayName(target, label))}
      </button>
    </>}
  </Sheet>;
}

/** A dish the kitchen already has is being reduced or removed: why? */
function CancelSheet({ pos }) {
  const { allItems, cancelReasons, cancelRequest: { item, cutQuantity, amount }, closeCancelReason, confirmCancelReason, getLocalizedName, label, loadCancelReasons } = pos;
  const [chosenId, setChosenId] = useState(null);
  const [comment, setComment] = useState('');
  const commentRef = useRef(null);
  // The phone's Back closes this window and keeps the dish.
  useNavigationOverlay('ap-cancel', true, open => { if (!open) closeCancelReason(); });
  const chosen = cancelReasons.find(reason => reason.id === chosenId);
  const needsComment = Boolean(chosen?.comment_required);
  const ready = chosen && (!needsComment || comment.trim().length >= 3);
  // The comment box is below the list: bring it into view, and type straight away when it is required.
  useEffect(() => {
    if (!chosenId || !commentRef.current) return;
    commentRef.current.scrollIntoView({ block: 'nearest' });
    if (needsComment) commentRef.current.focus();
  }, [chosenId, needsComment]);
  const name = getLocalizedName(allItems.find(entry => entry.id === item.menu_item_id) || { name: item.menu_item_name }) || label('Taom');
  const sum = amount > 0 ? ` · ${money(amount)}` : '';
  return <Sheet title={label('Taomni bekor qilish')} sub={`${name} · ${portionText(cutQuantity)}×${amount > 0 ? `${sum} ${label('so‘m')}` : ''}`}
    onClose={closeCancelReason} closeLabel={label('Yopish')} data-testid="cancel-reason-dialog">
    <p className="ap-notice">{label('Bu taom oshxonaga yuborilgan.')}</p>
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
    {chosen && <textarea ref={commentRef} className="ap-textarea" rows={2} maxLength={300} value={comment} onChange={event => setComment(event.target.value)}
      aria-label={label(needsComment ? 'Izoh (majburiy)' : 'Izoh (ixtiyoriy)')} placeholder={label(needsComment ? 'Izoh (majburiy)' : 'Izoh (ixtiyoriy)')} />}
    <div className="ap-two">
      <button type="button" className="ap-btn ap-btn--soft" onClick={closeCancelReason}>{label('Orqaga')}</button>
      <button type="button" className="ap-btn ap-btn--danger" data-testid="ap-cancel-confirm" disabled={!ready}
        onClick={() => confirmCancelReason({ reason_id: chosen.id, reason_comment: comment.trim() || null })}>{amount > 0 ? label('Bekor qilish · {0}').replace('{0}', money(amount)) : label('Taomni bekor qilish')}</button>
    </div>
  </Sheet>;
}
