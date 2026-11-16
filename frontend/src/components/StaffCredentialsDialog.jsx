import React, { useRef, useState } from 'react';
import { createPortal } from 'react-dom';
import api from '../utils/api';
import { useDialogFocus } from '../hooks/useDialogFocus';

export default function StaffCredentialsDialog({ person, onClose, onSaved }) {
  const [username, setUsername] = useState(person.username);
  const [password, setPassword] = useState('');
  const [visible, setVisible] = useState(false);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState('');
  const lock = useRef(false);
  const close = () => { if (!lock.current) onClose(); };
  const dialogRef = useDialogFocus(true, close);

  async function save(event) {
    event.preventDefault();
    if (lock.current) return;
    lock.current = true;
    setSaving(true);
    setError('');
    try {
      const payload = { username: username.trim() };
      if (password) payload.new_password = password;
      const updated = await api.patch(`/users/${person.id}/credentials`, payload);
      onSaved(updated);
    } catch (failure) {
      setError(failure.message || 'Kirish ma’lumotlari saqlanmadi.');
    } finally {
      lock.current = false;
      setSaving(false);
    }
  }

  return createPortal(
    <div className="fixed inset-0 z-[90] grid place-items-center bg-black/75 p-4">
      <section ref={dialogRef} role="dialog" aria-modal="true" aria-labelledby="staff-credentials-title" className="scrollable-dialog w-full max-w-md rounded-2xl border border-slate-600 bg-slate-900 p-5 text-white">
        <h2 id="staff-credentials-title" className="text-xl font-bold">Login va parol</h2>
        <p className="mt-2 break-words text-slate-300">{person.full_name}</p>
        <form className="mt-4 space-y-4" onSubmit={save}>
          <label className="block">
            <span className="text-sm font-semibold">Login</span>
            <input autoComplete="off" required minLength={3} maxLength={50} value={username} onChange={event => setUsername(event.target.value)} disabled={saving} className="mt-1 w-full rounded-lg border border-slate-600 bg-slate-800 px-3 py-2" />
          </label>
          <label className="block">
            <span className="text-sm font-semibold">Yangi parol</span>
            <input autoComplete="new-password" type={visible ? 'text' : 'password'} minLength={8} maxLength={100} value={password} onChange={event => setPassword(event.target.value)} disabled={saving} className="mt-1 w-full rounded-lg border border-slate-600 bg-slate-800 px-3 py-2" />
          </label>
          <div className="flex items-center justify-between gap-3">
            <p className="text-xs text-slate-300">Faqat loginni o‘zgartirish uchun parol maydonini bo‘sh qoldiring.</p>
            {password && <button type="button" aria-pressed={visible} onClick={() => setVisible(value => !value)} className="min-h-[44px] shrink-0 px-2 text-sm underline">{visible ? 'Yashirish' : 'Ko‘rsatish'}</button>}
          </div>
          {error && <p role="alert" className="text-sm text-red-200">{error}</p>}
          <div className="grid grid-cols-2 gap-3">
            <button type="button" disabled={saving} onClick={close} className="min-h-[48px] rounded-lg bg-slate-700">Bekor qilish</button>
            <button type="submit" disabled={saving} className="min-h-[48px] rounded-lg bg-emerald-700 font-semibold">{saving ? 'Saqlanmoqda…' : 'Saqlash'}</button>
          </div>
        </form>
      </section>
    </div>, document.body,
  );
}
