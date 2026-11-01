import { useEffect, useRef, useState } from 'react';
import api from '../utils/api';

const defaults = { favorite_menu_ids: [], menu_quantities: true };
export function usePosPreferences(userId, onError, enabled = true) {
  const key = `restaron_pos_preferences:${userId}`;
  const [preferences, setPreferences] = useState(defaults);
  const [ready, setReady] = useState(false);
  const [saving, setSaving] = useState(false);
  const lock = useRef(false);
  const identity = useRef(userId);
  identity.current = userId;
  useEffect(() => {
    let active = true;
    setReady(false);
    if (!enabled) { setPreferences(defaults); return; }
    try { setPreferences(JSON.parse(localStorage.getItem(key)) || defaults); }
    catch { setPreferences(defaults); }
    api.get('/users/me/pos-preferences').then(value => {
      if (!active) return;
      setPreferences(value); setReady(true);
      localStorage.setItem(key, JSON.stringify(value));
    }).catch(() => { if (active) onError('Tez tanlov sozlamalari yuklanmadi. Sahifani yangilab qayta urining.', 'warning'); });
    return () => { active = false; };
  }, [key, enabled]);
  const save = async patch => {
    if (!ready || lock.current) return;
    lock.current = true; setSaving(true);
    const before = preferences;
    setPreferences(previous => ({ ...previous, ...patch }));
    try {
      const value = await api.put('/users/me/pos-preferences', patch);
      if (identity.current !== userId) return;
      setPreferences(value); localStorage.setItem(key, JSON.stringify(value));
    } catch (error) {
      if (identity.current === userId) { setPreferences(before); onError(error.message || 'Sozlama saqlanmadi', 'urgent'); }
    } finally { lock.current = false; setSaving(false); }
  };
  const toggleFavorite = id => {
    const ids = preferences.favorite_menu_ids || [];
    if (!ids.includes(id) && ids.length >= 8) { onError('Tez tanlovga ko‘pi bilan 8 ta taom qo‘shiladi.', 'warning'); return; }
    return save({ favorite_menu_ids: ids.includes(id) ? ids.filter(value => value !== id) : [...ids,id] });
  };
  return { preferences, ready, saving, toggleFavorite, setMenuQuantities: value => save({ menu_quantities: value }) };
}
