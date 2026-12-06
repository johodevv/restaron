import React from 'react';
import { ArrowRightLeft, ChevronDown, ChevronRight, Flame, Lock, MessageSquare, Minus, Plus, Printer, ShoppingBag, User, UserRound, X } from 'lucide-react';
import { counterOrderLabels } from '../../../utils/counterOrders';
import { portionText } from '../../../utils/portionPrice';
import { clock, lineState } from '../alipos/orderModel';
import { money } from '../alipos/tableModel';
import { lineTools, restDue, tillGroups } from './tillOrderModel';

/** The left column of the till order screen: the bill by guests, its totals and the buttons for the chosen line. */
export default function TillOrderSide({ pos, title, selected, onSelect, onWindow }) {
  const { activeGuest, activeOrder, allItems, cancelPrecheck, cancellingPrecheck, customerName, getLocalizedName, guestCount, isPrivileged, label, mutationStatus, newOrderMode, orderLoading, orderType, pickGuest, selectionKey, sendingToKitchen, setCustomerDetailsOpen, tableOrders, ui } = pos;
  const atTable = orderType === 'table';
  const items = activeOrder?.items || [];
  const pending = !activeOrder && mutationStatus.scope === selectionKey ? mutationStatus.firstItems || [] : [];
  const locked = Boolean(activeOrder?.precheck_locked);
  const nameOf = item => getLocalizedName(allItems.find(entry => entry.id === item.menu_item_id) || { name: item.menu_item_name }) || ui('Taom');
  const groups = tillGroups(items, guestCount);
  const count = atTable ? tableOrders.length + (newOrderMode ? 1 : 0) : 0;
  const number = activeOrder?.order_number || label('Yangi hisob');
  const who = activeOrder?.waiter_name ? label(activeOrder.waiter_name) : '';

  return <aside className="till-side" data-testid="till-order">
    <header className="till-ohead">
      <div className="till-grow">
        <h1>{atTable ? title : <span lang="ru">{counterOrderLabels[orderType]}</span>}</h1>
        {atTable && count > 0
          ? <button type="button" className="till-number" aria-haspopup="dialog" data-testid="till-orders" onClick={() => onWindow('orders')}>
            {number}{count > 1 ? ` · ${label('{0} buyurtma').replace('{0}', count)}` : ''}<ChevronDown size={13} aria-hidden="true" />
          </button>
          : <p className="ap-sub">{number}</p>}
      </div>
      <div className="till-ometa">
        {activeOrder?.created_at && <p className="ap-sub">{clock(activeOrder.created_at)}</p>}
        {atTable
          ? <p className="ap-sub"><User size={11} aria-hidden="true" />{[guestCount, who].filter(Boolean).join(' · ')}</p>
          : <button type="button" className="till-number" data-testid="till-customer" onClick={() => setCustomerDetailsOpen(true)}>
            <UserRound size={13} aria-hidden="true" />{activeOrder?.customer_name || customerName || label('Mijoz ma’lumotlari')}
          </button>}
      </div>
      <button type="button" className="ap-ib" aria-label={label('Hisoblash')} title={label('Hisoblash')} data-testid="till-bill" disabled={!items.length} onClick={() => onWindow('bill')}>
        <Printer size={18} aria-hidden="true" />
      </button>
    </header>

    {activeOrder?.precheck_locked && <div className="ap-banner ap-banner--pre" role="status" data-testid="precheck-banner"><Lock size={16} aria-hidden="true" />
      <span className="till-grow">{label(locked ? 'Пречек chiqarilgan — hisob qulflangan' : 'Пречек chiqarilgan')}</span>
      {locked && isPrivileged && <button type="button" className="till-unlock" disabled={cancellingPrecheck} onClick={cancelPrecheck}>{label('Пречекни bekor qilish')}</button>}
    </div>}
    {activeOrder?.integrity_warning && <p className="ap-banner ap-banner--bad" role="alert">{activeOrder.integrity_warning}</p>}
    {activeOrder?.kitchen_note && <p className="till-knote"><MessageSquare size={13} aria-hidden="true" /><span>{activeOrder.kitchen_note}</span></p>}

    <div className="till-lines" role="region" aria-label={label('Buyurtma taomlari')} data-testid="till-lines">
      {orderLoading ? <p className="ap-empty">{label('Yuklanmoqda...')}</p>
        : pending.length ? pending.map((intent, index) => <div key={index} className="till-line">
          <i aria-hidden="true" /><span className="till-grow">{getLocalizedName(intent.menu)}<em>{label(mutationStatus.error ? 'Xatolik' : 'Saqlanmoqda...')}</em></span>
          <span className="till-q">{portionText(intent.quantity)}×</span>
        </div>)
          : !groups.length ? <p className="ap-empty">{label("Ushbu stolda hali zakaz yo'q")}</p>
            : groups.map(group => <section key={group.guest ?? 'all'}>
              {group.guest != null && <button type="button" className="till-ghead" aria-pressed={activeGuest === group.guest} data-guest={group.guest}
                title={label('Yangi taomlar shu mehmonga qo‘shiladi')} onClick={() => pickGuest(group.guest)}>
                <span>{ui('Mehmon {0}', group.guest)}</span><span>{money(group.total)}</span>
              </button>}
              {group.items.map(item => <Line key={item.id} item={item} pos={pos} name={nameOf(item)} chosen={selected?.id === item.id} onSelect={() => onSelect(selected?.id === item.id ? null : item.id)} />)}
            </section>)}
    </div>

    <Totals pos={pos} onBill={() => onWindow('bill')} />
    <LineTools pos={pos} item={selected} locked={locked} sending={sendingToKitchen} onWindow={onWindow} />
  </aside>;
}

function Line({ item, pos, name, chosen, onSelect }) {
  const { isPriced, label } = pos;
  const { sent, fresh } = lineState(item);
  const state = sent > 0 && fresh > 0 ? label('{0} oshxonada · {1} yangi').replace('{0}', portionText(sent)).replace('{1}', portionText(fresh)) : '';
  const unpriced = item.is_weighted && !isPriced(item);
  return <button type="button" className="till-line" aria-pressed={chosen} data-testid="till-line" data-state={fresh === 0 ? 'sent' : 'new'} onClick={onSelect}>
    {sent > 0 ? <Flame size={15} aria-label={label('Oshxonada')} /> : <i aria-label={label('Yangi')} />}
    <span className="till-grow">
      {name}{item.is_takeaway && <span className="ap-tag ap-tag--bag"><ShoppingBag size={11} aria-hidden="true" /><span className="till-sr">{label('Olib ketish')}</span></span>}
      {item.special_note && <em className="till-note">{item.special_note}</em>}
      {item.is_weighted && item.weight ? <em>{item.weight} {item.unit || label('kg')}</em> : null}
      {state && <em>{state}</em>}
    </span>
    <span className="till-q">{portionText(item.quantity)}×</span>
    {unpriced ? <b className="ap-bad">{label("💰 Narx yo'q")}</b> : <b>{money(item.total_price)}</b>}
  </button>;
}

/** Sums as the server sent them. «Обслуживание» opens the percent (or delivery fee) editor, «Итого» the bill. */
function Totals({ pos, onBill }) {
  const { activeOrder, draftDeliveryFee, label, modeSwitchBusy, mutationStatus, openAccountFee, orderType, sendingToKitchen, useAdminOrderModes } = pos;
  const due = restDue(activeOrder, mutationStatus.pending > 0);
  const delivery = orderType === 'delivery';
  const editable = useAdminOrderModes && (delivery || (activeOrder && ['dine_in', 'table'].includes(activeOrder.order_type)));
  const draft = delivery && !activeOrder && draftDeliveryFee;
  const percent = activeOrder?.service_fee_percent;
  const fee = <><span>{label(delivery ? 'Dastavka' : 'Xizmat')}{percent ? <i className="till-pct">{percent}%</i> : null}</span>
    <b>{draft ? (draftDeliveryFee.mode === 'none' ? label('Ustamasiz') : `${money(draftDeliveryFee.value)}${draftDeliveryFee.mode === 'percent' ? '%' : ''}`) : `+${money(activeOrder?.service_fee_amount)}`}</b></>;
  return <div className="till-sums">
    <p className="till-kv"><span>{label('Taomlar:')}</span><b>{money(activeOrder?.subtotal)}</b></p>
    {editable ? <button type="button" className="till-kv" data-testid="till-fee" disabled={activeOrder?.is_paid || modeSwitchBusy || sendingToKitchen || Boolean(activeOrder?.integrity_warning)} onClick={openAccountFee}>{fee}</button>
      : <p className="till-kv">{fee}</p>}
    {activeOrder?.discount > 0 && <p className="till-kv" data-testid="till-discount"><span>{label('Chegirma')}{activeOrder.discount_percent ? <i className="till-pct">{activeOrder.discount_percent}%</i> : null}</span><b>−{money(activeOrder.discount)}</b></p>}
    {activeOrder?.advance_amount > 0 && <p className="till-kv" data-testid="till-advance"><span>{label('Avans')}</span><b>{money(activeOrder.advance_amount)}</b></p>}
    {due != null && <p className="till-kv" data-testid="till-due"><span>{label('To‘lash qoldi')}</span><b>{money(due)}</b></p>}
    <button type="button" className="till-kv till-kv--big" data-testid="till-total" disabled={!activeOrder?.items?.length} onClick={onBill}>
      <span>{label('Jami hisob:')}<ChevronRight size={16} aria-hidden="true" /></span><b>{money(activeOrder?.total)}</b>
    </button>
  </div>;
}

function LineTools({ pos, item, locked, sending, onWindow }) {
  const { guestCount, handleDeleteItem, handleQtyChange, label, mutationStatus, openPortion, openWeightEditor, toggleItemTakeaway, user } = pos;
  const can = lineTools(item, { user, locked, sending, saving: mutationStatus.pending > 0, guestCount });
  const tool = (testid, title, enabled, onClick, content, extra = {}) => <button type="button" data-testid={`till-tool-${testid}`}
    aria-label={label(title)} title={label(title)} disabled={!enabled} onClick={onClick} {...extra}>{content}</button>;
  return <div className="till-tools" role="toolbar" aria-label={label('Tanlangan taom amallari')}>
    {tool('plus', 'Ko‘paytirish', can.plus, () => handleQtyChange(item, 1), <Plus size={18} aria-hidden="true" />)}
    {tool('minus', 'Kamaytirish', can.minus, () => handleQtyChange(item, -Math.min(1, item.quantity)), <Minus size={18} aria-hidden="true" />)}
    {tool('quantity', item?.is_weighted ? 'Narx va og‘irlik' : 'Miqdor yoki summani yozish', can.quantity, () => item.is_weighted ? openWeightEditor(item) : openPortion(item), <span>123</span>)}
    {tool('comment', 'Taomga izoh (oshxona ko‘radi)', can.comment, () => onWindow('comment'), <MessageSquare size={17} aria-hidden="true" />)}
    {tool('takeaway', 'Olib ketish', can.takeaway, () => toggleItemTakeaway(item), <ShoppingBag size={17} aria-hidden="true" />, { 'aria-pressed': Boolean(item?.is_takeaway) })}
    {tool('guest', 'Boshqa mehmonga o‘tkazish', can.guest, () => onWindow('line-guest'), <ArrowRightLeft size={17} aria-hidden="true" />)}
    {tool('remove', "Taomni o'chirish", can.remove, () => handleDeleteItem(item.id), <X size={19} aria-hidden="true" />)}
  </div>;
}
