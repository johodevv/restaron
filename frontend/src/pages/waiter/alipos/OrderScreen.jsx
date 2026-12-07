import React, { useEffect, useState } from 'react';
import DishChangeNotice from '../../../components/DishChangeNotice';
import { useDishRemovalAnimation } from '../../../hooks/useDishRemovalAnimation';
import { ArrowRightLeft, ChevronDown, ChevronLeft, CupSoda, FilePlus2, Info, Lock, MessageSquare, Minus, MoreHorizontal, Pencil, Plus, Printer, Receipt, Scale, Send, ShoppingBag, Trash2, UserRoundPlus, UtensilsCrossed, X } from 'lucide-react';
import { useNavigationOverlay } from '../../../hooks/useNavigationOverlay';
import { canDecreaseOrderItem, canDeleteOrderItem, kitchenSentQuantity } from '../../../utils/kitchenPermissions';
import { portionText } from '../../../utils/portionPrice';
import { IconButton, Pills, ReadyButton } from './AliposFrame';
import Sheet, { Action, TakeawaySwitch } from './Sheet';
import { MoveSheet, OrdersSheet } from './TableOrderSheets';
import { clock, guestTotals, guestView, guestsWithDishes, isDrink, lineState } from './orderModel';
import { money } from './tableModel';

const useWindow = name => {
  const [open, setOpen] = useState(false);
  // `true` comes from Back/Forward returning to this window; the order itself is never touched by history.
  useNavigationOverlay(name, open, setOpen);
  return [open, setOpen];
};

/** The order of a table: bills and guests, new and sent dishes, «+ Меню», «На кухню (n)», «⋯» and «Рассчитать». */
export default function OrderScreen({ pos, title, onExit }) {
  const removal = useDishRemovalAnimation(pos.dishChange, pos.selectionKey, pos.dishRemovalVisualRef);
  const { activeOrder, addGuest, allItems, cancelRequest, freshCount, getDishName, guestCount, guestTab, handleSendToKitchen, helping, isPriced, kitchenEditNotice, kitchenNote, kitchenSendSuccess, label, mutationStatus, newOrderMode, orderLoading, orderType, pickGuest, selectionKey, sendingToKitchen, setKitchenNoteModalOpen, setMobileTab, tableOrders, ui, user } = pos;
  const [lineId, setLineId] = useState(null);
  const [more, setMore] = useWindow('ap-more');
  const [bill, setBill] = useWindow('ap-bill');
  const [orders, setOrders] = useWindow('ap-orders');
  // 'order' = this whole bill, 'guest' = one guest's dishes.
  const [move, setMove] = useState(null);
  useNavigationOverlay('ap-move', move != null, open => { if (!open) setMove(null); });
  useNavigationOverlay('ap-line', lineId != null, open => { if (!open) setLineId(null); });
  // The reason window takes the place of the line window that asked for the cut.
  useEffect(() => { if (cancelRequest) setLineId(null); }, [cancelRequest]);
  const items = activeOrder?.items || [];
  const pending = !activeOrder && mutationStatus.scope === selectionKey ? mutationStatus.firstItems || [] : [];
  const locked = Boolean(activeOrder?.precheck_locked);
  const line = items.find(item => item.id === lineId);
  const unpriced = items.filter(item => item.is_weighted && !isPriced(item)).length;
  const menuItem = item => allItems.find(entry => entry.id === item.menu_item_id);
  const nameOf = item => getDishName(menuItem(item) || { name: item.menu_item_name }) || ui('Taom');
  const totals = guestTotals(items);
  const groups = guestView(items, guestCount, guestTab);
  const sumText = value => value > 0 ? money(value) : null;
  const orderCount = orderType === 'table' ? tableOrders.length + (newOrderMode ? 1 : 0) : 0;
  const mine = activeOrder?.waiter_id != null && activeOrder.waiter_id === user?.id;
  const sub = activeOrder
    ? [activeOrder.order_number, clock(activeOrder.created_at), mine ? label('Mening stolim') : activeOrder.waiter_name ? label(activeOrder.waiter_name) : ''].filter(Boolean).join(' · ')
    : label('Yangi hisob');

  return <>
    <header className="ap-head">
      <IconButton label={label('Stollarga qaytish')} disabled={mutationStatus.pending > 0} onClick={onExit}><ChevronLeft size={20} aria-hidden="true" /></IconButton>
      <div className="ap-grow"><h1 className="ap-title ap-title--sm">{title}</h1><p className="ap-sub">{sub}</p></div>
      <ReadyButton pos={pos} />
      {orderCount > 0 && <button type="button" className="ap-drop" aria-haspopup="dialog" data-testid="ap-orders" onClick={() => setOrders(true)}>
        {label('{0} buyurtma').replace('{0}', orderCount)}<ChevronDown size={14} aria-hidden="true" />
      </button>}
      <IconButton label={label('Hisoblash')} disabled={!activeOrder || !items.length} data-testid="ap-receipt" onClick={() => setBill(true)}><Receipt size={19} aria-hidden="true" /></IconButton>
      <IconButton label={label('Boshqa amallar')} disabled={!activeOrder} data-testid="ap-more" onClick={() => setMore(true)}><MoreHorizontal size={19} aria-hidden="true" /></IconButton>
    </header>

    <Pills label={label('Mehmonlar')} data-testid="ap-guests" value={guestTab} onChange={pickGuest} items={[
      { value: 'all', text: label('Hammasi'), count: sumText(totals.all) },
      ...Array.from({ length: guestCount }, (_, index) => ({ value: index + 1, text: ui('Mehmon {0}', index + 1), count: sumText(totals.guests[index + 1]) })),
      { value: 'takeaway', text: label('Olib ketish'), count: sumText(totals.takeaway) },
    ]}>
      <button type="button" className="ap-pill ap-pill--add" aria-label={label('Mehmon qo‘shish')} data-testid="ap-guest-add"
        disabled={locked || guestCount >= 50 || sendingToKitchen || mutationStatus.pending > 0} onClick={addGuest}><Plus size={18} aria-hidden="true" /></button>
    </Pills>
    {helping && <p className="ap-banner" role="status" data-testid="helper-table-note"><Info size={16} aria-hidden="true" /><span>{label('Bu stol boshqa ofitsiantniki. Taom qo‘shish, kamaytirish va o‘chirish mumkin; oshxonaga siz qo‘shgan taomlar ketadi.')}</span></p>}
    {activeOrder?.precheck_locked && <p className="ap-banner ap-banner--pre" role="status" data-testid="precheck-banner"><Lock size={16} aria-hidden="true" />
      <span>{label(locked ? 'Пречек chiqarilgan — hisob qulflangan. Bekor qilishni administrator yoki kassir qiladi.' : 'Пречек chiqarilgan')}</span></p>}
    {activeOrder?.integrity_warning && <p className="ap-banner ap-banner--bad" role="alert">{activeOrder.integrity_warning}</p>}
    {!helping && activeOrder && <button type="button" className="ap-comment" disabled={locked} onClick={() => setKitchenNoteModalOpen(true)}>
      <MessageSquare size={16} aria-hidden="true" /><span className={kitchenNote ? 'ap-comment--filled' : ''}>{kitchenNote || label('Buyurtmaga izoh')}</span>
    </button>}

    <div {...removal} className="ap-scroll" role="region" aria-label={label('Buyurtma taomlari')} data-testid="ap-order">
      <DishChangeNotice pos={pos} />
      {orderLoading ? <p className="ap-empty">{label('Yuklanmoqda...')}</p>
        : pending.length ? pending.map((intent, index) => <div key={index} className="ap-line">
          <span className="ap-line-main"><span className="ap-grow"><b>{getDishName(intent.menu)}</b><em>{label(mutationStatus.error ? 'Xatolik' : 'Saqlanmoqda...')}</em></span></span>
          <span className="ap-q">{portionText(intent.quantity)}×</span>
        </div>)
          : !items.length ? <p className="ap-empty">{label("Ushbu stolda hali zakaz yo'q")}</p>
            : !groups.length ? <p className="ap-empty">{label(guestTab === 'takeaway' ? 'Olib ketiladigan taom yo‘q' : 'Bu mehmonda hali taom yo‘q')}</p>
              : groups.map(group => <section key={group.guest ?? 'all'}>
              {group.guest != null && <h2 className="ap-group"><span>{ui('Mehmon {0}', group.guest)}</span><span>{money(group.total)}</span></h2>}
              {group.items.map(item => <Line key={item.id} item={item} pos={pos} name={nameOf(item)} drink={isDrink(menuItem(item))} locked={locked} onOpen={() => setLineId(item.id)} />)}
            </section>)}
    </div>

    <div className="ap-foot">
      {kitchenEditNotice?.scope === selectionKey ? <p className="ap-notice" role="status">{label(kitchenEditNotice.message)}</p>
        : kitchenSendSuccess && <p className="ap-notice ap-good" role="status">{label('✅ Buyurtma oshxona navbatiga qabul qilindi')}</p>}
      {unpriced > 0 && <p className="ap-notice ap-bad">{label('Narxi kiritilmagan taom bor:')} {unpriced}</p>}
      <p className="ap-total"><span>{freshCount > 0 ? label('Yangi: {0}').replace('{0}', freshCount) : label('Jami (xizmat haqi bilan)')}</span>
        <b data-testid="ap-total">{money(activeOrder?.total)} {label('so‘m')}</b></p>
      <div className="ap-two">
        <button type="button" className="ap-btn ap-btn--soft" data-testid="ap-add-menu" disabled={locked} onClick={() => setMobileTab('menu')}><Plus size={17} aria-hidden="true" />{label('Menyu')}</button>
        {freshCount > 0 || sendingToKitchen
          ? <button type="button" className="ap-btn ap-btn--pri" data-testid="ap-send" disabled={!activeOrder || sendingToKitchen || Boolean(activeOrder.integrity_warning)} onClick={() => handleSendToKitchen(false)}>
            <Send size={17} aria-hidden="true" />{sendingToKitchen ? label('Tasdiqlanmoqda...') : `${label('Oshxonaga')} (${freshCount})`}
          </button>
          : <button type="button" className="ap-btn ap-btn--pri" data-testid="ap-calc" disabled={!activeOrder || !items.length} onClick={() => setBill(true)}>{label('Hisoblash')}</button>}
      </div>
    </div>

    {line && <LineSheet item={line} pos={pos} name={nameOf(line)} locked={locked} onClose={() => setLineId(null)} />}
    {more && activeOrder && <MoreSheet pos={pos} onClose={() => setMore(false)} onBill={() => { setMore(false); setBill(true); }} onMove={kind => { setMore(false); setMove(kind); }} />}
    {orders && <OrdersSheet pos={pos} onClose={() => setOrders(false)} />}
    {move && activeOrder?.items?.length > 0 && <MoveSheet pos={pos} wholeOrder={move === 'order'} onClose={() => setMove(null)} />}
    {bill && activeOrder && <BillSheet pos={pos} onClose={() => setBill(false)} />}
  </>;
}

/** A new line has «− n +» («×» removes the last one); a sent line shows how many the kitchen has. A tap opens it. */
function Line({ item, pos, name, drink, locked, onOpen }) {
  const { handleQtyChange, isPriced, label, sendingToKitchen, user } = pos;
  const { sent, fresh } = lineState(item);
  const Icon = drink ? CupSoda : UtensilsCrossed;
  const blocked = locked || sendingToKitchen;
  const last = fresh <= 1 && sent === 0;
  const state = fresh === 0 ? [label('Oshxonada'), item.item_time].filter(Boolean).join(' · ')
    : sent > 0 ? label('{0} oshxonada · {1} yangi').replace('{0}', portionText(sent)).replace('{1}', portionText(fresh)) : label('Yangi');
  return <div className="ap-line" data-testid="ap-line" data-order-item-id={item.id} data-state={fresh === 0 ? 'sent' : 'new'}>
    <button type="button" className="ap-line-main" onClick={onOpen}>
      {fresh === 0 ? <span className="ap-q">{portionText(item.quantity)}×</span> : <span className="ap-thumb"><Icon size={18} aria-hidden="true" /></span>}
      <span className="ap-grow">
        <b>{name}{item.is_takeaway && <span className="ap-tag ap-tag--bag"><ShoppingBag size={11} aria-hidden="true" />{label('Olib ketish')}</span>}</b>
        {item.special_note && <em className="ap-line-note">{item.special_note}</em>}
        {item.is_weighted && !isPriced(item) ? <em className="ap-bad">{label("💰 Narx yo'q")}</em>
          : <em><strong>{money(item.total_price)}</strong>{item.is_weighted && item.weight ? ` · ${item.weight} ${item.unit || label('kg')}` : ''} · {state}</em>}
      </span>
    </button>
    {fresh > 0 && !item.is_weighted && <span className="ap-qty">
      <button type="button" aria-label={label(last ? "Taomni o'chirish" : 'Kamaytirish')} disabled={blocked || !canDecreaseOrderItem(user, item)} onClick={() => handleQtyChange(item, -Math.min(1, fresh), true)}>
        {last ? <X size={18} aria-hidden="true" /> : <Minus size={18} aria-hidden="true" />}
      </button>
      <b>{portionText(item.quantity)}</b>
      <button type="button" aria-label={label('Ko‘paytirish')} disabled={blocked} onClick={() => handleQtyChange(item, 1)}><Plus size={18} aria-hidden="true" /></button>
    </span>}
  </div>;
}

function LineSheet({ item, pos, name, locked, onClose }) {
  const { editQuantity, handleDeleteItem, handleQtyChange, label, mutationStatus, openPortion, openWeightEditor, sendingToKitchen, toggleItemTakeaway, user } = pos;
  const { sent, fresh } = lineState(item);
  const unsaved = String(item.id).startsWith('pending:');
  const busy = locked || sendingToKitchen;
  const waiting = busy || unsaved || mutationStatus.pending > 0;
  const then = action => () => { onClose(); action(); };
  return <Sheet title={name} sub={[`${money(item.unit_price)} ${label('so‘m')}`, item.added_by_name, item.item_time].filter(Boolean).join(' · ')} onClose={onClose} closeLabel={label('Yopish')} data-testid="ap-line-sheet">
    {!item.is_weighted && <div className="ap-stepper">
      <button type="button" aria-label={label('Kamaytirish')} disabled={busy || !canDecreaseOrderItem(user, item)} onClick={() => handleQtyChange(item, -Math.min(1, item.quantity))}><Minus size={20} aria-hidden="true" /></button>
      <b data-testid="ap-line-quantity">{portionText(item.quantity)}</b>
      <button type="button" aria-label={label('Ko‘paytirish')} disabled={busy} onClick={() => handleQtyChange(item, 1)}><Plus size={20} aria-hidden="true" /></button>
    </div>}
    <p className="ap-calc">{label('{0} oshxonada · {1} yangi').replace('{0}', portionText(sent)).replace('{1}', portionText(fresh))} · <b>{money(item.total_price)} {label('so‘m')}</b></p>
    {item.special_note && <p className="ap-calc" data-testid="ap-line-comment">{label('Izoh')}: <b>{item.special_note}</b></p>}
    {/* Only while the kitchen does not have the dish; after that a new «С собой» dish is added instead. */}
    {sent === 0 && !unsaved && <TakeawaySwitch label={label} on={Boolean(item.is_takeaway)} disabled={waiting} onToggle={() => toggleItemTakeaway(item)} />}
    {item.is_weighted ? <>
      <Action icon={Scale} text={label('Narx va og‘irlik')} disabled={busy || unsaved} onClick={then(() => openWeightEditor(item))} />
      <Action icon={Pencil} text={label('Miqdor')} disabled={waiting} onClick={then(() => editQuantity(item))} />
    </> : <Action icon={Pencil} text={label('Miqdor yoki summani yozish')} disabled={waiting} onClick={then(() => openPortion(item))} />}
    <button type="button" className="ap-btn ap-btn--exit" disabled={waiting || !canDeleteOrderItem(user, item)} onClick={then(() => handleDeleteItem(item.id))}>
      <Trash2 size={17} aria-hidden="true" />{label(kitchenSentQuantity(item) > 0 ? 'Taomni bekor qilish' : "Taomni o'chirish")}
    </button>
  </Sheet>;
}

function MoreSheet({ pos, onClose, onBill, onMove }) {
  const { activeOrder, freshCount, handleSendToKitchen, helping, label, mutationStatus, openTransfer, orderType, selectedTable, sendingToKitchen, setKitchenNoteModalOpen, startNewTableOrder, tableOrders } = pos;
  const locked = Boolean(activeOrder.precheck_locked);
  const busy = sendingToKitchen || mutationStatus.pending > 0;
  const then = action => () => { onClose(); action(); };
  const atTable = orderType === 'table' && Boolean(selectedTable);
  // Moving the table (or joining two) works with one bill on it; otherwise this bill moves on its own.
  const moveBill = tableOrders.length > 1 ? () => onMove('order') : then(openTransfer);
  return <Sheet title={label('Buyurtma {0}').replace('{0}', activeOrder.order_number || '')} onClose={onClose} closeLabel={label('Yopish')} data-testid="ap-more-sheet">
    {atTable && <Action icon={FilePlus2} text={label('Stolga yangi buyurtma')} note={label('Alohida hisob')} data-testid="ap-more-new" disabled={busy} onClick={then(startNewTableOrder)} />}
    {atTable && !helping && <Action icon={ArrowRightLeft} text={label('Boshqa stolga ko‘chirish')} data-testid="ap-more-move" disabled={busy || locked} onClick={moveBill} />}
    {atTable && !helping && guestsWithDishes(activeOrder.items).length > 1 && <Action icon={UserRoundPlus} text={label('Mehmonni boshqa stolga ko‘chirish')} data-testid="ap-more-guest" disabled={busy || locked} onClick={() => onMove('guest')} />}
    {!helping && <Action icon={MessageSquare} text={label('Buyurtmaga izoh')} disabled={locked} onClick={then(() => setKitchenNoteModalOpen(true))} />}
    <Action icon={Printer} text={label('Пречек chiqarish')} note={label('Chop etilgandan keyin hisob qulflanadi')} onClick={onBill} />
    {!helping && freshCount === 0 && <Action icon={Send} text={label('Begunokni qayta chiqarish')} disabled={busy || !activeOrder.items?.length} onClick={then(() => handleSendToKitchen(true))} />}
  </Sheet>;
}

/** «Рассчитать»: the waiter sees the bill and prints the «Пречек»; closing it is the cashier's. */
function BillSheet({ pos, onClose }) {
  const { activeOrder, canPrintPrecheck, handlePrintBill, label, mutationStatus, printingBill, unsentDishCount } = pos;
  const rows = [['Taomlar:', activeOrder.subtotal]];
  if (activeOrder.service_fee_amount) rows.push([`${label('Xizmat')}${activeOrder.service_fee_percent ? ` ${activeOrder.service_fee_percent}%` : ''}`, activeOrder.service_fee_amount]);
  if (activeOrder.discount) rows.push(['Chegirma', -activeOrder.discount]);
  const waiting = unsentDishCount > 0 || mutationStatus.pending > 0;
  return <Sheet title={label('Hisoblash')} sub={activeOrder.order_number} onClose={onClose} closeLabel={label('Yopish')} data-testid="ap-bill-sheet">
    {rows.map(([text, value]) => <p key={text} className="ap-sum"><span>{label(text)}</span><b>{money(value)}</b></p>)}
    <p className="ap-sum ap-sum--big"><span>{label('Jami hisob:')}</span><b data-testid="ap-bill-total">{money(activeOrder.total)} {label('so‘m')}</b></p>
    <p className="ap-note ap-note--top"><Info size={14} aria-hidden="true" /> {label('Hisobni kassir yoki administrator yopadi.')}</p>
    {waiting && <p className="ap-notice ap-bad">{label('Avval taomlarni oshxonaga yuboring, keyin пречек chiqaring.')}</p>}
    <button type="button" className="ap-btn ap-btn--pri" data-testid="ap-print" disabled={!canPrintPrecheck || waiting || printingBill} onClick={() => { onClose(); handlePrintBill(); }}>
      <Printer size={17} aria-hidden="true" />{label('Пречек chiqarish')}
    </button>
  </Sheet>;
}

/** Leaving with dishes the kitchen has not received: send them, stay, or leave them saved on the order. */
export function ExitDialog({ pos, onClose, onLeave }) {
  const { activeOrder, freshCount, handleSendToKitchen, label, sendingToKitchen } = pos;
  return <Sheet center title={label('Taomlar oshxonaga yuborilmagan')} onClose={onClose} data-testid="ap-exit">
    <p>{label('Yangi: {0}').replace('{0}', freshCount)}</p>
    <button type="button" className="ap-btn ap-btn--pri" data-testid="ap-exit-send" disabled={sendingToKitchen || Boolean(activeOrder?.integrity_warning)} onClick={() => { onClose(); handleSendToKitchen(false); }}>{label('Oshxonaga yuborish')}</button>
    <button type="button" className="ap-btn ap-btn--soft" data-testid="ap-exit-stay" onClick={onClose}>{label('Buyurtmada qolish')}</button>
    <button type="button" className="ap-btn ap-btn--ghost" data-testid="ap-exit-leave" onClick={onLeave}>{label('Yubormasdan chiqish')}</button>
  </Sheet>;
}
