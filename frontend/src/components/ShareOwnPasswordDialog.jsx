import { useUiLabel } from '../context/LanguageContext';
import React, { useState } from 'react';
import { createPortal } from 'react-dom';
import { useDialogFocus } from '../hooks/useDialogFocus';
import api from '../utils/api';

export default function ShareOwnPasswordDialog({ person, onClose }) {
  const ui = useUiLabel();
  const [password, setPassword] = useState('');
  const [saving, setSaving] = useState(false);
  const [saved, setSaved] = useState(false);
  const [error, setError] = useState('');
  const dialogRef = useDialogFocus(true, () => { if (!saving) onClose(); });

  async function share(event) {
    event.preventDefault();
    if (saving) return;
    setSaving(true);
    setError('');
    try {
      await api.post('/users/me/credentials/share', { current_password: password });
      setSaved(true);
    } catch (failure) {
      setError(failure.message);
    } finally {
      setPassword('');
      setSaving(false);
    }
  }

  return createPortal(
    <div className="fixed inset-0 z-[90] grid place-items-center bg-black/75 p-4">
      <section ref={dialogRef} role="dialog" aria-modal="true" aria-labelledby="share-password-title" className="w-full max-w-md space-y-4 rounded-2xl border border-slate-600 bg-slate-900 p-5 text-white">
        <h2 id="share-password-title" className="text-xl font-bold">{person.full_name} · {person.username}</h2>
        {saved ? <p role="status">{ui("Saqlandi. Endi restoran administratori joriy parolingizni ko‘ra oladi.")}</p> :
          <form className="space-y-3" onSubmit={share}>
            <p>{ui("Restoran administratori parolingizni ko‘rishiga ruxsat berish uchun joriy parolingizni kiriting.")}</p>
            <label className="block">{ui("Joriy parolingiz")}
              <input autoComplete="current-password" required type="password" value={password} onChange={event => setPassword(event.target.value)} className="mt-1 block w-full rounded bg-slate-800 p-2" />
            </label>
            <button disabled={saving} type="submit" className="min-h-[44px] rounded-lg bg-emerald-700 px-4">{ui("Adminga ko‘rishga ruxsat berish")}</button>
          </form>}
        {error && <p role="alert" className="text-red-200">{ui(error)}</p>}
        <button type="button" disabled={saving} onClick={onClose} className="min-h-[44px] px-2 underline">{ui("Yopish")}</button>
      </section>
    </div>, document.body
  );
}
