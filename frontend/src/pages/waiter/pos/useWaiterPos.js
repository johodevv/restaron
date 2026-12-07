import { parsePortion, portionText, roundPortion } from '../../../utils/portionPrice';
import { useUiLabel, useLanguage } from '../../../context/LanguageContext';
import { previewOrderTotals } from '../../../utils/posTotals';
import { useDialogFocus } from '../../../hooks/useDialogFocus';
import { usePanelHistory } from '../../../hooks/usePanelHistory';
import { useNavigationOverlay } from '../../../hooks/useNavigationOverlay';
import { posLabel } from '../../../utils/posLabels';
import React, { useState, useEffect, useRef, useCallback } from 'react';
import api from '../../../utils/api';
import { latestOrder } from '../../../utils/orderSync';
import { unsentLineCount } from '../../../utils/menuQuantities';
import { normalizeDishNote, sameLineKind, createPosMutationQueue } from '../../../utils/posMutationQueue';
import { canDeleteOrderItem, canDecreaseOrderItem, helpsAtTable, kitchenSentQuantity } from '../../../utils/kitchenPermissions';
import { convertWeightedInput, weightedUpdatePayload } from '../../../utils/weightedItem';
import { useAuth } from '../../../context/AuthContext';
import { useWebSocket } from '../../../context/WebSocketContext';
import { openCounterOrders } from '../../../utils/counterOrders';
import { usePosData } from './usePosData';
import { useAccountFee } from './useAccountFee';
import { useKitchenSend } from './useKitchenSend';
import { appConfirm, appPrompt } from '../../../utils/appDialog';
import { useTableTransfer } from './useTableTransfer';
import { isOrderBackToMenu } from '../waiterNavigation';

/**
 * Everything the waiter screen (and the admin till, POSView) knows and can do. Screens get the
 * returned object as `pos` and only call its actions. Each design (classic/, alipos/) is a view of it.
 */
export function useWaiterPos({ showModeSwitch: propShowModeSwitch, canCheckout: propCanCheckout, restaurantId: propRestaurantId, onOrderViewChange, compactMenu = false, adminOrderNavigation = false, returnToTablesToken = 0, leaveGuardRef } = {}) {
  const ctx = {}; // filled at the end of every render; sub-hook actions read it when called
  const ui = useUiLabel();
  const { lang, getCategoryName, getDishName, getLocationName } = useLanguage();
  const label = text => posLabel(text, lang);
  const { user, isAdmin, isCashier, canCheckout: authCanCheckout } = useAuth();
  // The «Aloqa yo'q» bar is the app-wide ConnectionBanner (App.jsx).
  const { addEventListener, playChime, connected, addNotification } = useWebSocket() || {};
  const restaurantId = propRestaurantId || user?.restaurant_id || 1;

  // 7. Toast xabarlari (alert o'rniga)
  const showToast = useCallback((message, type = 'info', title = null) => {
    if (typeof addNotification === 'function') {
      addNotification({
        type,
        title: title || (type === 'urgent' ? 'Xatolik' : type === 'warning' ? 'Ogohlantirish' : type === 'success' ? 'Muvaffaqiyatli' : 'Xabar'),
        message: String(message || ''),
      });
    }
  }, [addNotification]);
  const waiterMenuTools = user?.role === 'waiter';

  // Vakolatlarni qat'iy ajratish:
  // Ofitsiant (waiter) roli hech qachon rejim almashtira olmaydi va to'lov (checkout) qila olmaydi!
  const isPrivileged = user?.role === 'admin' || user?.role === 'cashier' || user?.role === 'developer';
  const canCheckout = propCanCheckout !== undefined ? propCanCheckout : isPrivileged;
  const showModeSwitch = propShowModeSwitch !== undefined ? propShowModeSwitch : isPrivileged;
  const useAdminOrderModes = adminOrderNavigation && isPrivileged && showModeSwitch && canCheckout;

  // Ekran: 'pos' (stollar zakazi) | 'calls' (Chaqiruvlar) | 'ready' (Oshxonadan tayyor)
  const [activeTab, setActiveTab] = useState('pos');
  // Rejim: 'table' (Stolda) | 'takeaway' (Olib ketish) | 'delivery' (Dastavka)
  // Ofitsiantda doimo 'table' bo'lib turadi va rejim almashtirgich ko'rinmaydi.
  const [orderType, setOrderType] = useState('table');
  const [customerName, setCustomerName] = useState('');
  const [customerPhone, setCustomerPhone] = useState('');
  const [deliveryAddress, setDeliveryAddress] = useState('');
  // Mobil ekranda Savat va Menyu orasida qulay o'tish holati ('menu' | 'cart')
  const [mobileTab, setMobileTab] = useState('menu');

  const { tables, setTables, categories, setCategories, selectedCatId, setSelectedCatId, calls, setCalls, readyOrders,
    setReadyOrders, orders, setOrders, loading, loadError, loadInitialData, handleResolveCall, handleDeliverOrder, syncSavedOrder,
  } = usePosData({ restaurantId, user, addEventListener, showToast });
  const [menuCategoriesOpen, setMenuCategoriesOpen] = useState(false);
  useNavigationOverlay('pos-menu-categories', isPrivileged && menuCategoriesOpen, setMenuCategoriesOpen);
  const [searchItemQuery, setSearchItemQuery] = useState('');
  // Active Table & Active Order (Left POS Panel)
  const [selectedTable, setSelectedTable] = useState(null);
  // Stol zonasi (Zal / Terrassa / Ko'cha / VIP). '' — hammasi.
  const [selectedZone, setSelectedZone] = useState('');
  const [tableScope, setTableScope] = useState('zone');
  const [openingTableId, setOpeningTableId] = useState(null);
  const [cardActionBusyId, setCardActionBusyId] = useState(null);
  const cardActionLock = useRef(false);
  const [receiptChoice, setReceiptChoice] = useState(null);
  const openingTableLock = useRef(false);
  const [showOccupiedTables, setShowOccupiedTables] = useState(adminOrderNavigation);
  const [showTableBrowser, setShowTableBrowser] = useState(false);
  const [browsingTables, setBrowsingTables] = useState(true);
  const browsingTablesRef = useRef(browsingTables);
  browsingTablesRef.current = browsingTables;
  const openedTableSnapshotRef = useRef(null);
  const [browsingCounterOrders, setBrowsingCounterOrders] = useState(false);
  const [openingCounterOrderId, setOpeningCounterOrderId] = useState(null);
  const [customerDetailsOpen, setCustomerDetailsOpen] = useState(false);
  const [showOrderPicker, setShowOrderPicker] = useState(false);
  const [orderSearch, setOrderSearch] = useState('');
  const customerDialogRef = useDialogFocus(customerDetailsOpen, () => setCustomerDetailsOpen(false));
  const orderPickerRef = useDialogFocus(showOrderPicker, () => setShowOrderPicker(false));
  const tablePickerRef = useDialogFocus(showTableBrowser, () => setShowTableBrowser(false));
  const [activeOrder, setActiveOrder] = useState(null);
  const [orderLoading, setOrderLoading] = useState(false);
  const [orderReadError, setOrderReadError] = useState(null);
  const { feeEditor, setFeeEditor, feeValue, setFeeValue, feeMode, setFeeMode, draftDeliveryFee, setDraftDeliveryFee,
    feeError, savingFee, feeSaveLock, openAccountFee, saveAccountFee, resetFeeEditor } = useAccountFee(ctx, activeOrder);
  // Tortiladigan taom (baliq, go'sht) og'irligini kiritish oynasi
  const [weightModalItem, setWeightModalItem] = useState(null);
  const [weightValue, setWeightValue] = useState('');
  // Tortiladigan taomning SUMMASI — ofitsiant kg emas, pulini yozadi
  const [priceValue, setPriceValue] = useState('');
  const [weightEditedField, setWeightEditedField] = useState('price');
  const weightSaveLock = useRef(false);
  const [printingBill, setPrintingBill] = useState(false);
  const [savingWeight, setSavingWeight] = useState(false);
  const weightDialogRef = useDialogFocus(!!weightModalItem, () => { if (!weightSaveLock.current) setWeightModalItem(null); });

  // O'lchanadigan taom hajmi (1.5 L kola, 1.4 kg baliq) uchun oyna
  const [sizeModalItem, setSizeModalItem] = useState(null);
  // O4: a cut of a dish the kitchen already has waits here until a reason is chosen.
  const [cancelReasons, setCancelReasons] = useState([]);
  const [cancelRequest, setCancelRequest] = useState(null);
  // O5: AliPos «С собой» switch in the menu — dishes added while it is on are takeaway.
  const [takeawayMode, setTakeawayMode] = useState(false);
  const loadCancelReasons = useCallback(() => api.get('/cancel-reasons/')
    .then(list => { if (mountedRef.current && Array.isArray(list)) setCancelReasons(list); return list; })
    .catch(() => null), []);
  useEffect(() => { loadCancelReasons(); }, [loadCancelReasons]);
  // Dishes the kitchen had that were cut from the open bill: shown struck through, so a cut never just vanishes.
  const [cancelledItems, setCancelledItems] = useState([]);
  const [dishChange, setDishChange] = useState(null);
  const [leaveRequest, setLeaveRequest] = useState(null);
  const leaveRequestRef = useRef(null);
  const dishRemovalVisualRef = useRef(null);
  useEffect(() => {
    if (!dishChange) return undefined;
    const timer = setTimeout(() => setDishChange(null), 5000);
    return () => clearTimeout(timer);
  }, [dishChange]);
  const cancelledOrderId = activeOrder?.id;
  const cancelledKey = `${activeOrder?.version ?? ''}:${activeOrder?.items?.length ?? 0}`;
  useEffect(() => {
    if (!cancelledOrderId || String(cancelledOrderId).startsWith('pending')) { setCancelledItems([]); return undefined; }
    let live = true;
    api.get(`/orders/${cancelledOrderId}/cancelled-items`)
      .then(list => { if (live && mountedRef.current && Array.isArray(list)) setCancelledItems(list); })
      .catch(() => {});
    return () => { live = false; };
  }, [cancelledOrderId, cancelledKey]);
  // O10: ready dish comments (AliPos «Комментарии»); `category_id` empty = for every dish.
  const [dishComments, setDishComments] = useState([]);
  const loadDishComments = useCallback(() => api.get('/dish-comments/')
    .then(list => { if (mountedRef.current && Array.isArray(list)) setDishComments(list); return list; })
    .catch(() => null), []);
  useEffect(() => { loadDishComments(); }, [loadDishComments]);
  const dishCommentsFor = useCallback(menuItem => dishComments.filter(comment =>
    comment.category_id == null || comment.category_id === menuItem?.category_id), [dishComments]);
  const portionSaveLock = useRef(false);
  const [savingSize, setSavingSize] = useState(false);

  // POS Order items in local state (for fast reactive UI before sync)
  const [kitchenNote, setKitchenNote] = useState('');
  const [kitchenNoteModalOpen, setKitchenNoteModalOpen] = useState(false);
  const { confirmedOrderId, setConfirmedOrderId, pendingKitchenRef, pendingKitchen, handleSendToKitchen } = useKitchenSend(ctx);
  const kitchenSendSuccess = activeOrder?.id != null && confirmedOrderId === activeOrder.id;
  const [kitchenEditNotice, setKitchenEditNotice] = useState(null);
  useEffect(() => {
    if (!kitchenEditNotice) return;
    const timer = setTimeout(() => setKitchenEditNotice(null), 6000);
    return () => clearTimeout(timer);
  }, [kitchenEditNotice]);
  const sendingToKitchen = pendingKitchen.has(activeOrder?.id);
  const { transferZone, setTransferZone, transferModalOpen, setTransferModalOpen, swapMode, setSwapMode, transferLoading,
    mergePreview, setMergePreview, transferDialogRef, handleTransferTable, handleMergeAccounts, openTransfer,
  } = useTableTransfer(ctx, { activeOrder, selectedTable });
  // Bitta buyurtma uchun ketma-ket so'rovlar navbati va oxirgi so'rov id si
  const orderQueueRef = useRef(Promise.resolve());
  const latestRequestIdRef = useRef(0);
  // activeOrder yo'q holatida yangi buyurtma yaratilayotganda qulf (promise)
  const [mutationStatus, setMutationStatus] = useState({ pending: 0, error: null });
  const mutationQueueRef = useRef(null);
  const mountedRef = useRef(true);
  const selectionKey = orderType === 'table' ? `table:${selectedTable?.id || ''}` : orderType;
  const selectionKeyRef = useRef(selectionKey);
  // O8: several orders on a table (AliPos «1 заказ ▾»). The chosen one stays chosen across reloads;
  // «Новый заказ на стол» shows an empty order whose first dish opens a separate bill.
  const [tableOrders, setTableOrders] = useState([]);
  const [newOrderMode, setNewOrderMode] = useState(false);
  const newOrderModeRef = useRef(false);
  const chosenOrderIdRef = useRef(null);
  useEffect(() => { newOrderModeRef.current = newOrderMode; }, [newOrderMode]);
  useEffect(() => { setNewOrderMode(false); newOrderModeRef.current = false; chosenOrderIdRef.current = null; }, [selectionKey]);
  useEffect(() => {
    if (activeOrder?.id && !String(activeOrder.id).startsWith('pending')) chosenOrderIdRef.current = activeOrder.id;
  }, [activeOrder?.id]);
  selectionKeyRef.current = selectionKey;
  useEffect(() => { setTakeawayMode(false); }, [selectionKey]); // «С собой» is per order, like AliPos
  // O7: AliPos «Гость N». New dishes go to activeGuest; guestTab filters the order list ('all' | number | 'takeaway').
  const [activeGuest, setActiveGuest] = useState(1);
  const [draftGuestCount, setDraftGuestCount] = useState(1);
  const [guestTab, setGuestTab] = useState('all');
  useEffect(() => { setActiveGuest(1); setDraftGuestCount(1); setGuestTab('all'); }, [selectionKey]);
  const orderTypeRef = useRef(orderType);
  orderTypeRef.current = orderType;
  const activeOrderRef = useRef(activeOrder);
  activeOrderRef.current = activeOrder;
  const fetchVersionRef = useRef(0);
  if (!mutationQueueRef.current) mutationQueueRef.current = createPosMutationQueue({
    execute: async (intent, base, key) => {
      if (intent.barrier) await intent.barrier.catch(() => {});
      if (!mountedRef.current) throw new Error('Panel yopilgan. Hisobni qayta ochib tekshiring.');
      const options = { idempotent: true, headers: { 'Idempotency-Key': key } };
      if (intent.kind === 'add') {
        if (!base || base.status === 'cancelled' || base.is_paid) {
          return api.post('/orders/waiter-create', {
            ...intent.context, items: [{ menu_item_id: intent.menu.id, quantity: intent.quantity, is_takeaway: !!intent.isTakeaway, guest_number: intent.guestNumber || 1, special_note: intent.note || null }],
          }, options);
        }
        return api.post(`/orders/${base.id}/add-items`, {
          items: [{ menu_item_id: intent.menu.id, quantity: intent.quantity, is_takeaway: !!intent.isTakeaway, guest_number: intent.guestNumber || 1, special_note: intent.note || null }], send_to_kitchen_immediately: false,
        }, options);
      }
      const item = base?.items?.find(line => line.id === intent.itemId || (String(intent.itemId).startsWith('pending:') && line.menu_item_id === intent.menuId && line.added_by_user_id === intent.actorId && !line.is_weighted && sameLineKind(line, intent)));
      if (!item) throw new Error('Taom o‘zgargan. Bajarilmagan amallarni bekor qilib, hisobni yangilang.');
      return api.patch(`/orders/${base.id}/items/${item.id}/delta`, { delta: intent.delta, unsent_only: !!intent.unsentOnly, ...(intent.reason || {}) }, options);
    },
    onChange: (scope, order, pending, error, intents) => {
      if (!mountedRef.current) return;
      setMutationStatus({ pending, error, scope, firstItems: order ? [] : intents.filter(intent => intent.kind === 'add') });
      if (selectionKeyRef.current !== scope) return;
      if (error) dishRemovalVisualRef.current?.releasePending();
      const next = order?.status === 'cancelled' ? null : order;
      activeOrderRef.current = next;
      setActiveOrder(next);
    },
    onConfirmed: (scope, order, intent) => {
      if (!mountedRef.current) return;
      syncSavedOrder(order);
      if (selectionKeyRef.current !== scope) return;
      if (intent.kind === 'delta' && intent.delta < 0) {
        dishRemovalVisualRef.current?.confirm(intent.itemId);
        setDishChange({ scope, itemId: intent.itemId, name: intent.dishName, quantity: -intent.delta });
      }
      if (intent.cancelledSent) setKitchenEditNotice({ scope, message: 'Taom kamaytirildi. Oshxonaga og‘zaki xabar bering.' });
      if (intent.kind === 'add' && intent.menu.is_weighted) openWeightModalIfNeeded(order, intent.menu.id);
      if (intent.kind === 'add' && order?.id && intent.context?.new_order) {
        // The new bill exists now: keep it chosen and list it beside the others.
        chosenOrderIdRef.current = order.id; newOrderModeRef.current = false; setNewOrderMode(false);
        setTableOrders(previous => previous.some(value => value.id === order.id) ? previous : [...previous, order]);
      }
    },
  });
  useEffect(() => { mountedRef.current = true; return () => { mountedRef.current = false; }; }, []);
  useEffect(() => { onOrderViewChange?.(activeTab === 'pos' && !browsingTables); }, [activeTab, browsingTables, onOrderViewChange]);
  useEffect(() => () => onOrderViewChange?.(false), [onOrderViewChange]);
  const queueIntent = intent => {
    const queue = mutationQueueRef.current;
    if (queue.error) return;
    const barrier = queue.pending ? null : orderQueueRef.current;
    latestRequestIdRef.current += 1;
    orderQueueRef.current = queue.enqueue(selectionKeyRef.current, activeOrderRef.current, { ...intent, actorId: user.id, actorName: user.full_name || user.username, barrier },
      crypto.randomUUID?.() || `pos_${Date.now()}_${Math.random().toString(36).slice(2)}`);
  };

  useEffect(() => {
    latestRequestIdRef.current += 1;
    fetchVersionRef.current += 1;
    setOrderReadError(null);
    setWeightModalItem(null);
    setSizeModalItem(null);
    resetFeeEditor();
  }, [selectionKey]);
  // Checkout modal
  const [checkoutModalOpen, setCheckoutModalOpen] = useState(false);

  const handleCheckoutPaid = () => {
    setCheckoutModalOpen(false);
    setReceiptModalOpen(false);
    ++fetchVersionRef.current;
    ++latestRequestIdRef.current;
    activeOrderRef.current = null;
    setActiveOrder(null);
    if (useAdminOrderModes && orderType !== 'table') {
      setOrders(previous => previous.filter(order => order.id !== activeOrder?.id));
      setBrowsingCounterOrders(true);
    }
    if (orderType === 'table') setBrowsingTables(true);
    loadInitialData({ includeMenu: false, showLoading: false });
  };

  // Xprinter Thermal Receipt Modal
  const [receiptModalOpen, setReceiptModalOpen] = useState(false);
  const [thermalReceiptText, setThermalReceiptText] = useState('');
  const [thermalPrintDocument, setThermalPrintDocument] = useState(null);
  const [receiptModalTitle, setReceiptModalTitle] = useState('Chek (Xprinter)');

  // Sound toggle
  const [soundEnabled, setSoundEnabled] = useState(true);

  const modeSwitchBusy = mutationStatus.pending > 0 || savingWeight || savingSize || transferLoading || printingBill || savingFee;
  const insideAdminOrder = useAdminOrderModes && activeTab === 'pos' &&
    (orderType === 'table' ? !browsingTables : !browsingCounterOrders);
  const orderListBackLabel = label(orderType === 'table' ? 'Stollarga qaytish' : 'Buyurtmalar ro‘yxati');
  const closeLeaveRequest = () => { leaveRequestRef.current = null; setLeaveRequest(null); };
  const guardOrderLeave = action => {
    if (modeSwitchBusy || sendingToKitchen || mutationQueueRef.current.pending || leaveRequestRef.current) return false;
    const inOrder = activeTab === 'pos' && (orderType === 'table' ? !browsingTablesRef.current : !browsingCounterOrders);
    const order = activeOrderRef.current;
    const ownItems = helpsAtTable(user, order) ? order?.items?.filter(item => item.added_by_user_id === user.id) : order?.items;
    if (inOrder && order && !order.is_paid && unsentLineCount(ownItems) > 0) {
      const request = { scope: selectionKeyRef.current, orderId: order.id, action };
      leaveRequestRef.current = request; setLeaveRequest(request);
      return false;
    }
    action();
    return true;
  };
  const leaveWithoutSending = () => {
    const request = leaveRequestRef.current;
    closeLeaveRequest();
    if (request?.scope === selectionKeyRef.current) request.action();
  };
  const sendBeforeLeaving = async () => {
    const request = leaveRequestRef.current;
    if (!request || sendingToKitchen || mutationQueueRef.current.pending) return;
    const sent = await handleSendToKitchen(false);
    if (sent && request.scope === selectionKeyRef.current && activeOrderRef.current?.id === request.orderId) {
      closeLeaveRequest(); request.action();
    }
  };
  useEffect(() => {
    if (!leaveGuardRef) return;
    leaveGuardRef.current = guardOrderLeave;
    return () => { if (leaveGuardRef.current === guardOrderLeave) leaveGuardRef.current = null; };
  }, [leaveGuardRef, guardOrderLeave]);
  useEffect(() => { closeLeaveRequest(); }, [selectionKey]);
  const selectAdminOrderMode = next => guardOrderLeave(() => {
    if (!useAdminOrderModes || mutationQueueRef.current.pending || modeSwitchBusy) return;
    setActiveTab('pos');
    setBrowsingTables(next === 'table');
    setBrowsingCounterOrders(next !== 'table');
    setOpeningCounterOrderId(null);
    latestRequestIdRef.current += 1;
    loadInitialData({ includeMenu: false, showLoading: false });
    // Clicking the current mode must not clear its order or customer details.
    if (next === orderType) return;
    fetchVersionRef.current += 1;
    selectionKeyRef.current = next === 'table' ? `table:${selectedTable?.id || ''}` : next;
    orderTypeRef.current = next;
    activeOrderRef.current = null;
    setActiveOrder(null);
    setOrderLoading(false);
    setOrderReadError(null);
    setCustomerName(''); setCustomerPhone(''); setDeliveryAddress('');
    setDraftDeliveryFee(null);
    setOrderSearch(''); setKitchenNote(''); setConfirmedOrderId(null);
    setMobileTab('menu');
    setShowTableBrowser(false); setShowOrderPicker(false); setCustomerDetailsOpen(false);
    setOrderType(next);
  });

  useEffect(() => {
    if (returnToTablesToken > 0) selectAdminOrderMode('table');
  }, [returnToTablesToken]);

  const createCounterOrder = () => {
    if (!useAdminOrderModes || modeSwitchBusy || mutationQueueRef.current.pending) return;
    latestRequestIdRef.current += 1;
    activeOrderRef.current = null;
    setActiveOrder(null); setOrderLoading(false); setOrderReadError(null);
    setCustomerName(''); setCustomerPhone(''); setDeliveryAddress(''); setKitchenNote('');
    setDraftDeliveryFee(null);
    setConfirmedOrderId(null); setMobileTab('menu');
    setBrowsingCounterOrders(false); setCustomerDetailsOpen(true);
  };

  const openCounterOrder = async order => {
    if (!useAdminOrderModes || modeSwitchBusy || mutationQueueRef.current.pending) return;
    const scope = selectionKeyRef.current;
    const request = ++latestRequestIdRef.current;
    setOpeningCounterOrderId(order.id);
    try {
      const fresh = await api.get(`/orders/${order.id}`);
      if (request !== latestRequestIdRef.current || selectionKeyRef.current !== scope) return;
      if (!openCounterOrders([fresh], orderType).length) {
        showToast(label('Hisob allaqachon yopilgan. Ro‘yxat yangilandi.'), 'warning');
        loadInitialData(); return;
      }
      activeOrderRef.current = fresh;
      setDraftDeliveryFee(null);
      setActiveOrder(fresh); setOrderLoading(false); setOrderReadError(null);
      setCustomerName(fresh.customer_name || ''); setCustomerPhone(fresh.customer_phone || '');
      setDeliveryAddress(fresh.delivery_address || ''); setKitchenNote(fresh.kitchen_note || '');
      setConfirmedOrderId(null); setMobileTab('menu'); setBrowsingCounterOrders(false);
    } catch (error) {
      if (request === latestRequestIdRef.current) showToast(error.message, 'urgent');
    } finally {
      if (request === latestRequestIdRef.current) setOpeningCounterOrderId(null);
    }
  };

  // Back/Forward navigates the panel; it must never send, delete or pay for an order.
  const navigationDialog = menuCategoriesOpen ? 'menu-categories' : receiptModalOpen ? 'receipt' : checkoutModalOpen ? 'checkout'
    : weightModalItem ? 'weight' : sizeModalItem ? 'size' : transferModalOpen ? 'transfer'
    : kitchenNoteModalOpen ? 'note' : showTableBrowser ? 'tables'
    : showOrderPicker ? 'orders' : customerDetailsOpen ? 'customer' : null;
  usePanelHistory(!isPrivileged, {
    tab: activeTab, browsing: browsingTables,
    mobile: browsingTables ? 'menu' : mobileTab,
    table: browsingTables ? null : selectedTable?.id || null,
    dialog: navigationDialog,
    item: navigationDialog === 'weight' ? weightModalItem?.id : navigationDialog === 'size' ? sizeModalItem?.id : null,
  }, (state, current) => {
    if (isOrderBackToMenu(current, state)) return guardOrderLeave(() => setBrowsingTables(true));
    const restore = () => {
    if (state.table && selectedTable?.id !== state.table) {
      const table = tables.find(table => table.id === state.table);
      if (!table) { setBrowsingTables(true); return; }
      setSelectedTable(table);
    }
    setActiveTab(state.tab);
    setBrowsingTables(state.browsing);
    setMobileTab(state.mobile);
    setReceiptModalOpen(state.dialog === 'receipt');
    setCheckoutModalOpen(state.dialog === 'checkout');
    setTransferModalOpen(state.dialog === 'transfer');
    setKitchenNoteModalOpen(state.dialog === 'note');
    setShowTableBrowser(state.dialog === 'tables');
    setShowOrderPicker(state.dialog === 'orders');
    setCustomerDetailsOpen(state.dialog === 'customer');
    setMenuCategoriesOpen(state.dialog === 'menu-categories');
    setWeightModalItem(state.dialog === 'weight' ? activeOrder?.items?.find(item => item.id === state.item) || null : null);
    const restored = state.dialog === 'size' && activeOrder?.items?.find(item => item.id === state.item);
    setSizeModalItem(restored ? { ...restored, orderId: activeOrder.id, version: activeOrder.version } : null);
    };
    if (!browsingTablesRef.current && (state.browsing || state.tab !== activeTab || (state.table && state.table !== selectedTable?.id))) return guardOrderLeave(restore);
    restore();
    return true;
  }, () => !weightSaveLock.current && !savingSize && !savingFee && !sendingToKitchen && !transferLoading && !mutationQueueRef.current.pending);

  // Load active order for selected table (accepts table object or table id)
  const fetchTableActiveOrder = async (tblOrId) => {
    if (user?.role === 'waiter' && browsingTablesRef.current) return;
    const tableIdToFetch = typeof tblOrId === 'object' ? tblOrId?.id : tblOrId;
    if (!tableIdToFetch) return;
    if (selectionKeyRef.current !== `table:${tableIdToFetch}`) return;
    if (mutationQueueRef.current?.has(`table:${tableIdToFetch}`)) return;
    const version = ++fetchVersionRef.current;
    const mutationVersion = latestRequestIdRef.current;
    const hasCachedOrder = activeOrderRef.current?.table_id === tableIdToFetch;
    if (!hasCachedOrder) setOrderLoading(true);
    try {
      const activeOrders = await api.get(`/orders/table/${tableIdToFetch}/active`);
      if (mutationQueueRef.current?.has(`table:${tableIdToFetch}`) || version !== fetchVersionRef.current || mutationVersion !== latestRequestIdRef.current || selectionKeyRef.current !== `table:${tableIdToFetch}`) return;
      setOrderReadError(null);
      const orders = [...(activeOrders || [])].sort((a, b) => a.id - b.id);
      setTableOrders(orders);
      if (newOrderModeRef.current) return; // keep the empty «Новый заказ» screen
      if (orders.length > 0) {
        const ord = orders.find(value => value.id === chosenOrderIdRef.current) || orders[0];
        chosenOrderIdRef.current = ord.id;
        setActiveOrder(ord);
        setKitchenNote(ord.kitchen_note || '');
      } else {
        setActiveOrder(null);
        setKitchenNote('');
      }
    } catch (err) {
      console.error('Fetch table order error:', err);
      if (version === fetchVersionRef.current && selectionKeyRef.current === `table:${tableIdToFetch}`) setOrderReadError(err.message);
    } finally {
      if (version === fetchVersionRef.current) setOrderLoading(false);
    }
  };

  useEffect(() => {
    if (selectedTable && orderType === 'table') {
      if (openedTableSnapshotRef.current === selectedTable.id) {
        openedTableSnapshotRef.current = null;
        return;
      }
      if (activeOrderRef.current?.table_id !== selectedTable.id) setActiveOrder(null);
      fetchTableActiveOrder(selectedTable);
    }
  }, [selectedTable?.id, orderType]);

  const selectedTableRef = useRef(selectedTable);
  useEffect(() => {
    selectedTableRef.current = browsingTables ? null : selectedTable;
  }, [selectedTable, browsingTables]);

  // 4. Qayta yuklash: 'restaron:ws-open', 'visibilitychange' (ko'rinadigan) va 'online' hodisalarida
  // Zaxira sifatida sahifa ko'rinib turganda har 30 soniyada tables ro'yxatini yangilash
  useEffect(() => {
    const handleReload = () => {
      loadInitialData({ includeMenu: true, showLoading: false });
      if (selectedTableRef.current) {
        fetchTableActiveOrder(selectedTableRef.current);
      }
    };

    const handleWsOpen = () => {
      handleReload();
    };

    const handleVisibilityChange = () => {
      if (document.visibilityState === 'visible') {
        handleReload();
      }
    };

    const handleOnline = () => {
      handleReload();
    };

    window.addEventListener('restaron:ws-open', handleWsOpen);
    document.addEventListener('visibilitychange', handleVisibilityChange);
    window.addEventListener('online', handleOnline);

    const pollInterval = setInterval(() => {
      if (document.visibilityState === 'visible') {
        loadInitialData({ includeMenu: false, showLoading: false });
        // Kitchen confirmation supplies the saved cart. A periodic read while
        // it is in flight can only compete for the connection or return old items.
        if (selectedTableRef.current && !pendingKitchenRef.current.has(activeOrderRef.current?.id)) {
          fetchTableActiveOrder(selectedTableRef.current);
        }
      }
    }, 30000);

    return () => {
      window.removeEventListener('restaron:ws-open', handleWsOpen);
      document.removeEventListener('visibilitychange', handleVisibilityChange);
      window.removeEventListener('online', handleOnline);
      clearInterval(pollInterval);
    };
  }, [restaurantId]);

  // Stollar ro'yxati yangilanganda tanlangan stolning holatini ham
  // yangilab turamiz (boshqa qurilmada stol yopilgan bo'lishi mumkin).
  useEffect(() => {
    if (!selectedTable) return;
    const fresh = tables.find((t) => t.id === selectedTable.id);
    if (fresh && fresh.status !== selectedTable.status) {
      setSelectedTable(fresh);
    }
  }, [tables]);

  useEffect(() => {
    if (user?.role !== 'waiter' || browsingTables || orderType !== 'table' || !selectedTable?.id) return;
    const tableId = selectedTable.id;
    const renew = () => {
      if (document.visibilityState !== 'visible' || activeOrderRef.current?.id) return;
      api.post(`/tables/${tableId}/claim`, {}).catch(error => {
        if (error.status === 409 && !mutationQueueRef.current.pending) {
          setBrowsingTables(true); showToast(error.message, 'warning'); loadInitialData();
        }
      });
    };
    const timer = setInterval(renew, 45000);
    return () => {
      clearInterval(timer);
      const order = activeOrderRef.current;
      // Open accounts retain their owner until checkout/transfer. Only an
      // empty-table claim needs releasing when the waiter returns to the list.
      if (order?.id && order.table_id === tableId && !order.is_paid && order.status !== 'cancelled') return;
      // The server retains ownership if a queued order was committed meanwhile.
      api.post(`/tables/${tableId}/release-claim`, {}).then(fresh => {
        setTables(previous => previous.map(table => table.id === tableId ? {...table,...fresh} : table));
      }).catch(() => {});
    };
  }, [selectedTable?.id, browsingTables, orderType, user?.id]);

  // Apply order and table events directly to the visible screen.
  useEffect(() => {
    if (!addEventListener) return;
    const unsub = addEventListener('*', (event) => {
      const eventTableId = event.table_id ?? event.order?.table_id;
      if (['order_updated', 'new_order', 'order_paid', 'order_cancelled', 'table_status_updated'].includes(event.type)
          && mutationQueueRef.current?.has(selectionKeyRef.current)
          && (eventTableId === selectedTable?.id || event.order?.id === activeOrderRef.current?.id)) return;
      if (event.type === 'table_assignment_changed') {
        // Every waiter may stay at any table; an assignment only changes whose table it is.
        setTables(previous => previous.map(table => table.id === eventTableId ? {
          ...table, assigned_waiter_id: event.assigned_waiter_id,
          assigned_waiter_name: event.assigned_waiter_name, assignment_expires_at: event.assignment_expires_at ?? null,
        } : table));
      } else if (event.type === 'call_waiter') {
        if (user?.role === 'cashier') return;
        if (soundEnabled && playChime) playChime('urgent');
      } else if (event.type === 'order_ready') {
        if (soundEnabled && playChime) playChime('success');
      } else if (event.type === 'order_delivered') {
        setReadyOrders((prev) => prev.filter((o) => o.id !== event.order_id));
      } else if (event.type === 'table_status_updated') {
        const nextStatus = event.new_status || event.status;
        setTables((prev) =>
          prev.map((t) =>
            t.id === eventTableId
              ? {
                  ...t,
                  status: nextStatus || t.status,
                  is_occupied: event.is_occupied !== undefined ? event.is_occupied : (nextStatus === 'occupied'),
                }
              : t
          )
        );
        if (orderType === 'table' && selectedTable && eventTableId === selectedTable.id) {
          setSelectedTable((prev) =>
            prev
              ? {
                  ...prev,
                  status: nextStatus || prev.status,
                  is_occupied: event.is_occupied !== undefined ? event.is_occupied : (nextStatus === 'occupied'),
                }
              : null
          );
          if (nextStatus === 'available') {
            setActiveOrder(null);
          }
        }
      } else if (event.type === 'order_paid' || event.type === 'order_cancelled') {
        // 2. Stol faqat order_paid, order_cancelled yoki table_status_updated (status=available) kelganda bo'shasin
        const closedId = event.order_id ?? event.order?.id;
        setOrders((prev) => prev.filter((o) => o.id !== closedId));
        if (orderType === 'table' && selectedTable && eventTableId === selectedTable.id) {
          fetchTableActiveOrder(eventTableId);
        } else if (activeOrderRef.current?.id === closedId) {
          setActiveOrder(null);
        }
      } else if (event.type === 'order_updated' || event.type === 'new_order') {
        // 2. 'bekor qilingan' deb faqat event.order?.status === 'cancelled' bo'lganda hisobla
        const isCancelled = event.order?.status === 'cancelled';
        if (event.order) {
          setOrders((prev) => {
            if (isCancelled || event.order.is_paid) return prev.filter((o) => o.id !== event.order.id);
            const existing = prev.find((o) => o.id === event.order.id);
            const updated = latestOrder(existing, event.order);
            return existing ? prev.map((o) => o.id === updated.id ? updated : o) : [...prev, updated];
          });
        }
        // usePosData applies committed totals/versions directly to table cards.
        if (orderType === 'table' && selectedTable && eventTableId === selectedTable.id) {
          if (event.order) {
            if (isCancelled) {
              setActiveOrder(null);
            } else {
              if ((activeOrderRef.current && activeOrderRef.current.id !== event.order.id) || newOrderModeRef.current
                  || (!activeOrderRef.current && chosenOrderIdRef.current && chosenOrderIdRef.current !== event.order.id)) {
                fetchTableActiveOrder(eventTableId);
              } else {
                setActiveOrder((prev) => latestOrder(prev, event.order));
              }
            }
          } else {
            // event.order yo'q bo'lsa stolni BO'SH qilma: band qoldir va tanlangan stol uchun fetchTableActiveOrder(eventTableId) bilan yangila
            fetchTableActiveOrder(eventTableId);
          }
        } else if (event.order && activeOrderRef.current?.id === event.order.id) {
          setActiveOrder((prev) => isCancelled ? null : latestOrder(prev, event.order));
        }
      } else if (event.type === 'precheck_changed') {
        applyPrecheck(event.order_id, eventTableId, !!event.precheck_locked, event.precheck_at ?? null);
      } else if (event.type === 'stop_list_updated') {
        // 5. stop_list_updated hodisasini tingla va menyudagi taom mavjudligini yangila (CustomerMenu.jsx shaklida)
        if (event.item_id) {
          setCategories((prevCats) =>
            prevCats.map((cat) => ({
              ...cat,
              items: (cat.items || []).map((item) =>
                item.id === event.item_id
                  ? { ...item, is_stop_list: event.is_stop_list, is_available: event.is_available }
                  : item
              ),
            }))
          );
        }
      }
    });
    return () => unsub();
  }, [addEventListener, selectedTable, orderType, soundEnabled, playChime, restaurantId]);

  // Tortiladigan taom qo'shilsa — og'irlik oynasini darhol ochamiz.
  // Ofitsiant baliqni tarozida tortib, aniq og'irligini kiritadi.
  const openWeightModalIfNeeded = (order, menuItemId) => {
    const line = (order?.items || [])
      .filter(
        (i) =>
          i.menu_item_id === menuItemId &&
          i.is_weighted &&
          !i.weight &&
          (i.manual_price === null || i.manual_price === undefined)
      )
      .pop();
    if (line) {
      setWeightModalItem(line);
      setWeightEditedField('price');
      setWeightValue('');
      setPriceValue('');
    }
  };

  // Tortiladigan taomning narxi kiritilganmi?
  // Summa yozilgan bo'lsa yetarli — kg kiritish SHART EMAS.
  const isPriced = (it) =>
    (it.manual_price !== null && it.manual_price !== undefined) || it.weight > 0;

  // O6: a printed «Пречек» locks the bill; only admin or cashier cancel it (logged on the server).
  const precheckBlocked = () => {
    if (!activeOrderRef.current?.precheck_locked) return false;
    showToast(label('Пречек chiqarilgan — hisob qulflangan. Admin yoki kassir пречекни bekor qilsin.'), 'warning');
    return true;
  };
  const applyPrecheck = (orderId, tableId, locked, at) => {
    const patch = value => value && value.id === orderId ? { ...value, precheck_locked: locked, precheck_at: at } : value;
    activeOrderRef.current = patch(activeOrderRef.current);
    setActiveOrder(patch);
    setOrders(previous => previous.map(patch));
    if (tableId) setTables(previous => previous.map(table => table.id === tableId ? { ...table, precheck_locked: locked, precheck_at: at } : table));
  };
  const [cancellingPrecheck, setCancellingPrecheck] = useState(false);
  const cancelPrecheck = async () => {
    const order = activeOrderRef.current;
    if (!order || !isPrivileged || cancellingPrecheck) return;
    if (!(await appConfirm(label('Пречекни bekor qilasizmi? Hisobni yana o‘zgartirish mumkin bo‘ladi.'), { danger: true }))) return;
    if (activeOrderRef.current?.id !== order.id) return;
    setCancellingPrecheck(true);
    try {
      await api.post(`/orders/${order.id}/precheck/cancel`, {});
      applyPrecheck(order.id, order.table_id, false, null);
      showToast(label('Пречек bekor qilindi'), 'success');
    } catch (err) {
      showToast(err.message || label('Xatolik'), 'urgent');
    } finally {
      setCancellingPrecheck(false);
    }
  };

  // One recoverable queue owns create/add/delta, including rapid first taps.
  // `takeaway` given: keep that mark (e.g. «+» on a line); otherwise the menu's «С собой» switch decides.
  // O10: `note` is the dish comment; a dish with another comment becomes its own line (the kitchen sees it).
  const handleAddItem = (menuItem, quantity = 1, takeaway = null, guest = null, note = null) => {
    if (orderLoading || orderReadError || mutationQueueRef.current.error || sendingToKitchen || feeSaveLock.current) return;
    if (precheckBlocked()) return;
    if (menuItem.is_stop_list || menuItem.is_available === false) {
      showToast(ui("\"{0}\" hozirda stop-listda (tugagan)", menuItem.name), 'warning'); return;
    }
    if (!selectedTable && orderType === 'table') { showToast('Iltimos, avval stolni tanlang', 'warning'); return; }
    const isTakeaway = takeaway ?? takeawayMode;
    const guestNumber = guest ?? activeGuest;
    const specialNote = normalizeDishNote(note);
    const existing = activeOrderRef.current?.items?.find(item => item.menu_item_id === menuItem.id && item.added_by_user_id === user.id && !item.is_weighted && sameLineKind(item, { isTakeaway, guestNumber, note: specialNote }));
    if ((existing?.quantity || 0) + quantity > 500) { showToast('Taom miqdori 500 dan oshishi mumkin emas', 'warning'); return; }
    const context = { restaurant_id: restaurantId, order_type: orderType === 'table' ? 'dine_in' : orderType };
    if (orderType === 'table') {
      context.table_id = selectedTable.id; context.hall_name = selectedTable.room || 'Zal';
      if (newOrderModeRef.current && !activeOrderRef.current) context.new_order = true;
    }
    else {
      context.customer_name = customerName.trim() || (orderType === 'takeaway' ? 'Olib ketish mijoz' : 'Dastavka mijoz');
      context.customer_phone = customerPhone.trim() || null;
      if (orderType === 'delivery') context.delivery_address = deliveryAddress.trim() || 'Manzil';
      if (orderType === 'delivery' && draftDeliveryFee) context.delivery_fee = draftDeliveryFee;
    }
    queueIntent({ kind: 'add', menu: menuItem, quantity, context, isTakeaway, guestNumber, note: specialNote });
  };

  // Opens the reason picker; `run(reason)` repeats the cut with { reason_id, reason_comment }.
  // The admin is not asked (owner, 2026-12-06); for everyone else the reason and the comment are optional.
  const requestCancelReason = (item, cutQuantity, run) => {
    if (user?.role === 'admin' || user?.role === 'developer') { run({}); return; }
    const quantity = Number(item.quantity) || 0;
    const amount = quantity ? Math.round((Number(item.total_price) || 0) * Math.min(cutQuantity, quantity) / quantity) : 0;
    setCancelRequest({ item, cutQuantity, amount, run });
    loadCancelReasons();
  };
  const confirmCancelReason = reason => {
    const request = cancelRequest;
    setCancelRequest(null);
    request?.run(reason);
  };
  const closeCancelReason = () => setCancelRequest(null);

  const handleQtyChange = (item, delta, unsentOnly = false, reason = null) => {
    const current = activeOrderRef.current?.items?.find(line => line.id === item.id);
    if (!current || mutationQueueRef.current.error || sendingToKitchen || feeSaveLock.current) return;
    if (precheckBlocked()) return;
    if (delta < 0 && !canDecreaseOrderItem(user, current)) {
      showToast('Oshxonaga yuborilgan taomni ofitsiant yoki admin kamaytiradi.', 'warning'); return;
    }
    if (current.quantity + delta > 500) { showToast('Taom miqdori 500 dan oshishi mumkin emas', 'warning'); return; }
    if (unsentOnly && roundPortion(current.quantity + delta) < kitchenSentQuantity(current)) return;
    if (delta > 0 && !current.is_weighted && current.added_by_user_id !== user.id && !current.special_note && !current.portion_size && current.manual_price == null) {
      const menu = allItems.find(entry => entry.id === current.menu_item_id);
      if (menu) { handleAddItem(menu, delta, !!current.is_takeaway, current.guest_number || 1); return; }
    }
    const cancelledSent = delta < 0 && roundPortion(current.quantity + delta) < kitchenSentQuantity(current);
    if (cancelledSent && !reason) {
      requestCancelReason(current, roundPortion(kitchenSentQuantity(current) - Math.max(0, current.quantity + delta)),
        chosen => handleQtyChange(item, delta, unsentOnly, chosen));
      return;
    }
    if (delta < 0) dishRemovalVisualRef.current?.hold(current.id);
    queueIntent({ kind: 'delta', cancelledSent, dishName: getDishName(allItems.find(entry => entry.id === current.menu_item_id) || { name: current.menu_item_name }), isTakeaway: !!current.is_takeaway, guestNumber: current.guest_number || 1, note: current.special_note || null, itemId: current.id, menuId: current.menu_item_id, delta, unsentOnly, reason: cancelledSent ? reason : null });
  };

  // Delete item from order — Darhol ekrandan olib tashlaydi
  const handleDeleteItem = async (itemId, reason = null) => {
    if (!activeOrder || sendingToKitchen || mutationQueueRef.current.pending || feeSaveLock.current) return;
    if (precheckBlocked()) return;
    const item = activeOrder.items?.find(line => line.id === itemId);
    if (!item || !canDeleteOrderItem(user, item)) {
      showToast('Oshxonaga yuborilgan taomni ofitsiant yoki admin o‘chiradi.', 'warning'); return;
    }
    if (kitchenSentQuantity(item) > 0 && !reason) {
      requestCancelReason(item, kitchenSentQuantity(item), chosen => handleDeleteItem(itemId, chosen));
      return;
    }
    const reasonQuery = reason ? `?${new URLSearchParams(Object.entries(reason).filter(([, value]) => value != null && value !== ''))}` : '';
    const orderId = activeOrder.id;
    const scope = selectionKey;

    dishRemovalVisualRef.current?.hold(itemId);
    // Update totals immediately; the visual copy stays until the server confirms.
    setActiveOrder((prev) => {
      if (!prev) return null;
      const filtered = (prev.items || []).filter((i) => i.id !== itemId);
      if (filtered.length === 0) {
        return null; // Savatda taom qolmasa butunlay yopamiz
      }
      const sub = filtered.reduce((acc, it) => acc + (it.total_price || 0), 0);
      return {
        ...prev,
        items: filtered,
        ...previewOrderTotals(prev, sub, filtered),
      };
    });

    try {
      const reqId = ++latestRequestIdRef.current;
      orderQueueRef.current = orderQueueRef.current
        .catch(() => {})
        .then(async () => {
          const updated = await api.delete(`/orders/${orderId}/items/${itemId}${reasonQuery}`);
          if (reqId === latestRequestIdRef.current && updated) {
            if (updated.status === 'cancelled' || !updated.items || updated.items.length === 0) {
              setActiveOrder(null);
            } else {
              const cleanItems = (updated.items || []).filter((i) => i.id !== itemId);
              if (cleanItems.length === 0) {
                setActiveOrder(null);
              } else {
                setActiveOrder({
                  ...updated,
                  items: cleanItems,
                });
              }
            }
          }
          return updated;
        });
      const saved = await orderQueueRef.current;
      syncSavedOrder(saved);
      if (selectionKeyRef.current === scope) {
        dishRemovalVisualRef.current?.confirm(item.id);
        setDishChange({ scope, itemId: item.id, name: getDishName(allItems.find(entry => entry.id === item.menu_item_id) || { name: item.menu_item_name }), quantity: item.quantity });
      }
      if (selectionKeyRef.current === scope && kitchenSentQuantity(item) > 0) {
        setKitchenEditNotice({ scope, message: 'Taom bekor qilindi. Oshxonaga og‘zaki xabar bering.' });
      }
    } catch (err) {
      if (selectionKeyRef.current === scope) dishRemovalVisualRef.current?.releasePending();
      const errMsg = err?.message || "Taomni o'chirishda xatolik yuz berdi";
      if (typeof errMsg === 'string' && errMsg.toLowerCase().includes('topilmadi')) {
        return;
      }
      console.warn("Taomni o'chirishda xatolik:", err);
      showToast(errMsg, 'urgent');
      if (selectedTable) fetchTableActiveOrder(selectedTable);
    }
  };

  // Tortiladigan taom narxini saqlash.
  // Only the last edited field is sent; the backend derives its counterpart.
  const handleSaveWeight = async () => {
    if (!activeOrder || !weightModalItem || weightSaveLock.current) return;
    let body;
    try { body = weightedUpdatePayload(weightModalItem, weightEditedField, priceValue, weightValue); }
    catch (error) { showToast(error.message, 'warning'); return; }
    weightSaveLock.current = true;
    setSavingWeight(true);
    const scope = selectionKey;
    try {
      await orderQueueRef.current;
      const updated = await api.patch(
        `/orders/${activeOrder.id}/items/${weightModalItem.id}/weight`,
        body
      );
      if (selectionKeyRef.current === scope) setActiveOrder(updated);
      setWeightModalItem(null);
      setWeightValue('');
      setPriceValue('');
    } catch (err) {
      showToast(err.message || 'Narxni saqlashda xatolik', 'urgent');
    } finally {
      weightSaveLock.current = false;
      setSavingWeight(false);
    }
  };

  // O5: mark one line «С собой» (or back) — only before the kitchen has it.
  const toggleItemTakeaway = async item => {
    if (!activeOrder || String(item.id).startsWith('pending:') || mutationQueueRef.current.pending || sendingToKitchen) return;
    if (precheckBlocked()) return;
    if (kitchenSentQuantity(item) > 0) {
      showToast(label('Taom oshxonaga yuborilgan. «С собой» uchun yangi taom qo‘shing.'), 'warning'); return;
    }
    const orderId = activeOrder.id;
    const scope = selectionKey;
    try {
      await orderQueueRef.current;
      const updated = await api.patch(`/orders/${orderId}/items/${item.id}/takeaway`, { is_takeaway: !item.is_takeaway });
      if (selectionKeyRef.current === scope && activeOrderRef.current?.id === orderId) {
        const next = latestOrder(activeOrderRef.current, updated);
        activeOrderRef.current = next;
        setActiveOrder(next);
      }
    } catch (err) {
      showToast(err.message || label('Xatolik'), 'urgent');
    }
  };

  // O7: «+ Гость» adds a guest tab (saved on the order once it exists); new dishes go to that guest.
  const guestCount = Math.max(activeOrder?.guest_count || 1, draftGuestCount, activeGuest);
  const pickGuest = tab => {
    setGuestTab(tab);
    if (typeof tab === 'number') setActiveGuest(tab);
  };
  const addGuest = async () => {
    if (precheckBlocked() || mutationQueueRef.current.pending || sendingToKitchen) return;
    const next = guestCount + 1;
    if (next > 50) return;
    const order = activeOrderRef.current;
    if (order?.id && !String(order.id).startsWith('pending')) {
      const scope = selectionKey;
      try {
        const updated = await api.patch(`/orders/${order.id}/guests`, { guest_count: next });
        if (selectionKeyRef.current !== scope) return;
        const merged = latestOrder(activeOrderRef.current, updated);
        activeOrderRef.current = merged; setActiveOrder(merged);
      } catch (err) { showToast(err.message || label('Xatolik'), 'urgent'); return; }
    }
    setDraftGuestCount(next); pickGuest(next);
  };
  // AliPos «Разделение блюд» — admin / cashier move a whole line to another guest.
  const moveItemGuest = async (item, guestNumber) => {
    if (!isPrivileged || !activeOrder || precheckBlocked() || mutationQueueRef.current.pending || String(item.id).startsWith('pending:')) return;
    const scope = selectionKey;
    try {
      const updated = await api.patch(`/orders/${activeOrder.id}/items/${item.id}/guest`, { guest_number: guestNumber });
      if (selectionKeyRef.current !== scope) return;
      const merged = latestOrder(activeOrderRef.current, updated);
      activeOrderRef.current = merged; setActiveOrder(merged);
    } catch (err) { showToast(err.message || label('Xatolik'), 'urgent'); }
  };

  // O11 «Количество гостей»: set the number of guests at once (1–50). The server refuses to drop a guest who has dishes.
  const setGuestCount = async count => {
    const next = Math.trunc(Number(count));
    if (!(next >= 1 && next <= 50) || precheckBlocked() || mutationQueueRef.current.pending || sendingToKitchen) return false;
    const order = activeOrderRef.current;
    if (order?.id && !String(order.id).startsWith('pending')) {
      const scope = selectionKey;
      try {
        const updated = await api.patch(`/orders/${order.id}/guests`, { guest_count: next });
        if (selectionKeyRef.current !== scope) return false;
        const merged = latestOrder(activeOrderRef.current, updated);
        activeOrderRef.current = merged; setActiveOrder(merged);
      } catch (err) { showToast(err.message || label('Xatolik'), 'urgent'); return false; }
    }
    setDraftGuestCount(next);
    if (activeGuest > next) setActiveGuest(next);
    if (typeof guestTab === 'number' && guestTab > next) setGuestTab('all');
    return true;
  };

  // O11: change the comment of a dish the kitchen does not have yet (empty text removes it).
  const editItemNote = async (item, text) => {
    if (!activeOrder || String(item.id).startsWith('pending:') || mutationQueueRef.current.pending || sendingToKitchen) return false;
    if (precheckBlocked()) return false;
    if (kitchenSentQuantity(item) > 0) {
      showToast(label('Taom oshxonaga yuborilgan. Izohni o‘zgartirish uchun yangi taom qo‘shing.'), 'warning'); return false;
    }
    const note = normalizeDishNote(text);
    if ((item.special_note || null) === note) return true;
    const orderId = activeOrder.id;
    const scope = selectionKey;
    try {
      await orderQueueRef.current;
      const updated = await api.patch(`/orders/${orderId}/items/${item.id}/note`, { special_note: note });
      if (selectionKeyRef.current === scope && activeOrderRef.current?.id === orderId) {
        const next = latestOrder(activeOrderRef.current, updated);
        activeOrderRef.current = next; setActiveOrder(next);
      }
      return true;
    } catch (err) {
      showToast(err.message || label('Xatolik'), 'urgent');
      return false;
    }
  };

  // O11 «Отменить заказ» (admin / cashier): the whole bill, with a reason from the admin's list.
  // `order` is the open bill or a table card ({ id: table.active_order_id, table_id }); reasons: cancelReasons.
  const [cancellingOrderId, setCancellingOrderId] = useState(null);
  const cancelOrder = async (order, reason) => {
    if (!isPrivileged || !order?.id || String(order.id).startsWith('pending') || cancellingOrderId || !reason?.reason_id) return false;
    if (mutationQueueRef.current.pending || sendingToKitchen || feeSaveLock.current) return false;
    setCancellingOrderId(order.id);
    try {
      await orderQueueRef.current;
      await api.patch(`/orders/${order.id}/status`, { status: 'cancelled', reason_id: reason.reason_id, note: reason.reason_comment || null });
      if (chosenOrderIdRef.current === order.id) chosenOrderIdRef.current = null;
      if (activeOrderRef.current?.id === order.id) { activeOrderRef.current = null; setActiveOrder(null); }
      setTableOrders(previous => previous.filter(value => value.id !== order.id));
      if (selectedTableRef.current && selectedTableRef.current.id === order.table_id) fetchTableActiveOrder(selectedTableRef.current);
      loadInitialData();
      showToast(label('Buyurtma bekor qilindi'), 'success');
      return true;
    } catch (err) {
      showToast(err.message || label('Xatolik'), 'urgent');
      if (err.status === 409) loadInitialData();
      return false;
    } finally { setCancellingOrderId(null); }
  };
  const cancelTableOrder = (table, reason) => {
    if (!table?.active_order_id) {
      showToast(label('Stolda bir nechta buyurtma bor. Stolni ochib, buyurtmani tanlang.'), 'warning'); return Promise.resolve(false);
    }
    return cancelOrder({ id: table.active_order_id, table_id: table.id }, reason);
  };

  // O11 «Сменить официанта» (admin / cashier): the table and every open bill on it go to another waiter (or nobody).
  const [assignmentWaiters, setAssignmentWaiters] = useState([]);
  const [changingWaiter, setChangingWaiter] = useState(false);
  const loadAssignmentWaiters = async () => {
    if (!isPrivileged) return [];
    try {
      const list = await api.get(`/tables/waiters?restaurant_id=${restaurantId}`);
      const waiters = Array.isArray(list) ? list : [];
      setAssignmentWaiters(waiters);
      return waiters;
    } catch (err) { showToast(err.message || label('Xatolik'), 'urgent'); return []; }
  };
  const changeTableWaiter = async (waiterId, table = selectedTableRef.current) => {
    if (!isPrivileged || !table?.id || changingWaiter || mutationQueueRef.current.pending || sendingToKitchen) return false;
    setChangingWaiter(true);
    try {
      await orderQueueRef.current;
      const fresh = await api.post(`/tables/${table.id}/assignment`, { waiter_id: waiterId ?? null });
      setTables(previous => previous.map(value => value.id === table.id ? { ...value, ...fresh } : value));
      if (selectedTableRef.current?.id === table.id) {
        setSelectedTable(previous => previous && previous.id === table.id ? { ...previous, ...fresh } : previous);
        fetchTableActiveOrder(selectedTableRef.current);
      }
      showToast(label('Mas’ul ofitsiant yangilandi.'), 'success');
      return true;
    } catch (err) {
      showToast(err.message || label('Xatolik'), 'urgent');
      return false;
    } finally { setChangingWaiter(false); }
  };

  // O8 actions. Switching is refused while this screen still saves dishes.
  const busyForOrders = () => mutationQueueRef.current.pending || sendingToKitchen;
  const selectTableOrder = id => {
    if (busyForOrders()) return;
    const order = tableOrders.find(value => value.id === id);
    if (!order) return;
    chosenOrderIdRef.current = id; newOrderModeRef.current = false; setNewOrderMode(false);
    setGuestTab('all'); setActiveGuest(1); setDraftGuestCount(1);
    activeOrderRef.current = order; setActiveOrder(order); setKitchenNote(order.kitchen_note || '');
    fetchTableActiveOrder(selectedTable);
  };
  const startNewTableOrder = () => {
    if (busyForOrders() || orderType !== 'table' || !selectedTable) return;
    newOrderModeRef.current = true; setNewOrderMode(true); chosenOrderIdRef.current = null;
    setGuestTab('all'); setActiveGuest(1); setDraftGuestCount(1);
    activeOrderRef.current = null; setActiveOrder(null); setKitchenNote('');
  };
  const afterOrderSplit = (result, keepTable = true) => {
    const next = keepTable && result.new_order?.table_id === selectedTable?.id ? result.new_order : result.order;
    chosenOrderIdRef.current = next?.id ?? null;
    setGuestTab('all'); setActiveGuest(1); setDraftGuestCount(1);
    if (next) { activeOrderRef.current = next; setActiveOrder(next); }
    fetchTableActiveOrder(selectedTable); loadInitialData();
  };
  // «Разделить заказ по гостям» — admin / cashier.
  const splitGuestToNewOrder = async guestNumber => {
    if (!isPrivileged || !activeOrder || busyForOrders() || precheckBlocked()) return;
    try {
      const result = await api.post(`/orders/${activeOrder.id}/split-guests`, { guest_numbers: [guestNumber] });
      showToast(ui('Mehmon {0} alohida buyurtma bo‘ldi', guestNumber), 'success');
      afterOrderSplit(result);
    } catch (err) { showToast(err.message || label('Xatolik'), 'urgent'); }
  };
  // «Перенести гостя на другой стол» (guestNumber) or «Перенести на другой стол» (whole order).
  const moveOrderToTable = async (tableId, guestNumber = null) => {
    if (!activeOrder || busyForOrders() || precheckBlocked()) return;
    try {
      const result = await api.post(`/orders/${activeOrder.id}/move-table`,
        guestNumber ? { table_id: tableId, guest_numbers: [guestNumber] } : { table_id: tableId });
      showToast(label('Ko‘chirildi'), 'success');
      if (guestNumber) afterOrderSplit({ order: result.order }, false);
      else {
        chosenOrderIdRef.current = null; activeOrderRef.current = null; setActiveOrder(null);
        fetchTableActiveOrder(selectedTable); loadInitialData();
      }
    } catch (err) { showToast(err.message || label('Xatolik'), 'urgent'); }
  };

  // O12 «Скидка и действия» (admin / cashier). The payment window still shows and may change the discount.
  const [savingMoney, setSavingMoney] = useState(false);
  const moneyAction = async (request, done) => {
    const order = activeOrderRef.current;
    if (!isPrivileged || !order?.id || String(order.id).startsWith('pending') || savingMoney || busyForOrders() || feeSaveLock.current) return false;
    const scope = selectionKey;
    setSavingMoney(true);
    try {
      await orderQueueRef.current;
      const result = await request(order);
      if (selectionKeyRef.current === scope) done(result);
      return true;
    } catch (err) {
      showToast(err.message || label('Xatolik'), 'urgent');
      if (err.status === 409) fetchTableActiveOrder(selectedTableRef.current);
      return false;
    } finally { setSavingMoney(false); }
  };
  const applyMoneyOrder = updated => {
    const merged = latestOrder(activeOrderRef.current, updated);
    activeOrderRef.current = merged; setActiveOrder(merged);
  };
  // «Скидка»: { percent } follows the dishes; { amount } is fixed; 0 removes it. Refused after the «пречек».
  const setOrderDiscount = discount => {
    if (precheckBlocked()) return Promise.resolve(false);
    const body = discount?.percent != null ? { percent: Number(discount.percent) } : { amount: Number(discount?.amount) || 0 };
    return moneyAction(order => api.put(`/orders/${order.id}/discount`, body), updated => {
      applyMoneyOrder(updated);
      showToast(label(updated.discount ? 'Chegirma saqlandi' : 'Chegirma olib tashlandi'), 'success');
    });
  };
  // «Добавить предоплату»: the new total advance (cash) on this table; 0 gives it back. Paid off at checkout.
  const setOrderPrepayment = amount => moneyAction(
    order => api.put(`/orders/${order.id}/prepayment`, { amount: Math.max(0, Number(amount) || 0) }, { idempotent: true }),
    updated => {
      applyMoneyOrder(updated);
      setTables(previous => previous.map(table => table.id === updated.table_id ? { ...table, deposit_amount: updated.advance_amount } : table));
      showToast(label('Oldindan to‘lov saqlandi'), 'success');
    });
  // «Разделить столы»: the last merged table gets its guests back as its own bill.
  const unmergeTables = () => {
    if (precheckBlocked()) return Promise.resolve(false);
    return moneyAction(order => api.post(`/orders/${order.id}/unmerge`, {}), result => {
      showToast(label('Stollar ajratildi'), 'success');
      afterOrderSplit(result);
    });
  };

  const openPortion = item => {
    if (!activeOrder || mutationQueueRef.current.pending || sendingToKitchen) return;
    if (precheckBlocked()) return;
    setSizeModalItem({ ...item, orderId: activeOrder.id, version: activeOrder.version });
  };

  const handleSavePortion = async ({ quantity, amount }, reason = null) => {
    if (!sizeModalItem || portionSaveLock.current) return;
    const { orderId, id, version } = sizeModalItem;
    if (quantity < kitchenSentQuantity(sizeModalItem) && !reason) {
      requestCancelReason(sizeModalItem, roundPortion(kitchenSentQuantity(sizeModalItem) - quantity),
        chosen => handleSavePortion({ quantity, amount }, chosen));
      return;
    }
    const scope = selectionKey;
    portionSaveLock.current = true;
    if (quantity < sizeModalItem.quantity) dishRemovalVisualRef.current?.hold(id);
    setSavingSize(true);
    try {
      await orderQueueRef.current;
      const updated = await api.patch(`/orders/${orderId}/items/${id}/quantity`, {
        quantity, expected_version: version, expected_amount: amount, ...(reason || {}),
      });
      syncSavedOrder(updated);
      if (selectionKeyRef.current === scope && activeOrderRef.current?.id === orderId) {
        const next = latestOrder(activeOrderRef.current, updated);
        activeOrderRef.current = next;
        setActiveOrder(next);
        if (quantity < sizeModalItem.quantity) {
          dishRemovalVisualRef.current?.confirm(sizeModalItem.id);
          setDishChange({ scope, itemId: sizeModalItem.id, name: getDishName(allItems.find(entry => entry.id === sizeModalItem.menu_item_id) || { name: sizeModalItem.menu_item_name }), quantity: roundPortion(sizeModalItem.quantity - quantity) });
        }
        if (quantity < kitchenSentQuantity(sizeModalItem)) {
          setKitchenEditNotice({ scope, message: 'Taom kamaytirildi. Oshxonaga og‘zaki xabar bering.' });
        }
        setSizeModalItem(null);
      }
    } catch (err) {
      dishRemovalVisualRef.current?.releasePending();
      showToast(err.message || label('Xatolik'), 'urgent');
      if (err.status === 409 && selectionKeyRef.current === scope) {
        setSizeModalItem(null);
        const fresh = await api.get(`/orders/${orderId}`).catch(() => null);
        if (fresh && selectionKeyRef.current === scope && activeOrderRef.current?.id === orderId) {
          setActiveOrder(prev => latestOrder(prev, fresh));
        }
      }
    } finally {
      portionSaveLock.current = false;
      setSavingSize(false);
    }
  };

  // Save notes
  const handleSaveNotes = async () => {
    if (!activeOrder) return;
    const scope = selectionKey;
    try {
      await orderQueueRef.current;
      const updated = await api.patch(`/orders/${activeOrder.id}/notes`, {
        kitchen_note: kitchenNote,
      });
      if (selectionKeyRef.current === scope) setActiveOrder(updated);
      setKitchenNoteModalOpen(false);
    } catch (err) {
      showToast(err.message || 'Xatolik', 'urgent');
    }
  };

  // Mijoz cheki («Пречек»). Admin zakas olgandan keyin darhol chiqaradi; O10: ofitsiant ham chiqaradi,
  // lekin faqat hamma taom oshxonaga yuborilgandan keyin — пречек hisobni qulflaydi.
  const unsentDishCount = (activeOrder?.items || []).filter(item => roundPortion((Number(item.quantity) || 0) - kitchenSentQuantity(item)) > 0).length;
  const canPrintPrecheck = Boolean(activeOrder?.id && (activeOrder.items || []).length && !activeOrder.is_paid
    && (isPrivileged || unsentDishCount === 0));
  const handlePrintBill = async () => {
    if (feeSaveLock.current || printingBill) return;
    if (!isPrivileged && (mutationQueueRef.current.pending || unsentDishCount > 0)) {
      showToast(label('Avval taomlarni oshxonaga yuboring, keyin пречек chiqaring.'), 'warning');
      return;
    }
    if (!selectedTable && orderType === 'table') {
      showToast('Avval stolni tanlang', 'warning');
      return;
    }
    if (!activeOrder || !(activeOrder.items || []).length) {
      showToast("Bu stolda hali zakas yo'q", 'warning');
      return;
    }
    setPrintingBill(true);
    try {
      await orderQueueRef.current;
      const res = await api.post(`/orders/${activeOrder.id}/print-bill`, {}, { idempotent: true });
      applyPrecheck(activeOrder.id, activeOrder.table_id, !!res.precheck_locked, res.precheck_at || new Date().toISOString());
      if (res.raw_text) {
        setThermalReceiptText(res.raw_text);
        setThermalPrintDocument(res.print_document || null);
        setReceiptModalTitle(
          ui("Mijoz cheki ({0} N#{1})", selectedTable?.room || orderType, selectedTable?.number || activeOrder.id)
        );
      }
      // Server `success` maydonida printerdan chiqdi-chiqmaganini aytadi.
      if (res.success === false) {
        setReceiptModalOpen(true);
        showToast(
          ui("{0}. Chek ekranda ochildi — \"Chop etish\" tugmasi orqali chiqarishingiz mumkin.", res.message || 'Chek printerdan chiqmadi'),
          'warning'
        );
      } else {
        showToast(ui("Chek {0} ga yuborildi", res.printer_name || 'kassa printeri'), 'success');
      }
    } catch (err) {
      showToast(err.message || 'Chek chiqarishda xatolik', 'urgent');
    } finally {
      setPrintingBill(false);
    }
  };

  const handleTableCardAction = async (table, action) => {
    if (!isPrivileged || !canCheckout || cardActionLock.current || receiptChoice || mutationQueueRef.current.pending) return;
    if (!table.active_order_id || !table.active_order_version) {
      showToast(label('Stolda bir nechta buyurtma bor. Stolni ochib, buyurtmani tanlang.'), 'warning');
      return;
    }
    cardActionLock.current = true; setCardActionBusyId(table.id);
    try {
      if (action === 'checkout') {
        const result = await api.post(`/orders/${table.active_order_id}/checkout`, {
          payment_method: 'cash', print_receipt: false, expected_version: table.active_order_version,
        }, { idempotent: true });
        setReceiptChoice(result);
        setTables(previous => previous.map(value => value.id === table.id ? {
          ...value, status: 'available', is_occupied: false, active_order_id: null,
          active_order_version: null, open_orders_count: 0, occupied_since: null,
          open_bill_total: null, open_bill_due: null, serving_waiter_names: [],
        } : value));
        if (selectedTable?.id === table.id) {
          activeOrderRef.current = null; setActiveOrder(null); setBrowsingTables(true);
        }
        loadInitialData();
      } else if (action === 'print') {
        const result = await api.post(`/orders/${table.active_order_id}/print-bill`, {}, { idempotent: true });
        applyPrecheck(table.active_order_id, table.id, !!result.precheck_locked, result.precheck_at || new Date().toISOString());
        showToast(result.job_id ? label('Chek printer navbatiga qo‘shildi.') : result.print_error || label('Kassa printeri sozlanmagan.'), result.job_id ? 'info' : 'warning');
      } else {
        await openTable(table);
        setShowTableBrowser(false);
        setSwapMode(false);
        setMergePreview(null); setTransferZone(table.room || ''); setTransferModalOpen(true);
      }
    } catch (error) {
      showToast(error.message || label('Hisobni yangilab, qayta urining.'), 'urgent');
      if (error.status === 409) loadInitialData();
    } finally { cardActionLock.current = false; setCardActionBusyId(null); }
  };
  const tableCardActions = isPrivileged && canCheckout ? {
    busyTableId: receiptChoice ? receiptChoice.order?.table_id : cardActionBusyId,
    onCheckout: table => handleTableCardAction(table, 'checkout'),
    onPrint: table => handleTableCardAction(table, 'print'),
    onTransfer: table => handleTableCardAction(table, 'transfer'),
  } : undefined;
  // Filter items in right panel with reliable fallback
  const allItems = categories.flatMap((c) => c.items || []);
  // O11 «Избранное»: dishes the admin marked «Tavsiya etiladi» (is_featured), in menu order.
  const favoriteItems = allItems.filter(item => item.is_featured);
  const activeCategory = categories.find(category => category.id === selectedCatId) || categories[0];
  const helping = helpsAtTable(user, activeOrder);
  const freshCount = unsentLineCount(helping ? activeOrder.items?.filter(item => item.added_by_user_id === user.id) : activeOrder?.items);
  const displayedItems = searchItemQuery.trim()
    ? allItems.filter(
      (i) =>
        getDishName(i).toLowerCase().includes(searchItemQuery.toLowerCase()) || (i.name && i.name.toLowerCase().includes(searchItemQuery.toLowerCase())) ||
        (i.name_cyrillic && i.name_cyrillic.toLowerCase().includes(searchItemQuery.toLowerCase()))
    )
    : activeCategory?.items
      ? activeCategory.items
      : allItems;

  const openTable = async (table, leavingApproved = false) => {
    if (!leavingApproved && !browsingTablesRef.current && table.id !== selectedTable?.id) {
      guardOrderLeave(() => openTable(table, true));
      return;
    }
    if (mutationQueueRef.current.pending || openingTableLock.current) return;
    openingTableLock.current = true; setOpeningTableId(table.id);
    try {
      const snapshot = user?.role === 'waiter' ? await api.post(`/tables/${table.id}/open`, {}) : null;
      const fresh = snapshot?.table || table;
      setTables(previous => previous.map(value => value.id === table.id ? {...value,...fresh} : value));
      latestRequestIdRef.current += 1;
      selectionKeyRef.current = `table:${table.id}`;
      if (snapshot) {
        fetchVersionRef.current += 1;
        const order = snapshot.orders?.[0] || null;
        setTableOrders(snapshot.orders || []);
        activeOrderRef.current = order;
        setActiveOrder(order); setKitchenNote(order?.kitchen_note || '');
        setOrderReadError(null); setOrderLoading(false);
        openedTableSnapshotRef.current = selectedTable?.id !== table.id ? table.id : null;
      } else setActiveOrder(null);
      setSelectedTable(fresh); setBrowsingTables(false);
      setMobileTab('menu'); setSearchItemQuery('');
      if (!snapshot && selectedTable?.id === table.id) fetchTableActiveOrder(fresh);
    } catch (error) {
      showToast(error.message || 'Stolni ochib bo‘lmadi', 'warning'); loadInitialData();
    } finally { openingTableLock.current = false; setOpeningTableId(null); }
  };

  // Actions the screens call, so a screen never touches the queue, money or the kitchen itself.
  const goToTables = () => guardOrderLeave(() => { setActiveTab('pos'); setOrderType('table'); setBrowsingTables(true); });
  const retryQueue = () => mutationQueueRef.current.retry();
  const discardQueue = () => {
    mutationQueueRef.current.discard();
    if (selectedTableRef.current) fetchTableActiveOrder(selectedTableRef.current);
  };
  const reloadActiveOrder = () => fetchTableActiveOrder(selectedTableRef.current);
  const changeOrderType = next => {
    if (next === orderType) return;
    setOrderType(next); setActiveOrder(null); setDraftDeliveryFee(null); setCustomerName(''); setCustomerPhone(''); setDeliveryAddress(''); setOrderSearch('');
    if (next === 'table' && selectedTable) fetchTableActiveOrder(selectedTable);
  };
  const openWeightEditor = it => {
                if (precheckBlocked()) return;
                setWeightModalItem(it);
                setWeightEditedField(it.manual_price != null || !it.weight ? 'price' : 'weight');
                setWeightValue(it.weight ? String(it.weight) : '');
                setPriceValue(
                  it.manual_price !== null && it.manual_price !== undefined
                    ? String(it.manual_price)
                    : it.total_price
                      ? String(it.total_price)
                      : ''
                );
  };
  const editQuantity = async it => {
      if (!it.is_weighted) { openPortion(it); return; }
      const input = await appPrompt(label('Miqdor') + ' (0.25, 0.5, 0.75, 1…)', portionText(it.quantity), { title: label('Miqdor'), inputMode: 'decimal' });
      if (input === null) return;
      const target = parsePortion(input);
      const delta = roundPortion((target ?? 0) - it.quantity);
      if (target === null || target > 500 || Math.abs(delta) > 50) {
        showToast(label('Miqdor') + ': 0.25, 0.5, 0.75, 1… (±50)', 'warning');
        return;
      }
      if (delta) handleQtyChange(it, delta);
  };
  const openCheckout = async () => {
    if (feeSaveLock.current) return;
    const scope = selectionKey;
    await orderQueueRef.current;
    if (selectionKeyRef.current !== scope || !activeOrderRef.current) return;
    try {
      const fresh = await api.get(`/orders/${activeOrderRef.current.id}`);
      if (selectionKeyRef.current === scope) { setActiveOrder(fresh); setCheckoutModalOpen(true); }
    } catch (err) { showToast(err.message, 'urgent'); }
  };
  const selectCategory = id => { setSelectedCatId(id); setSearchItemQuery(''); };
  const startCounterOrderDraft = async () => { const scope = selectionKey; await orderQueueRef.current.catch(() => {}); if (selectionKeyRef.current !== scope) return; latestRequestIdRef.current += 1; setActiveOrder(null); setDraftDeliveryFee(null); setCustomerName(''); setCustomerPhone(''); setDeliveryAddress(''); setShowOrderPicker(false); setCustomerDetailsOpen(true); };
  const pickCounterOrder = async order => {
    const scope = selectionKey; const request = ++latestRequestIdRef.current;
    await orderQueueRef.current.catch(() => {});
    try { const fresh = await api.get(`/orders/${order.id}`); if (selectionKeyRef.current === scope && latestRequestIdRef.current === request) { setActiveOrder(fresh); setCustomerName(fresh.customer_name || ''); setCustomerPhone(fresh.customer_phone || ''); setDeliveryAddress(fresh.delivery_address || ''); setShowOrderPicker(false); } }
    catch (error) { showToast(error.message, 'urgent'); }
  };
  const pickTableFromBrowser = table => guardOrderLeave(() => {
    if (useAdminOrderModes && mutationQueueRef.current.pending) return;
    latestRequestIdRef.current += 1; selectionKeyRef.current = `table:${table.id}`;
    setActiveOrder(null); setSelectedTable(table); setShowTableBrowser(false); setMobileTab('menu');
    if (selectedTable?.id === table.id) fetchTableActiveOrder(table);
  });
  const setWeightInput = (field, value) => {
    const values = convertWeightedInput(weightModalItem, field, value);
    setWeightEditedField(field); setPriceValue(values.price); setWeightValue(values.weight);
  };

  Object.assign(ctx, { 
    activeOrder, activeOrderRef, browsingTablesRef, feeSaveLock, fetchTableActiveOrder, fetchVersionRef, label, getLocationName,
    latestRequestIdRef, loadInitialData, modeSwitchBusy, mountedRef, mutationQueueRef, orderQueueRef, orderType,
    playChime, restaurantId, selectedTable, selectionKey, selectionKeyRef, sendingToKitchen, setActiveOrder,
    setBrowsingTables, setOrderLoading, setOrders, setSelectedTable, setTables, setKitchenEditNotice, showToast, soundEnabled, tables,
    ui, useAdminOrderModes, user, waiterMenuTools, kitchenNote, setKitchenNote,
   });
  return { 
    activeCategory, activeOrder, activeTab, allItems, browsingCounterOrders, browsingTables, calls, canCheckout,
    cancelReasons, cancelledItems, dishRemovalVisualRef, dishChange: dishChange?.scope === selectionKey ? dishChange : null, cancelRequest, closeCancelReason, confirmCancelReason, loadCancelReasons,
    canPrintPrecheck, dishComments, dishCommentsFor, loadDishComments, unsentDishCount,
    setTakeawayMode, takeawayMode, toggleItemTakeaway,
    activeGuest, addGuest, guestCount, guestTab, moveItemGuest, pickGuest,
    assignmentWaiters, cancelOrder, cancelTableOrder, cancellingOrderId, changeTableWaiter, changingWaiter,
    editItemNote, favoriteItems, loadAssignmentWaiters, setGuestCount,
    savingMoney, setOrderDiscount, setOrderPrepayment, unmergeTables,
    moveOrderToTable, newOrderMode, selectTableOrder, splitGuestToNewOrder, startNewTableOrder,
    tableOrders: tableOrders.filter(order => order.table_id === selectedTable?.id),
    categories, changeOrderType, checkoutModalOpen, compactMenu, connected, createCounterOrder,
    customerDetailsOpen, customerDialogRef, customerName, customerPhone, deliveryAddress, discardQueue,
    displayedItems, draftDeliveryFee, editQuantity, feeEditor, feeError, feeMode, feeValue, freshCount,
    getCategoryName, getDishName, getLocationName, goToTables, guardOrderLeave, leaveRequest, closeLeaveRequest, leaveWithoutSending, sendBeforeLeaving, handleAddItem, handleCheckoutPaid, handleDeleteItem, handleDeliverOrder,
    cancelPrecheck, cancellingPrecheck, handleMergeAccounts, handlePrintBill, handleQtyChange, handleResolveCall, handleSaveNotes, handleSavePortion,
    handleSaveWeight, handleSendToKitchen, handleTransferTable, helping, insideAdminOrder, isPriced, isPrivileged,
    kitchenEditNotice, kitchenNote, kitchenNoteModalOpen, kitchenSendSuccess, label, loadError, loadInitialData,
    loading, menuCategoriesOpen, mergePreview, mobileTab, modeSwitchBusy, mutationStatus, openAccountFee,
    openCheckout, openCounterOrder, openPortion, openTable, openTransfer, openWeightEditor, openingCounterOrderId,
    openingTableId, orderListBackLabel, orderLoading, orderPickerRef, orderReadError, orderSearch, orderType,
    orders, pickCounterOrder, pickTableFromBrowser, priceValue, printingBill, readyOrders, receiptChoice,
    receiptModalOpen, receiptModalTitle, reloadActiveOrder, restaurantId, retryQueue, saveAccountFee, savingFee,
    savingSize, savingWeight, searchItemQuery, selectAdminOrderMode, selectCategory, selectedTable, selectedZone,
    selectionKey, sendingToKitchen, setActiveTab: next => guardOrderLeave(() => setActiveTab(next)), setBrowsingTables, setCheckoutModalOpen, setCustomerDetailsOpen,
    setCustomerName, setCustomerPhone, setDeliveryAddress, setFeeEditor, setFeeMode, setFeeValue, setKitchenNote,
    setKitchenNoteModalOpen, setMenuCategoriesOpen, setMergePreview, setMobileTab, setOrderSearch,
    setReceiptChoice, setReceiptModalOpen, setSearchItemQuery, setSelectedZone, setShowOccupiedTables,
    setShowOrderPicker, setShowTableBrowser, setSizeModalItem, setSoundEnabled, setSwapMode, setTableScope,
    setTransferModalOpen, setTransferZone, setWeightInput, setWeightModalItem, showModeSwitch, showOccupiedTables,
    showOrderPicker, showTableBrowser, showToast, sizeModalItem, soundEnabled, startCounterOrderDraft, swapMode,
    tableCardActions, tablePickerRef, tableScope, tables, thermalPrintDocument, thermalReceiptText,
    transferDialogRef, transferLoading, transferModalOpen, transferZone, ui, useAdminOrderModes, user,
    waiterMenuTools, weightDialogRef, weightModalItem, weightValue,
   };
}
