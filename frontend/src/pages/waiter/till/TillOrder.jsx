import { useLanguage } from '../../../context/LanguageContext';
import React, { useEffect, useState } from 'react';
import { ChevronLeft, CreditCard, MoreHorizontal, Plus, Send } from 'lucide-react';
import { useNavigationOverlay } from '../../../hooks/useNavigationOverlay';
import { tableDisplayName } from '../../../utils/tableDirectory';
import { useMenuPhotos } from '../alipos/aliposMode';
import { ExitDialog } from '../alipos/OrderScreen';
import OrderSheets from '../alipos/OrderSheets';
import { money } from '../alipos/tableModel';
import TillMenu, { TILL_MENU_START, TillFavorites } from './TillMenu';
import TillOrderSheets from './TillOrderSheets';
import TillOrderSide from './TillOrderSide';
import { restDue } from './tillOrderModel';

/**
 * Inside a table or a takeaway/delivery order: the bill on the left, the menu in the middle, «Избранное» on the
 * right and «Назад / + Гость / Ещё / На кухню / Оплатить» below. «Оплатить» opens the unchanged payment window.
 */
export default function TillOrder({ pos }) {
  const { getLocationName } = useLanguage();
  const { activeOrder, addGuest, canCheckout, freshCount, guestCount, handleSendToKitchen, kitchenEditNotice, kitchenSendSuccess, label, mobileTab, modeSwitchBusy, mutationStatus, openCheckout, orderType, selectAdminOrderMode, selectedTable, selectionKey, sendingToKitchen, setMobileTab } = pos;
  const [photos, togglePhotos] = useMenuPhotos();
  const [menu, setMenu] = useState(TILL_MENU_START);
  const [lineId, setLineId] = useState(null);
  const [name, setName] = useState(null);
  const [leaving, setLeaving] = useState(false);
  // Another table or order starts at the top of the menu with nothing chosen.
  useEffect(() => { setMenu(TILL_MENU_START); setLineId(null); setName(null); setLeaving(false); }, [selectionKey]);
  useEffect(() => { setLineId(null); setName(null); }, [activeOrder?.id]);
  useNavigationOverlay('till-window', name != null, open => { if (!open) setName(null); });
  useNavigationOverlay('till-exit', leaving, setLeaving);
  const selected = activeOrder?.items?.find(item => item.id === lineId) || null;
  const locked = Boolean(activeOrder?.precheck_locked);
  const title = selectedTable ? tableDisplayName(selectedTable, label, getLocationName) : label('Stol buyurtmasi');
  const view = mobileTab === 'cart' ? 'order' : 'menu';

  // Back to the hall, or to the takeaway/delivery list this order came from.
  const leave = () => selectAdminOrderMode(orderType);
  const back = () => { if (freshCount > 0) setLeaving(true); else leave(); };
  // The windows drawn in the AliPos look are taken out here; moving a table keeps the classic one (it can swap).
  const sheets = { ...pos, transferModalOpen: false };

  return <div className="till-order" data-view={view} data-testid="till-order-screen">
    <nav className="till-switch" aria-label={label('Buyurtma ko‘rinishi')}>
      <button type="button" aria-pressed={view === 'menu'} onClick={() => setMobileTab('menu')}>{label('Taomlar')}</button>
      <button type="button" aria-pressed={view === 'order'} onClick={() => setMobileTab('cart')}>{label('Buyurtma')} ({activeOrder?.items?.length ?? 0})</button>
    </nav>
    <div className="till-cols">
      <TillOrderSide pos={pos} title={title} selected={selected} onSelect={setLineId} onWindow={setName} />
      <TillMenu pos={pos} state={menu} onState={patch => setMenu(previous => ({ ...previous, ...patch }))} photos={photos} onTogglePhotos={togglePhotos} />
      <TillFavorites pos={pos} />
    </div>
    <footer className="till-obar">
      {kitchenEditNotice?.scope === selectionKey ? <p className="till-notice" role="status">{label(kitchenEditNotice.message)}</p>
        : kitchenSendSuccess && <p className="till-notice ap-good" role="status">{label('✅ Buyurtma oshxona navbatiga qabul qilindi')}</p>}
      <button type="button" className="till-btn" data-testid="till-back" disabled={modeSwitchBusy || mutationStatus.pending > 0} onClick={back}><ChevronLeft size={18} aria-hidden="true" /><span>{label('Orqaga')}</span></button>
      {orderType === 'table' && <button type="button" className="till-btn" data-testid="till-guest-add" disabled={locked || guestCount >= 50 || sendingToKitchen || mutationStatus.pending > 0} onClick={addGuest}>
        <Plus size={18} aria-hidden="true" /><span>{label('Mehmon')}</span></button>}
      <button type="button" className="till-btn" data-testid="till-more-button" aria-haspopup="dialog" onClick={() => setName('more')}><MoreHorizontal size={18} aria-hidden="true" /><span>{label('Yana')}</span></button>
      <span className="till-space" />
      <button type="button" className="till-btn" data-testid="till-send" disabled={!activeOrder || sendingToKitchen || Boolean(activeOrder.integrity_warning)} onClick={() => handleSendToKitchen(false)}>
        <Send size={18} aria-hidden="true" /><span>{sendingToKitchen ? label('Tasdiqlanmoqda...') : label('Oshxonaga')}</span>
        {freshCount > 0 && <i className="till-fresh">{freshCount}</i>}
      </button>
      {canCheckout && <button type="button" className="till-btn till-btn--pay" data-testid="till-pay" disabled={!activeOrder || sendingToKitchen || !activeOrder.items?.length || Boolean(activeOrder.integrity_warning)} onClick={openCheckout}>
        <CreditCard size={18} aria-hidden="true" /><span>{label('To‘lash')}</span><b>{money(restDue(activeOrder, mutationStatus.pending > 0) ?? activeOrder?.total)}</b>
      </button>}
    </footer>
    <TillOrderSheets pos={pos} name={name} open={setName} item={selected} />
    {leaving && <ExitDialog pos={pos} onClose={() => setLeaving(false)} onLeave={() => { setLeaving(false); leave(); }} />}
    <OrderSheets pos={sheets} />
  </div>;
}
