import React, { useEffect, useState } from 'react';
import { Check, Plus, RotateCcw, Trash2 } from 'lucide-react';
import api from '../../utils/api';
import { useUiLabel } from '../../context/LanguageContext';

/**
 * AliPos «Причины отмены»: why a dish the kitchen already has may be cancelled. Every change is saved at once —
 * the section sits inside the settings form, so its buttons must never submit it.
 */
export default function CancelReasonsSettings({ restaurantId, active }) {
  const ui = useUiLabel();
  const [reasons, setReasons] = useState(null);
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);
  const [draft, setDraft] = useState({ name: '', write_off: false, comment_required: false });
  const query = restaurantId ? `restaurant_id=${restaurantId}` : '';

  const load = () => api.get(`/cancel-reasons/?include_inactive=true&${query}`)
    .then(list => setReasons(Array.isArray(list) ? list : []))
    .catch(err => setError(err.message || ui('Xatolik')));
  useEffect(() => { if (active) { setError(''); load(); } }, [active, restaurantId]);

  // One change at a time; the list is read again so the screen always shows what the server kept.
  const save = async action => {
    if (busy) return false;
    setBusy(true); setError('');
    try {
      await action();
      await load();
      return true;
    } catch (err) {
      setError(err.message || ui('Xatolik'));
      return false;
    } finally {
      setBusy(false);
    }
  };
  const change = (reason, values) => save(() => api.patch(`/cancel-reasons/${reason.id}`, values));
  const add = async () => {
    const name = draft.name.trim();
    if (name.length < 2) return;
    if (await save(() => api.post(`/cancel-reasons/?${query}`, { ...draft, name }))) {
      setDraft({ name: '', write_off: false, comment_required: false });
    }
  };

  const working = (reasons || []).filter(reason => reason.is_active);
  const removed = (reasons || []).filter(reason => !reason.is_active);

  return <div className="space-y-3" data-testid="cancel-reasons-settings">
    <p className="text-[11px] text-theme-muted">{ui('Oshxonaga yuborilgan taom bekor qilinayotganda ofitsiant shu ro‘yxatdan sabab tanlaydi. O‘zgarishlar darhol saqlanadi.')}</p>
    {error && <p role="alert" className="rounded-xl border border-red-500/40 bg-red-950/60 px-3 py-2 text-xs font-bold text-red-200">{ui(error)}</p>}
    {reasons === null && !error && <p className="text-xs text-theme-muted">{ui('Yuklanmoqda...')}</p>}

    {working.map(reason => <ReasonRow key={`${reason.id}:${reason.name}`} reason={reason} busy={busy} onChange={change} ui={ui}
      onRemove={() => save(() => api.delete(`/cancel-reasons/${reason.id}`))} />)}

    <div className="rounded-xl border border-dashed border-theme-border p-3 space-y-2">
      <div className="flex flex-wrap gap-2">
        <input type="text" value={draft.name} maxLength={120} placeholder={ui('Yangi sabab nomi')} aria-label={ui('Yangi sabab nomi')}
          data-testid="cancel-reason-new" onChange={event => setDraft({ ...draft, name: event.target.value })}
          onKeyDown={event => { if (event.key === 'Enter') { event.preventDefault(); add(); } }}
          className="flex-1 min-w-[12rem] min-h-[44px] px-3 rounded-xl bg-black/30 border border-theme-border text-sm text-white focus:outline-none focus:border-theme-primary" />
        <button type="button" onClick={add} disabled={busy || draft.name.trim().length < 2} data-testid="cancel-reason-add"
          className="min-h-[44px] px-4 rounded-xl bg-theme-primary text-white text-sm font-bold inline-flex items-center gap-1.5 disabled:opacity-40">
          <Plus className="w-4 h-4" />{ui('Qo‘shish')}
        </button>
      </div>
      <Marks value={draft} busy={busy} ui={ui} onChange={values => setDraft({ ...draft, ...values })} />
    </div>

    {removed.length > 0 && <div className="space-y-2">
      <p className="text-xs font-bold text-theme-muted">{ui('Ro‘yxatdan olingan sabablar')}</p>
      {removed.map(reason => <div key={reason.id} className="flex items-center gap-2 rounded-xl border border-theme-border/60 px-3 py-2">
        <span className="flex-1 min-w-0 break-words text-sm text-theme-muted">{reason.name}</span>
        <button type="button" disabled={busy} onClick={() => change(reason, { is_active: true })}
          className="min-h-[40px] px-3 rounded-lg border border-theme-border text-xs font-bold text-theme-muted inline-flex items-center gap-1.5 disabled:opacity-40">
          <RotateCcw className="w-3.5 h-3.5" />{ui('Qaytarish')}
        </button>
      </div>)}
    </div>}
  </div>;
}

function ReasonRow({ reason, busy, onChange, onRemove, ui }) {
  const [name, setName] = useState(reason.name);
  const clean = name.trim();
  const renamed = clean !== reason.name && clean.length >= 2;
  const rename = () => { if (renamed) onChange(reason, { name: clean }); };
  return <div className="rounded-xl border border-theme-border bg-black/20 p-3 space-y-2" data-reason-id={reason.id}>
    <div className="flex gap-2">
      <input type="text" value={name} maxLength={120} aria-label={ui('Sabab nomi')} onChange={event => setName(event.target.value)}
        onKeyDown={event => { if (event.key === 'Enter') { event.preventDefault(); rename(); } }}
        className="flex-1 min-w-0 min-h-[44px] px-3 rounded-xl bg-black/30 border border-theme-border text-sm font-semibold text-white focus:outline-none focus:border-theme-primary" />
      {renamed && <button type="button" disabled={busy} onClick={rename} aria-label={ui('Nomini saqlash')} title={ui('Nomini saqlash')}
        className="min-h-[44px] min-w-[44px] rounded-xl bg-emerald-700 text-white flex items-center justify-center disabled:opacity-40"><Check className="w-4 h-4" /></button>}
      <button type="button" disabled={busy} onClick={onRemove} aria-label={ui('Ro‘yxatdan olish')} title={ui('Ro‘yxatdan olish')}
        className="min-h-[44px] min-w-[44px] rounded-xl border border-theme-border text-rose-300 flex items-center justify-center disabled:opacity-40"><Trash2 className="w-4 h-4" /></button>
    </div>
    <Marks value={reason} busy={busy} ui={ui} onChange={values => onChange(reason, values)} />
  </div>;
}

const MARKS = [['write_off', 'Hisobdan chiqariladi'], ['comment_required', 'Izoh majburiy']];

function Marks({ value, busy, onChange, ui }) {
  return <div className="flex flex-wrap gap-x-5 gap-y-1">
    {MARKS.map(([key, text]) => <label key={key} className="min-h-[36px] inline-flex items-center gap-2 text-xs text-theme-muted">
      <input type="checkbox" className="w-4 h-4" checked={Boolean(value[key])} disabled={busy} data-mark={key} onChange={event => onChange({ [key]: event.target.checked })} />
      {ui(text)}
    </label>)}
  </div>;
}
