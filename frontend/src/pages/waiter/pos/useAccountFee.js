
import React, { useState, useEffect, useRef } from 'react';
import api from '../../../utils/api';
import { latestOrder } from '../../../utils/orderSync';

/** Admin till only: service % of a table bill, delivery fee of a delivery order. */
export function useAccountFee(ctx, activeOrder) {
  const [feeEditor, setFeeEditor] = useState(null);
  const [feeValue, setFeeValue] = useState('');
  const [feeMode, setFeeMode] = useState('none');
  const [draftDeliveryFee, setDraftDeliveryFee] = useState(null);
  const [feeError, setFeeError] = useState('');
  const [savingFee, setSavingFee] = useState(false);
  const feeSaveLock = useRef(false);
  useEffect(() => { setFeeEditor(null); setFeeError(''); }, [activeOrder?.id]);

  const openAccountFee = async () => {
    const { activeOrderRef, modeSwitchBusy, mutationQueueRef, orderType, restaurantId, selectionKeyRef, sendingToKitchen, showToast } = ctx;
    if (modeSwitchBusy || sendingToKitchen || mutationQueueRef.current.pending) return;
    const order = activeOrderRef.current;
    const delivery = orderType === 'delivery';
    const scope = selectionKeyRef.current;
    let tariff = draftDeliveryFee;
    if (delivery && !order && !tariff) {
      setSavingFee(true);
      try {
        const restaurant = await api.get(`/restaurants/${restaurantId}`);
        if (selectionKeyRef.current !== scope) return;
        tariff = { mode: restaurant.settings?.delivery_fee_mode || 'none', value: restaurant.settings?.delivery_fee_value || 0 };
      } catch (error) {
        showToast(error.message || 'Dastavka tarifini yuklab bo‘lmadi', 'urgent');
        return;
      } finally { setSavingFee(false); }
    }
    if (delivery) {
      const mode = order?.delivery_fee_mode || tariff?.mode || 'none';
      setFeeMode(mode);
      setFeeValue(String(order ? (mode === 'fixed' ? order.service_fee_fixed : order.service_fee_percent) ?? 0 : tariff?.value ?? 0));
    } else setFeeValue(String(order?.service_fee_percent ?? 0));
    setFeeEditor({ id: order?.id, version: order?.version, delivery });
    setFeeError('');
  };

  const saveAccountFee = async event => {
    const { activeOrderRef, mutationQueueRef, selectionKeyRef, setActiveOrder } = ctx;
    event.preventDefault();
    if (!feeEditor || feeSaveLock.current || mutationQueueRef.current.pending) return;
    const text = feeEditor.delivery && feeMode === 'none' ? '0' : feeValue.trim().replace(',', '.');
    const value = Number(text);
    const fixed = feeEditor.delivery && feeMode === 'fixed';
    const limit = fixed ? 10_000_000_000 : 100;
    if (!/^\d+(\.\d{1,2})?$/.test(text) || !Number.isFinite(value) || value > limit) {
      setFeeError(fixed ? '0–10 000 000 000 oralig‘ida summa kiriting.' : '0–100 oralig‘ida foiz kiriting.'); return;
    }
    if (feeEditor.delivery && !feeEditor.id) {
      setDraftDeliveryFee({ mode: feeMode, value }); setFeeEditor(null); setFeeError(''); return;
    }
    feeSaveLock.current = true; setSavingFee(true); setFeeError('');
    const scope = selectionKeyRef.current;
    try {
      const endpoint = feeEditor.delivery ? 'delivery-fee' : 'service-fee';
      const payload = feeEditor.delivery ? { mode: feeMode, value } : { percent: value };
      const fresh = await api.patch(`/orders/${feeEditor.id}/${endpoint}`, { ...payload, expected_version: feeEditor.version });
      if (selectionKeyRef.current === scope) {
        const next = latestOrder(activeOrderRef.current, fresh);
        activeOrderRef.current = next; setActiveOrder(next); setFeeEditor(null);
      }
    } catch (error) {
      setFeeError(error.message);
      if (error.status === 409) {
        try {
          const fresh = await api.get(`/orders/${feeEditor.id}`);
          if (selectionKeyRef.current === scope) {
            activeOrderRef.current = fresh; setActiveOrder(fresh);
            setFeeEditor(previous => ({ ...previous, id: fresh.id, version: fresh.version }));
          }
        } catch (_) { /* Keep the error and editor visible for a deliberate retry. */ }
      }
    } finally { feeSaveLock.current = false; setSavingFee(false); }
  };

  const resetFeeEditor = () => { setFeeEditor(null); setFeeError(''); };
  return {
    feeEditor, setFeeEditor, feeValue, setFeeValue, feeMode, setFeeMode, draftDeliveryFee, setDraftDeliveryFee,
    feeError, savingFee, feeSaveLock, openAccountFee, saveAccountFee, resetFeeEditor,
  };
}
