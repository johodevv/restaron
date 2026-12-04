
import { createRefreshScheduler } from '../../../utils/refreshScheduler';
import React, { useState, useEffect, useRef } from 'react';
import api from '../../../utils/api';
import confetti from 'canvas-confetti';

/**
 * Tables, menu, open orders, waiter calls and ready dishes of one restaurant, kept fresh:
 * one coalesced read on start, on reconnect/visibility/online and every 30 s (see useWaiterPos).
 */
export function usePosData({ restaurantId, user, addEventListener, showToast }) {
  const [tables, setTables] = useState([]);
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
      try {
        const [snapshot, menuData] = await Promise.all([
          api.get(`/pos/state?restaurant_id=${restaurantId}`),
          pending.menu ? api.get(`/menu/full/${restaurantId}`) : Promise.resolve(null),
        ]);
        if (refresh.disposed) return;
        setTables(snapshot.tables || []);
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
    handleResolveCall, handleDeliverOrder,
  };
}
