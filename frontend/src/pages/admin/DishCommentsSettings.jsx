import React, { useEffect, useState } from 'react';
import { Check, Plus, RotateCcw, Trash2 } from 'lucide-react';
import api from '../../utils/api';
import { useUiLabel } from '../../context/LanguageContext';

const FIELD = 'min-h-[44px] px-3 rounded-xl bg-black/30 border border-theme-border text-sm text-white focus:outline-none focus:border-theme-primary';

/**
 * AliPos «Комментарии»: ready comments the waiter taps on the dish window. Every change is saved at once —
 * the section sits inside the settings form, so its buttons must never submit it.
 */
export default function DishCommentsSettings({ restaurantId, active }) {
  const ui = useUiLabel();
  const [comments, setComments] = useState(null);
  const [categories, setCategories] = useState([]);
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);
  const [draft, setDraft] = useState({ text: '', category_id: null });
  const query = restaurantId ? `restaurant_id=${restaurantId}` : '';

  const load = () => api.get(`/dish-comments/?include_inactive=true&${query}`)
    .then(list => setComments(Array.isArray(list) ? list : []))
    .catch(err => setError(err.message || ui('Xatolik')));
  useEffect(() => {
    if (!active) return;
    setError('');
    load();
    api.get(`/menu/full/${restaurantId}`).then(list => setCategories(Array.isArray(list) ? list : []))
      .catch(err => setError(err.message || ui('Xatolik')));
  }, [active, restaurantId]);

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
  const change = (comment, values) => save(() => api.patch(`/dish-comments/${comment.id}`, values));
  const add = async () => {
    const text = draft.text.trim();
    if (text.length < 2) return;
    // The category stays chosen: several comments for the same dishes are usually typed in a row.
    if (await save(() => api.post(`/dish-comments/?${query}`, { ...draft, text }))) setDraft({ ...draft, text: '' });
  };

  const working = (comments || []).filter(comment => comment.is_active);
  const removed = (comments || []).filter(comment => !comment.is_active);

  return <div className="space-y-3" data-testid="dish-comments-settings">
    <p className="text-[11px] text-theme-muted">{ui('Ofitsiant taom qo‘shayotganda shu izohlarni bosib tanlaydi; matn oshxona chekiga yozilgandek chiqadi. O‘zgarishlar darhol saqlanadi.')}</p>
    {error && <p role="alert" className="rounded-xl border border-red-500/40 bg-red-950/60 px-3 py-2 text-xs font-bold text-red-200">{ui(error)}</p>}
    {comments === null && !error && <p className="text-xs text-theme-muted">{ui('Yuklanmoqda...')}</p>}

    {working.map(comment => <CommentRow key={`${comment.id}:${comment.text}`} comment={comment} categories={categories} busy={busy} onChange={change} ui={ui}
      onRemove={() => save(() => api.delete(`/dish-comments/${comment.id}`))} />)}

    <div className="flex flex-wrap gap-2 rounded-xl border border-dashed border-theme-border p-3">
      <input type="text" value={draft.text} maxLength={60} placeholder={ui('Yangi izoh matni')} aria-label={ui('Yangi izoh matni')}
        data-testid="dish-comment-new" onChange={event => setDraft({ ...draft, text: event.target.value })}
        onKeyDown={event => { if (event.key === 'Enter') { event.preventDefault(); add(); } }}
        className={`flex-1 min-w-[12rem] ${FIELD}`} />
      <CategorySelect value={draft.category_id} categories={categories} busy={busy} ui={ui} onChange={category_id => setDraft({ ...draft, category_id })} />
      <button type="button" onClick={add} disabled={busy || draft.text.trim().length < 2} data-testid="dish-comment-add"
        className="min-h-[44px] px-4 rounded-xl bg-theme-primary text-white text-sm font-bold inline-flex items-center gap-1.5 disabled:opacity-40">
        <Plus className="w-4 h-4" />{ui('Qo‘shish')}
      </button>
    </div>

    {removed.length > 0 && <div className="space-y-2">
      <p className="text-xs font-bold text-theme-muted">{ui('Ro‘yxatdan olingan izohlar')}</p>
      {removed.map(comment => <div key={comment.id} className="flex items-center gap-2 rounded-xl border border-theme-border/60 px-3 py-2">
        <span className="flex-1 min-w-0 break-words text-sm text-theme-muted">{comment.text}</span>
        <button type="button" disabled={busy} onClick={() => change(comment, { is_active: true })}
          className="min-h-[40px] px-3 rounded-lg border border-theme-border text-xs font-bold text-theme-muted inline-flex items-center gap-1.5 disabled:opacity-40">
          <RotateCcw className="w-3.5 h-3.5" />{ui('Qaytarish')}
        </button>
      </div>)}
    </div>}
  </div>;
}

function CommentRow({ comment, categories, busy, onChange, onRemove, ui }) {
  const [text, setText] = useState(comment.text);
  const clean = text.trim();
  const renamed = clean !== comment.text && clean.length >= 2;
  const rename = () => { if (renamed) onChange(comment, { text: clean }); };
  return <div className="flex flex-wrap gap-2 rounded-xl border border-theme-border bg-black/20 p-3" data-comment-id={comment.id}>
    <input type="text" value={text} maxLength={60} aria-label={ui('Izoh matni')} onChange={event => setText(event.target.value)}
      onKeyDown={event => { if (event.key === 'Enter') { event.preventDefault(); rename(); } }}
      className={`flex-1 min-w-[12rem] font-semibold ${FIELD}`} />
    {renamed && <button type="button" disabled={busy} onClick={rename} aria-label={ui('Matnni saqlash')} title={ui('Matnni saqlash')}
      className="min-h-[44px] min-w-[44px] rounded-xl bg-emerald-700 text-white flex items-center justify-center disabled:opacity-40"><Check className="w-4 h-4" /></button>}
    <CategorySelect value={comment.category_id} categories={categories} busy={busy} ui={ui} onChange={category_id => onChange(comment, { category_id })} />
    <button type="button" disabled={busy} onClick={onRemove} aria-label={ui('Ro‘yxatdan olish')} title={ui('Ro‘yxatdan olish')}
      className="min-h-[44px] min-w-[44px] rounded-xl border border-theme-border text-rose-300 flex items-center justify-center disabled:opacity-40"><Trash2 className="w-4 h-4" /></button>
  </div>;
}

/** Empty means every dish; otherwise only the dishes of one category offer the comment. */
function CategorySelect({ value, categories, busy, onChange, ui }) {
  return <select value={value ?? ''} disabled={busy} aria-label={ui('Qaysi taomlarga')} data-field="category"
    onChange={event => onChange(event.target.value ? Number(event.target.value) : null)} className={`max-w-full ${FIELD}`}>
    <option value="">{ui('Barcha taomlar')}</option>
    {categories.map(category => <option key={category.id} value={category.id}>{category.name}</option>)}
  </select>;
}
