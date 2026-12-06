
import React, { useState, useEffect, useRef } from 'react';
import api from '../../../utils/api';
import { appConfirm } from '../../../utils/appDialog';
import { latestOrder } from '../../../utils/orderSync';
import { helpsAtTable } from '../../../utils/kitchenPermissions';
import { tableDisplayName } from '../../../utils/tableDirectory';
import { shouldReturnToTables } from '../waiterNavigation';

/** «На кухню»: send new dishes, follow the printer jobs, and leave the order when it worked. */
export function useKitchenSend(ctx) {
  const [confirmedOrderId, setConfirmedOrderId] = useState(null);
  const pendingKitchenRef = useRef(new Set());
  const [pendingKitchen, setPendingKitchen] = useState(() => new Set());
  const printPollTimers = useRef(new Set());
  useEffect(() => () => {
    for (const timer of printPollTimers.current) clearInterval(timer);
    printPollTimers.current.clear();
  }, []);

  // Action: "🔥 Buyurtmani tasdiqlash" (Send to kitchen -> auto-print on 1- & 2-kitchen printers)
  //
  // MUHIM: oshxonaga faqat YANGI qo'shilgan taomlar chiqadi. Ofitsiant
  // 1 somsa yuborgandan keyin yana 1 somsa qo'shsa, oshxonada "1 somsa"
  // chiqadi — "2 somsa" emas. Tugma bo'sh bosilsa hech narsa chiqmaydi;
  // begunok printerdan chiqmagan bo'lsa "qayta chiqarish" so'raladi.
  const handleSendToKitchen = async (reprint = false) => {
    const { activeOrder, activeOrderRef, browsingTablesRef, feeSaveLock, fetchTableActiveOrder, fetchVersionRef, label, mountedRef, mutationQueueRef, orderQueueRef, orderType, playChime, selectedTable, selectionKey, selectionKeyRef, setActiveOrder, setBrowsingTables, setOrderLoading, setOrders, showToast, soundEnabled, ui, useAdminOrderModes, user, waiterMenuTools } = ctx;
    if (feeSaveLock.current) return;
    if (!activeOrder || !activeOrder.items || activeOrder.items.length === 0) {
      showToast("Buyurtmada taomlar yo'q! Avval o'ng tomondan taom qo'shing.", "warning");
      return;
    }
    const orderId = activeOrder.id;
    if (pendingKitchenRef.current.has(orderId)) return;
    pendingKitchenRef.current.add(orderId);
    setPendingKitchen(new Set(pendingKitchenRef.current));
    const scope = selectionKey;
    try {
      await orderQueueRef.current;
      if (mutationQueueRef.current.error) return;
      const res = await api.post(
        `/orders/${orderId}/send-to-kitchen?pos=true${reprint ? '&reprint=true' : ''}`,
        {},
        { idempotent: true }
      );

      // Yangi taom yo'q: oshxonaga qayta-qayta bir xil begunok chiqib
      // ketmasligi uchun hech narsa chop etilmadi.
      if (!mountedRef.current) return;
      if (res.nothing_new) {
        if (selectionKeyRef.current !== scope || activeOrderRef.current?.id !== orderId || (orderType === 'table' && browsingTablesRef.current)) return;
        if (helpsAtTable(user, activeOrderRef.current)) { showToast('Siz qo‘shgan yangi taom yo‘q.', 'info'); return; }
        const yes = await appConfirm(
          ((ui("Yangi taom yo'q — barchasi oshxonaga allaqachon yuborilgan.\n\n") + ui('Begunok printerdan chiqmaganmi? "OK" bosing — butun buyurtma ')) + ui('TAKROR begunok sifatida qayta chiqadi.'))
        );
        // The answer can come after the cashier moved on: reprint only the order that was asked about.
        if (yes && mountedRef.current && activeOrderRef.current?.id === orderId) {
          pendingKitchenRef.current.delete(orderId);
          await handleSendToKitchen(true);
        }
        return;
      }

      const tickets = res.tickets || [];
      const jobIds = tickets.map(t => t.job_id).filter(Boolean);
      let title = activeOrder.order_number || ui("Buyurtma #{0}", activeOrder.id);
      const displayOnly = tickets.filter(t => !t.job_id && t.status === 'display');
      const displayNames = displayOnly.map(t => t.station_title || t.station).join(', ');
      const queued = jobIds.length ? 'Chek printer navbatiga qo‘shildi.' : '';
      const displayed = displayOnly.length ? ui("Oshxona ekraniga yuborildi: {0}.", displayNames) : '';
      const currentOrder = selectionKeyRef.current === scope && activeOrderRef.current?.id === orderId;
      // The cart already shows the successful send. Keep the toast for sends away from the cart and exceptional routing.
      if (!jobIds.length && !displayOnly.length) {
        showToast('Buyurtma saqlandi. Chek holatini tekshiring.', 'warning', title);
      } else if (!currentOrder || displayOnly.length) {
        showToast([queued, displayed].filter(Boolean).join(' '), 'info', title);
      }

      setConfirmedOrderId(orderId);
      setTimeout(() => setConfirmedOrderId(current => current === orderId ? null : current), 4000);
      if (soundEnabled && playChime) playChime('success');
      if (res.order?.id === orderId) {
        if (selectionKeyRef.current === scope && activeOrderRef.current?.id === orderId) {
          ++fetchVersionRef.current;
          const fresh = latestOrder(activeOrderRef.current, res.order);
          activeOrderRef.current = fresh;
          setActiveOrder(fresh);
          setOrderLoading(false);
        }
        setOrders(previous => previous.map(order => order.id === orderId ? latestOrder(order, res.order) : order));
      } else if (selectionKeyRef.current === scope && activeOrderRef.current?.id === orderId) {
        if (orderType === 'table') {
          await fetchTableActiveOrder(selectedTable);
        } else {
          const fresh = await api.get(`/orders/${orderId}`);
          if (selectionKeyRef.current === scope && activeOrderRef.current?.id === orderId) setActiveOrder(fresh);
        }
      }

      // AliPos: a waiter goes back to the tables once the kitchen has the order.
      // Nothing new, a save without a ticket, or an error keeps the order open.
      if (shouldReturnToTables({ role: user?.role, adminModes: useAdminOrderModes, orderType, nothingNew: false,
        ticketCount: jobIds.length + displayOnly.length })
          && selectionKeyRef.current === scope && activeOrderRef.current?.id === orderId && !browsingTablesRef.current) {
        title = tableDisplayName(selectedTable, label) + (activeOrder.order_number ? ` · ${activeOrder.order_number}` : '');
        setBrowsingTables(true);
      }

      if (jobIds.length) {
        const until = Date.now() + 15000;
        let warned = false;
        let polling = false;
        const stop = () => {
          clearInterval(timer);
          printPollTimers.current.delete(timer);
        };
        const timer = setInterval(async () => {
          if (polling) return;
          polling = true;
          try {
            const jobs = await api.get(`/receipts/print-jobs?ids=${jobIds.join(',')}`);
            if (!printPollTimers.current.has(timer) || !Array.isArray(jobs)) return;
            const blocked = jobs.filter(j => ['paused', 'uncertain', 'cancelled'].includes(j.status));
            if (blocked.length) {
              stop();
              const details = blocked.map(job => {
                const reason = label(job.last_error || (job.status === 'cancelled' ? 'Chek bekor qilindi' : 'Chop etish holati noaniq'));
                return `${reason} (${job.printer_name} #${job.id})`;
              }).join(' · ');
              showToast(details, 'warning', title);
            } else if (jobs.length === jobIds.length && jobs.every(j => j.status === 'done')) {
              stop();
              showToast('Chek printerga uzatildi', 'success', title);
            } else if (!warned && until - Date.now() <= 7000) {
              const lastFailure = jobs.find(job => job.status !== 'done' && job.last_error);
              if (lastFailure) {
                warned = true;
                showToast(ui('Chek navbatda. {0}: {1}', lastFailure.printer_name, lastFailure.last_error), 'warning', title);
              } else if (!waiterMenuTools) {
                warned = true;
                showToast('Chek printer navbatida. Tafsilotlar printer navbatida ko‘rinadi.', 'warning', title);
              } else if (Date.now() >= until) {
                warned = true;
                showToast('Chek 15 soniyadan beri navbatda. Printer holatini tekshiring.', 'warning', title);
              }
            }
          } catch (err) {
            if ((Date.now() >= until || [401, 403, 404].includes(err.status)) && printPollTimers.current.has(timer)) {
              stop();
              showToast(ui('Chek holatini tekshirib bo‘lmadi. {0}', label(err.message)), 'warning', title);
            }
          } finally {
            polling = false;
            if (Date.now() >= until) stop();
          }
        }, 1000);
        printPollTimers.current.add(timer);
      }
    } catch (err) {
      showToast(err.message || 'Oshxonaga yuborishda xatolik yuz berdi', 'urgent', activeOrder.order_number);
    } finally {
      pendingKitchenRef.current.delete(orderId);
      if (mountedRef.current) setPendingKitchen(new Set(pendingKitchenRef.current));
    }
  };

  return { confirmedOrderId, setConfirmedOrderId, pendingKitchenRef, pendingKitchen, handleSendToKitchen };
}
