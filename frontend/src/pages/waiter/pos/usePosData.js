
import { createRefreshScheduler } from '../../../utils/refreshScheduler';
import React, { useCallback, useState, useEffect, useRef } from 'react';
import api from '../../../utils/api';
import { tableFromSavedOrder } from '../../../utils/tableOrderSync';
import confetti from 'canvas-confetti';

/**
 * Tables, menu, open orders, waiter calls and ready dishes of one restaurant, kept fresh:
 * one coalesced read on start, on reconnect/visibility/online and every 30 s (see useWaiterPos).
 */
export function usePosData({ restaurantId, user, addEventListener, showToast }) {
  const [tables, setTableState] = useState([]);
  const tablesRef = useRef([]);
  const setTables = useCallback(update => {
    const next = typeof update === 'function' ? update(tablesRef.current) : update;
    tablesRef.current = next;
    setTableState(next);
  }, []);
  const tableReads = useRef(new Map());
  const tableRevisions = useRef(new Map());
  const savedOrders = useRef(new Map());
  const revision = useRef(0);
  const [categories, setCategories] = useState([]);
  const [selectedCatId, setSelectedCatId] = useState(null);
  const [calls, setCalls] = useState([]);
  const [readyOrders, setReadyOrders] = useState([]);
  const [orders, setOrders] = useState([]);
  const [, setTick] = useState(0);
  const [loading, setLoading] = useState(true);
  const [loadError, setLoadError] = useState(null);
  const initialLoadRef = useRef({ menu: true, visible: true });
  const initialRefreshRef = useRef(null);

  const refreshTable = useCallback(id => {
    if (!tableReads.current.has(id)) {
      const refresh = createRefreshScheduler(async () => {
        const started = tableRevisions.current.get(id);
        const fresh = await api.get(`/tables/${id}`);
        if (refresh.disposed) return;
        if (started !== tableRevisions.current.get(id)) { refresh.schedule(); return; }
        setTables(current => current.map(table => table.id === id ? { ...table, ...fresh } : table));
      }, { delay: 60 });
      tableReads.current.set(id, refresh);
    }
    tableReads.current.get(id).schedule();
  }, [setTables]);

  const syncSavedOrder = useCallback(order => {
    if (!order?.table_id) return;
    const previous = savedOrders.current.get(order.id);
    if (previous && Number(previous.version || 0) >= Number(order.version || 0)) return;
    savedOrders.current.set(order.id, order);
    if (savedOrders.current.size > 1000) savedOrders.current.delete(savedOrders.current.keys().next().value);
    tableRevisions.current.set(order.table_id, ++revision.current);
    const table = tablesRef.current.find(value => value.id === order.table_id);
    const updated = table && tableFromSavedOrder(table, order);
    if (updated) setTables(current => current.map(value => value.id === table.id ? updated : value));
    else refreshTable(order.table_id);
  }, [refreshTable, setTables]);

  useEffect(() => {
    const stop = addEventListener?.('*', event => {
      if (['order_updated', 'new_order', 'order_paid', 'order_cancelled'].includes(event.type)) {
        if (event.order) syncSavedOrder(event.order);
        else if (event.table_id) {
          tableRevisions.current.set(event.table_id, ++revision.current);
          refreshTable(event.table_id);
        }
      }
    });
    return () => {
      stop?.();
      tableReads.current.forEach(refresh => refresh.dispose());
      tableReads.current.clear(); savedOrders.current.clear(); tableRevisions.current.clear();
    };
  }, [restaurantId, addEventListener, refreshTable, syncSavedOrder]);

  // Har 30 soniyada stol bandlik vaqtini qayta hisoblash (jonli daqiqa oshishi)
  useEffect(() => {
    const timer = setInterval(() => setTick((t) => t + 1), 30000);
    return () => clearInterval(timer);
  }, []);

  // Coalesce startup, resume, explicit reloads and polling into one in-flight read.
  const loadInitialData = ({ includeMenu = true, showLoading = true } = {}) => {
    if (includeMenu) initialLoadRef.current.menu = true;
    if (showLoading) initialLoadRef.current.visible = true;
    initialRefreshRef.current?.schedule();
  };

  useEffect(() => {
    initialLoadRef.current = { menu: true, visible: true };
    const refresh = createRefreshScheduler(async () => {
      const pending = initialLoadRef.current;
      initialLoadRef.current = { menu: false, visible: false };
      if (pending.visible) { setLoading(true); setLoadError(null); }
      const started = revision.current;
      try {
        const [snapshot, menuData] = await Promise.all([
          api.get(`/pos/state?restaurant_id=${restaurantId}`),
          pending.menu ? api.get(`/menu/full/${restaurantId}`) : Promise.resolve(null),
        ]);
        if (refresh.disposed) return;
        setTables(current => (snapshot.tables || []).map(fresh => {
          const newer = (tableRevisions.current.get(fresh.id) || 0) > started;
          const existing = current.find(table => table.id === fresh.id);
          if (newer && existing) return existing;
          const order = savedOrders.current.get(fresh.active_order_id);
          return order && Number(order.version || 0) > Number(fresh.active_order_version || 0)
            ? tableFromSavedOrder(fresh, order) || fresh : fresh;
        }));
        setOrders(snapshot.orders || []);
        setReadyOrders(snapshot.ready_orders || []);
        setCalls(snapshot.calls || []);
        if (menuData !== null) {
          setCategories(menuData || []);
          if (menuData?.length) setSelectedCatId(previous => previous || menuData[0].id);
        }
        setLoadError(null);
      } catch (error) {
        if (!refresh.disposed && pending.visible) setLoadError(error?.message || "Ma'lumot yuklanmadi");
      } finally {
        if (!refresh.disposed && pending.visible) setLoading(false);
      }
    }, { delay: 100 });
    initialRefreshRef.current = refresh;
    refresh.schedule();
    return () => {
      refresh.dispose();
      if (initialRefreshRef.current === refresh) initialRefreshRef.current = null;
    };
  }, [restaurantId, user?.role]);

  // A rush of ready dishes or waiter calls needs one fresh list per device.
  useEffect(() => {
    if (!addEventListener) return;
    const callsRefresh = createRefreshScheduler(async () => {
      const calls = await api.get(`/orders/calls?restaurant_id=${restaurantId}`);
      if (!callsRefresh.disposed) setCalls(calls || []);
    });
    let deliveredDuringRead;
    const readyRefresh = createRefreshScheduler(async () => {
      deliveredDuringRead = new Set();
      try {
        const ready = await api.get(`/orders/?restaurant_id=${restaurantId}&ready_for_delivery=true&limit=300&include_items=true`);
        if (!readyRefresh.disposed) setReadyOrders((ready || []).filter(order => !deliveredDuringRead.has(order.id)));
      } finally {
        deliveredDuringRead = null;
      }
    });
    const unsubscribe = [addEventListener('order_ready', readyRefresh.schedule),
      addEventListener('order_delivered', event => deliveredDuringRead?.add(event.order_id))];
    if (user?.role !== 'cashier') {
      unsubscribe.push(addEventListener('call_waiter', callsRefresh.schedule),
        addEventListener('call_completed', callsRefresh.schedule));
    }
    return () => {
      unsubscribe.forEach(stop => stop());
      callsRefresh.dispose();
      readyRefresh.dispose();
    };
  }, [restaurantId, addEventListener, user?.role]);

  // Action: "Bordim" (Resolve waiter call)
  const handleResolveCall = async (callId) => {
    try {
      await api.post(`/orders/calls/${callId}/resolve`, {});
      // Reconcile with persisted state, including duplicate historical calls.
      setCalls(await api.get(`/orders/calls?restaurant_id=${restaurantId}`));
    } catch (err) {
      showToast(err.message || 'Xatolik', 'urgent');
    }
  };

  // Action: "Yetkazib berdim" (Delivered)
  const handleDeliverOrder = async (orderId) => {
    try {
      await api.patch(`/orders/${orderId}/deliver`, {});
      setReadyOrders((prev) => prev.filter((o) => o.id !== orderId));
      confetti({ particleCount: 50, spread: 50 });
    } catch (err) {
      showToast(err.message || 'Xatolik', 'urgent');
    }
  };

  return {
    tables, setTables, categories, setCategories, selectedCatId, setSelectedCatId, calls, setCalls,
    readyOrders, setReadyOrders, orders, setOrders, loading, loadError, loadInitialData,
    handleResolveCall, handleDeliverOrder, syncSavedOrder,
  };
}
