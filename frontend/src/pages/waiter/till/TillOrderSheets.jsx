import React, { useEffect, useState } from 'react';
import { ArrowRightLeft, Circle, CircleDot, Layers, MessageSquare, Percent, Printer, Receipt, ShoppingBag, SplitSquareHorizontal, UserRound, Users, Wallet, Minus, Plus } from 'lucide-react';
import { DISH_NOTE_MAX } from '../../../utils/posMutationQueue';
import Sheet, { Action } from '../alipos/Sheet';
import { MoveSheet, OrdersSheet } from '../alipos/TableOrderSheets';
import { guestsWithDishes } from '../alipos/orderModel';
import { money } from '../alipos/tableModel';
import { noteParts, toggleNotePart, typedNumber, waiterOf } from './tillOrderModel';

/**
 * The windows of the till order screen. `name` says which one is open; `open(name | null)` changes it.
 * Everything is saved by an action of pos/useWaiterPos.js; a window closes only when the save succeeded.
 */
export default function TillOrderSheets({ pos, name, open, item }) {
  const { activeOrder, feeEditor, useAdminOrderModes } = pos;
  const close = () => open(null);
  return <>
    {name === 'orders' && <OrdersSheet pos={pos} onClose={close} />}
    {name === 'more' && <MoreSheet pos={pos} open={open} />}
    {name === 'actions' && activeOrder && <ActionsSheet pos={pos} open={open} />}
    {name === 'bill' && activeOrder && <BillSheet pos={pos} onClose={close} />}
    {name === 'comment' && item && <CommentSheet key={item.id} pos={pos} item={item} onClose={close} />}
    {name === 'line-guest' && item && <LineGuestSheet pos={pos} item={item} onClose={close} />}
    {name === 'discount' && activeOrder && <DiscountSheet pos={pos} onClose={close} />}
    {name === 'prepayment' && activeOrder && <PrepaymentSheet pos={pos} onClose={close} />}
    {name === 'guests' && <GuestsSheet pos={pos} onClose={close} />}
    {name === 'waiter' && <WaiterSheet pos={pos} onClose={close} />}
    {(name === 'move-guest' || name === 'move-order') && activeOrder?.items?.length > 0 && <MoveSheet pos={pos} wholeOrder={name === 'move-order'} onClose={close} />}
    {name === 'split' && activeOrder && <SplitSheet pos={pos} onClose={close} />}
    {name === 'unmerge' && activeOrder && <UnmergeSheet pos={pos} onClose={close} />}
    {useAdminOrderModes && feeEditor && <FeeSheet pos={pos} />}
  </>;
}

const closeText = pos => pos.label('Yopish');

function MoreSheet({ pos, open }) {
  const { activeOrder, label, mutationStatus, orderType, selectedTable, sendingToKitchen, setCustomerDetailsOpen, setKitchenNoteModalOpen, setTakeawayMode, takeawayMode } = pos;
  const atTable = orderType === 'table' && Boolean(selectedTable);
  const locked = Boolean(activeOrder?.precheck_locked);
  const busy = sendingToKitchen || mutationStatus.pending > 0;
  const then = action => () => { open(null); action(); };
  return <Sheet center title={label('Boshqa amallar')} sub={activeOrder?.order_number} closeLabel={closeText(pos)} onClose={() => open(null)} data-testid="till-more">
    <Action icon={MessageSquare} text={label('Oshxonaga izoh (Комент. к кухне)')} data-testid="till-more-note" disabled={!activeOrder || locked} onClick={then(() => setKitchenNoteModalOpen(true))} />
    <Action icon={Layers} text={label('Chegirma va amallar')} data-testid="till-more-actions" disabled={!activeOrder || busy} onClick={() => open('actions')} />
    {atTable && <Action icon={Users} text={label('Mehmonlar soni')} data-testid="till-more-guests" disabled={locked || busy} onClick={() => open('guests')} />}
    {atTable && <Action icon={UserRound} text={label('Ofitsiantni almashtirish')} data-testid="till-more-waiter" disabled={busy} onClick={() => open('waiter')} />}
    {atTable && <Action icon={ShoppingBag} text={label('Olib ketish')} note={label(takeawayMode ? 'Yoqilgan: yangi taomlar olib ketishga' : 'O‘chirilgan')}
      aria-pressed={takeawayMode} data-testid="till-more-takeaway" onClick={then(() => setTakeawayMode(on => !on))} />}
    {!atTable && <Action icon={UserRound} text={label('Mijoz ma’lumotlari')} onClick={then(() => setCustomerDetailsOpen(true))} />}
  </Sheet>;
}

/** «Скидка и действия». */
function ActionsSheet({ pos, open }) {
  const { activeOrder, label, modeSwitchBusy, mutationStatus, openAccountFee, openTransfer, orderType, savingMoney, selectedTable, sendingToKitchen, tableOrders, useAdminOrderModes } = pos;
  const atTable = orderType === 'table' && Boolean(selectedTable);
  const locked = Boolean(activeOrder.precheck_locked);
  const busy = sendingToKitchen || savingMoney || mutationStatus.pending > 0;
  const dishes = Boolean(activeOrder.items?.length);
  const guests = guestsWithDishes(activeOrder.items).length;
  const bills = tableOrders.length;
  const delivery = orderType === 'delivery';
  const then = action => () => { open(null); action(); };
  return <Sheet center title={label('Chegirma va amallar')} sub={activeOrder.order_number} closeLabel={closeText(pos)} onClose={() => open(null)} data-testid="till-actions">
    <Action icon={Percent} text={label('Chegirma')} note={activeOrder.discount ? `−${money(activeOrder.discount)}` : undefined} data-testid="till-act-discount" disabled={busy || locked || !dishes} onClick={() => open('discount')} />
    {useAdminOrderModes && (delivery || ['dine_in', 'table'].includes(activeOrder.order_type)) && <Action icon={Receipt}
      text={`${label(delivery ? 'Dastavka ustamasi' : 'Xizmat haqi')}${activeOrder.service_fee_percent ? ` · ${activeOrder.service_fee_percent}%` : ''}`}
      data-testid="till-act-fee" disabled={busy || modeSwitchBusy || activeOrder.is_paid || Boolean(activeOrder.integrity_warning)} onClick={then(openAccountFee)} />}
    {atTable && <Action icon={Wallet} text={label('Oldindan to‘lov')} note={bills > 1 ? label('Stolda bitta hisob bo‘lsa') : activeOrder.advance_amount ? money(activeOrder.advance_amount) : undefined}
      data-testid="till-act-prepayment" disabled={busy || bills > 1} onClick={() => open('prepayment')} />}
    {atTable && <Action icon={ArrowRightLeft} text={label('Mehmonni boshqa stolga ko‘chirish')} data-testid="till-act-move-guest" disabled={busy || locked || guests < 2} onClick={() => open('move-guest')} />}
    {/* Moving the table or joining two works with one bill on it; otherwise this bill moves on its own. */}
    {atTable && <Action icon={Layers} text={label(bills > 1 ? 'Buyurtmani boshqa stolga' : 'Stolni ko‘chirish / birlashtirish')} data-testid="till-act-transfer"
      disabled={busy || locked || !dishes} onClick={bills > 1 ? () => open('move-order') : then(openTransfer)} />}
    {atTable && <Action icon={SplitSquareHorizontal} text={label('Stollarni ajratish')} data-testid="till-act-unmerge" disabled={busy || locked} onClick={() => open('unmerge')} />}
    {atTable && <Action icon={Users} text={label('Hisobni mehmonlarga bo‘lish')} data-testid="till-act-split" disabled={busy || locked || guests < 2} onClick={() => open('split')} />}
  </Sheet>;
}

/** «Итого»: the bill as the server counted it, and the «Пречек». The payment window is opened by «To‘lash». */
function BillSheet({ pos, onClose }) {
  const { activeOrder, canPrintPrecheck, cancelPrecheck, cancellingPrecheck, handlePrintBill, isPrivileged, label, orderType, printingBill } = pos;
  const rows = [['Taomlar:', activeOrder.subtotal]];
  if (activeOrder.service_fee_amount) rows.push([`${label(orderType === 'delivery' ? 'Dastavka' : 'Xizmat')}${activeOrder.service_fee_percent ? ` ${activeOrder.service_fee_percent}%` : ''}`, activeOrder.service_fee_amount]);
  if (activeOrder.discount) rows.push(['Chegirma', -activeOrder.discount]);
  const advance = activeOrder.advance_amount > 0;
  return <Sheet center title={label('Hisoblash')} sub={activeOrder.order_number} closeLabel={closeText(pos)} onClose={onClose} data-testid="till-bill-sheet">
    {rows.map(([text, value]) => <p key={text} className="ap-sum"><span>{label(text)}</span><b>{money(value)}</b></p>)}
    <p className="ap-sum ap-sum--big"><span>{label('Jami hisob:')}</span><b data-testid="till-bill-total">{money(activeOrder.total)} {label('so‘m')}</b></p>
    {advance && <>
      <p className="ap-sum"><span>{label('Avans')}</span><b>{money(activeOrder.advance_amount)}</b></p>
      <p className="ap-sum"><span>{label('To‘lash qoldi')}</span><b>{money(activeOrder.amount_due)}</b></p>
    </>}
    <button type="button" className="ap-btn ap-btn--pri" data-testid="till-precheck" disabled={!canPrintPrecheck || printingBill} onClick={() => { onClose(); handlePrintBill(); }}>
      <Printer size={17} aria-hidden="true" />{label('Пречек chiqarish')}
    </button>
    {activeOrder.precheck_locked && isPrivileged && <button type="button" className="ap-btn ap-btn--soft" disabled={cancellingPrecheck} onClick={() => { onClose(); cancelPrecheck(); }}>{label('Пречекни bekor qilish')}</button>}
  </Sheet>;
}

/** The comment of a dish the kitchen does not have yet: the ready ones to tap, or typed. */
function CommentSheet({ pos, item, onClose }) {
  const { allItems, dishCommentsFor, editItemNote, label, loadDishComments } = pos;
  const [note, setNote] = useState(item.special_note || '');
  const [saving, setSaving] = useState(false);
  useEffect(() => { loadDishComments(); }, [loadDishComments]);
  const comments = dishCommentsFor(allItems.find(entry => entry.id === item.menu_item_id) || {});
  const parts = noteParts(note);
  const tooLong = note.trim().length > DISH_NOTE_MAX;
  const save = async () => { setSaving(true); const saved = await editItemNote(item, note); setSaving(false); if (saved) onClose(); };
  return <Sheet center title={label('Taomga izoh (oshxona ko‘radi)')} sub={pos.getDishName(item.menu_item_name)} closeLabel={closeText(pos)} onClose={onClose} data-testid="till-comment">
    {comments.length > 0 && <div className="ap-chips" role="group" aria-label={label('Taomga izoh (oshxona ko‘radi)')}>
      {/* Shown as the admin wrote them: this exact text goes to the kitchen. */}
      {comments.map(comment => <button key={comment.id} type="button" aria-pressed={parts.includes(comment.text)} data-comment-id={comment.id}
        onClick={() => setNote(value => toggleNotePart(value, comment.text))}>{comment.text}</button>)}
    </div>}
    <textarea className="ap-textarea" rows={2} data-dialog-autofocus value={note} onChange={event => setNote(event.target.value)}
      aria-label={label('O‘z izohingiz')} placeholder={label('O‘z izohingiz')} />
    {tooLong && <p className="ap-notice ap-bad" role="alert">{label('Izoh juda uzun')}</p>}
    <button type="button" className="ap-btn ap-btn--pri" data-testid="till-comment-save" disabled={saving || tooLong} onClick={save}>{label(saving ? 'Saqlanmoqda...' : 'Saqlash')}</button>
  </Sheet>;
}

function LineGuestSheet({ pos, item, onClose }) {
  const { guestCount, label, moveItemGuest, ui } = pos;
  return <Sheet center title={label('Boshqa mehmonga o‘tkazish')} sub={pos.getDishName(item.menu_item_name)} closeLabel={closeText(pos)} onClose={onClose} data-testid="till-line-guest">
    <div className="ap-chips" role="group" aria-label={label('Mehmonlar')}>
      {Array.from({ length: guestCount }, (_, index) => index + 1).map(guest => <button key={guest} type="button" data-guest={guest}
        aria-pressed={(item.guest_number || 1) === guest} disabled={(item.guest_number || 1) === guest} onClick={() => { onClose(); moveItemGuest(item, guest); }}>{ui('Mehmon {0}', guest)}</button>)}
    </div>
  </Sheet>;
}

const PERCENTS = [5, 10, 15, 20];

function DiscountSheet({ pos, onClose }) {
  const { activeOrder, label, savingMoney, setOrderDiscount } = pos;
  const [kind, setKind] = useState(activeOrder.discount && !activeOrder.discount_percent ? 'amount' : 'percent');
  const [text, setText] = useState(() => String((kind === 'percent' ? activeOrder.discount_percent : activeOrder.discount) || ''));
  const value = typedNumber(text, kind === 'percent' ? 100 : undefined);
  const pick = next => { setKind(next); setText(''); };
  const save = async discount => { if (await setOrderDiscount(discount)) onClose(); };
  return <Sheet center title={label('Chegirma')} sub={`${label('Taomlar:')} ${money(activeOrder.subtotal)}`} closeLabel={closeText(pos)} onClose={() => { if (!savingMoney) onClose(); }} data-testid="till-discount-sheet">
    <div className="ap-seg">
      <button type="button" aria-pressed={kind === 'percent'} onClick={() => pick('percent')}>{label('Foiz')}</button>
      <button type="button" aria-pressed={kind === 'amount'} onClick={() => pick('amount')}>{label('Summa')}</button>
    </div>
    {kind === 'percent' && <div className="ap-quick till-quick">{PERCENTS.map(percent => <button key={percent} type="button" aria-pressed={value === percent} onClick={() => setText(String(percent))}>{percent}%</button>)}</div>}
    <label className="ap-display"><input inputMode="decimal" data-dialog-autofocus value={text} placeholder="0" aria-label={label(kind === 'percent' ? 'Foiz' : 'Summa')} onChange={event => setText(event.target.value)} />
      <span>{kind === 'percent' ? '%' : label('so‘m')}</span></label>
    <button type="button" className="ap-btn ap-btn--pri" data-testid="till-discount-save" disabled={savingMoney || !(value > 0)} onClick={() => save(kind === 'percent' ? { percent: value } : { amount: value })}>{label(savingMoney ? 'Saqlanmoqda...' : 'Saqlash')}</button>
    {activeOrder.discount > 0 && <button type="button" className="ap-btn ap-btn--exit" data-testid="till-discount-remove" disabled={savingMoney} onClick={() => save({ amount: 0 })}>{label('Chegirmani olib tashlash')}</button>}
  </Sheet>;
}

function PrepaymentSheet({ pos, onClose }) {
  const { activeOrder, label, savingMoney, setOrderPrepayment } = pos;
  const current = activeOrder.advance_amount || 0;
  const [text, setText] = useState(current ? String(current) : '');
  const value = typedNumber(text);
  const save = async () => { if (await setOrderPrepayment(value)) onClose(); };
  return <Sheet center title={label('Oldindan to‘lov')} sub={`${label('Jami hisob:')} ${money(activeOrder.total)}`} closeLabel={closeText(pos)} onClose={() => { if (!savingMoney) onClose(); }} data-testid="till-prepayment">
    <p className="ap-sum"><span>{label('Hozirgi avans')}</span><b>{money(current)}</b></p>
    <label className="ap-display"><input inputMode="numeric" data-dialog-autofocus value={text} placeholder="0" aria-label={label('Stolning jami avansi')} onChange={event => setText(event.target.value)} />
      <span>{label('so‘m')}</span></label>
    <p className="ap-note">{label('Faqat naqd. Stolning jami avansini yozing; kamaytirilsa farqi mijozga qaytariladi.')}</p>
    <button type="button" className="ap-btn ap-btn--pri" data-testid="till-prepayment-save" disabled={savingMoney || value == null || value === current} onClick={save}>{label(savingMoney ? 'Saqlanmoqda...' : 'Saqlash')}</button>
  </Sheet>;
}

function GuestsSheet({ pos, onClose }) {
  const { guestCount, label, setGuestCount } = pos;
  const [count, setCount] = useState(guestCount);
  const [saving, setSaving] = useState(false);
  const save = async () => { setSaving(true); const saved = await setGuestCount(count); setSaving(false); if (saved) onClose(); };
  return <Sheet center title={label('Mehmonlar soni')} closeLabel={closeText(pos)} onClose={onClose} data-testid="till-guests">
    <div className="ap-stepper">
      <button type="button" aria-label={label('Kamaytirish')} disabled={count <= 1} onClick={() => setCount(value => value - 1)}><Minus size={20} aria-hidden="true" /></button>
      <b data-testid="till-guest-count">{count}</b>
      <button type="button" aria-label={label('Ko‘paytirish')} disabled={count >= 50} onClick={() => setCount(value => value + 1)}><Plus size={20} aria-hidden="true" /></button>
    </div>
    <button type="button" className="ap-btn ap-btn--pri" data-testid="till-guests-save" disabled={saving || count === guestCount} onClick={save}>{label(saving ? 'Saqlanmoqda...' : 'Saqlash')}</button>
  </Sheet>;
}

function WaiterSheet({ pos, onClose }) {
  const { activeOrder, assignmentWaiters, changeTableWaiter, changingWaiter, label, loadAssignmentWaiters, selectedTable } = pos;
  const current = waiterOf(activeOrder, selectedTable);
  const [chosen, setChosen] = useState(current);
  useEffect(() => { loadAssignmentWaiters(); }, []);
  const save = async () => { if (await changeTableWaiter(chosen)) onClose(); };
  const choices = [{ id: null, name: label('Biriktirilmagan') }, ...assignmentWaiters.map(waiter => ({ id: waiter.id, name: label(waiter.full_name || waiter.username) }))];
  return <Sheet center title={label('Ofitsiantni almashtirish')} sub={label('Stoldagi hamma ochiq hisoblar bilan')} closeLabel={closeText(pos)} onClose={() => { if (!changingWaiter) onClose(); }} data-testid="till-waiter">
    <div className="ap-choices" role="radiogroup" aria-label={label('Ofitsiant')}>
      {choices.map(choice => {
        const on = chosen === choice.id;
        const Icon = on ? CircleDot : Circle;
        return <button key={choice.id ?? 'none'} type="button" role="radio" aria-checked={on} className="ap-choice" data-waiter-id={choice.id ?? ''} onClick={() => setChosen(choice.id)}>
          <Icon size={19} aria-hidden="true" /><span className="ap-grow"><b>{choice.name}</b></span>
        </button>;
      })}
    </div>
    <button type="button" className="ap-btn ap-btn--pri" data-testid="till-waiter-save" disabled={changingWaiter || chosen === current} onClick={save}>{label(changingWaiter ? 'Saqlanmoqda...' : 'Saqlash')}</button>
  </Sheet>;
}

function SplitSheet({ pos, onClose }) {
  const { activeOrder, label, splitGuestToNewOrder, ui } = pos;
  return <Sheet center title={label('Hisobni mehmonlarga bo‘lish')} sub={label('Tanlangan mehmon alohida hisobga o‘tadi')} closeLabel={closeText(pos)} onClose={onClose} data-testid="till-split">
    <div className="ap-chips" role="group" aria-label={label('Mehmonlar')}>
      {guestsWithDishes(activeOrder.items).map(guest => <button key={guest} type="button" data-guest={guest} onClick={() => { onClose(); splitGuestToNewOrder(guest); }}>{ui('Mehmon {0} — alohida hisob', guest)}</button>)}
    </div>
  </Sheet>;
}

function UnmergeSheet({ pos, onClose }) {
  const { label, savingMoney, unmergeTables } = pos;
  const run = async () => { if (await unmergeTables()) onClose(); };
  return <Sheet center title={label('Stollarni ajratish')} closeLabel={closeText(pos)} onClose={() => { if (!savingMoney) onClose(); }} data-testid="till-unmerge">
    <p>{label('Oxirgi birlashtirilgan stolning mehmonlari o‘z stoliga alohida hisob bo‘lib qaytadi.')}</p>
    <button type="button" className="ap-btn ap-btn--pri" data-testid="till-unmerge-confirm" disabled={savingMoney} onClick={run}>{label(savingMoney ? 'Saqlanmoqda...' : 'Stollarni ajratish')}</button>
    <button type="button" className="ap-btn ap-btn--soft" disabled={savingMoney} onClick={onClose}>{label('Bekor qilish')}</button>
  </Sheet>;
}

/** Service percent of a table bill, delivery fee of a delivery order. Opened by the hook (openAccountFee). */
function FeeSheet({ pos }) {
  const { feeEditor, feeError, feeMode, feeValue, label, modeSwitchBusy, saveAccountFee, savingFee, setFeeEditor, setFeeMode, setFeeValue, ui } = pos;
  const fixed = feeEditor.delivery && feeMode === 'fixed';
  const close = () => { if (!savingFee) setFeeEditor(null); };
  return <Sheet center title={label(feeEditor.delivery ? 'Dastavka ustamasi' : 'Xizmat haqi (%)')} sub={feeEditor.delivery ? label('Faqat shu mijoz uchun') : undefined}
    closeLabel={closeText(pos)} onClose={close} data-testid="till-fee-sheet">
    <form onSubmit={saveAccountFee} className="till-form">
      {feeEditor.delivery && <div className="ap-chips" role="group" aria-label={label('Dastavka ustamasi')}>
        {[['none', 'Ustamasiz'], ['percent', 'Foiz'], ['fixed', 'Qat’iy summa']].map(([mode, text]) => <button key={mode} type="button" aria-pressed={feeMode === mode} disabled={savingFee} onClick={() => setFeeMode(mode)}>{label(text)}</button>)}
      </div>}
      {(!feeEditor.delivery || feeMode !== 'none') && <label className="ap-display">
        <input inputMode="decimal" data-dialog-autofocus value={feeValue} disabled={savingFee} aria-label={label(fixed ? 'Summa (so‘m)' : 'Xizmat haqi (%)')} onChange={event => setFeeValue(event.target.value)} />
        <span>{fixed ? label('so‘m') : '%'}</span></label>}
      {feeError && <p role="alert" className="ap-notice ap-bad">{ui(feeError)}</p>}
      <button type="submit" className="ap-btn ap-btn--pri" data-testid="till-fee-save" disabled={savingFee || modeSwitchBusy}>{label(savingFee ? 'Saqlanmoqda...' : 'Saqlash')}</button>
    </form>
  </Sheet>;
}
