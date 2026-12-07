
import { useDialogFocus } from '../../../hooks/useDialogFocus';
import React, { useState, useEffect, useRef } from 'react';
import api from '../../../utils/api';
import { tableDisplayName } from '../../../utils/tableDirectory';

/** Move a bill to a free table, add it to a busy table's bill, or swap two busy tables. */
export function useTableTransfer(ctx, { activeOrder, selectedTable }) {
  const [transferZone, setTransferZone] = useState('');
  const [transferModalOpen, setTransferModalOpen] = useState(false);
  const [swapMode, setSwapMode] = useState(false);
  const [transferLoading, setTransferLoading] = useState(false);
  const [mergePreview, setMergePreview] = useState(null);
  const transferSnapshotRef = useRef(null);
  useEffect(() => {
    if (!transferModalOpen) { setMergePreview(null); setSwapMode(false); }
    else {
      const order = activeOrder?.table_id === selectedTable?.id ? activeOrder : null;
      transferSnapshotRef.current = {
        source_order_id: order?.id ?? selectedTable?.active_order_id,
        source_version: order?.version ?? selectedTable?.active_order_version,
      };
    }
  }, [transferModalOpen]);
  const transferDialogRef = useDialogFocus(transferModalOpen, () => { if (!transferLoading) setTransferModalOpen(false); });

  const handleTransferTable = async (targetTableId) => {
    const { activeOrderRef, feeSaveLock, fetchTableActiveOrder, fetchVersionRef, label, latestRequestIdRef, loadInitialData, mutationQueueRef, selectionKeyRef, setActiveOrder, setSelectedTable, setTables, showToast, tables } = ctx;
    if (!selectedTable || !targetTableId || mutationQueueRef.current.pending || transferLoading || feeSaveLock.current) return;
    setTransferLoading(true);
    try {
      const target = tables.find(table => table.id === targetTableId);
      if (swapMode) {
        const preview = await api.get(`/tables/${selectedTable.id}/swap-preview/${targetTableId}`);
        setMergePreview({ ...preview, action: 'swap', source_label: tableDisplayName(selectedTable, label, ctx.getLocationName), target_label: tableDisplayName(target, label, ctx.getLocationName) });
        return;
      }
      // Never decide from a stale table tile: the destination may have an account.
      const destinationOrders = await api.get(`/orders/table/${targetTableId}/active`);
      if (destinationOrders?.length) {
        setTables(previous => previous.map(table => table.id === targetTableId ? { ...table, status: 'occupied', is_occupied: true } : table));
        const preview = await api.get(`/tables/${selectedTable.id}/merge-preview/${targetTableId}`);
        setMergePreview({ ...preview, source_label: tableDisplayName(selectedTable, label, ctx.getLocationName), target_label: tableDisplayName(target, label, ctx.getLocationName), key: crypto.randomUUID?.() || `merge_${Date.now()}` });
        return;
      }
      const snapshot = transferSnapshotRef.current;
      if (!snapshot?.source_order_id || !snapshot.source_version) throw new Error(label('Hisobni yangilab, qayta urining.'));
      const res = await api.post(`/tables/${selectedTable.id}/transfer/${targetTableId}`, snapshot, { idempotent: true });
      showToast(res.message || "Buyurtma muvaffaqiyatli ko'chirildi! ✅", 'success');
      setTransferModalOpen(false);
      const dest = tables.find((t) => t.id === targetTableId);
      latestRequestIdRef.current += 1;
      fetchVersionRef.current += 1;
      selectionKeyRef.current = `table:${targetTableId}`;
      activeOrderRef.current = null;
      setActiveOrder(null);
      if (dest) setSelectedTable({ ...dest, status: 'occupied', is_occupied: true });
      await fetchTableActiveOrder(targetTableId);
      loadInitialData();
    } catch (err) {
      showToast(err.message || "Ko'chirishda xatolik yuz berdi", 'urgent');
      if (err.status === 409) loadInitialData();
    } finally {
      setTransferLoading(false);
    }
  };

  const handleMergeAccounts = async () => {
    const { activeOrderRef, fetchTableActiveOrder, label, latestRequestIdRef, loadInitialData, mutationQueueRef, selectionKeyRef, setActiveOrder, setSelectedTable, showToast, tables } = ctx;
    if (!mergePreview || transferLoading || mutationQueueRef.current.pending) return;
    setTransferLoading(true);
    try {
      const payload = Object.fromEntries(['source_order_id', 'target_order_id', 'source_version', 'target_version'].map(key => [key, mergePreview[key]]));
      const swapping = mergePreview.action === 'swap';
      const result = await api.post(`/tables/${mergePreview.source_table_id}/${swapping ? 'swap' : 'merge'}/${mergePreview.target_table_id}`, payload,
        { idempotent: true, headers: mergePreview.key ? { 'Idempotency-Key': mergePreview.key } : undefined });
      const target = tables.find(table => table.id === mergePreview.target_table_id);
      latestRequestIdRef.current += 1;
      selectionKeyRef.current = `table:${mergePreview.target_table_id}`;
      if (target) setSelectedTable(target);
      activeOrderRef.current = result.order || null;
      setActiveOrder(result.order || null);
      if (swapping) await fetchTableActiveOrder(mergePreview.target_table_id);
      setTransferModalOpen(false); setMergePreview(null);
      showToast(label(swapping ? 'Stollar almashtirildi' : 'Hisoblar birlashtirildi'), 'success');
      loadInitialData();
    } catch (error) {
      showToast(error.message, 'urgent');
      if (error.status === 409) { setMergePreview(null); loadInitialData(); }
    } finally { setTransferLoading(false); }
  };

  const openTransfer = () => { setMergePreview(null); setTransferModalOpen(true); };
  return {
    transferZone, setTransferZone, transferModalOpen, setTransferModalOpen, swapMode, setSwapMode,
    transferLoading, mergePreview, setMergePreview, transferDialogRef, handleTransferTable, handleMergeAccounts, openTransfer,
  };
}
