import { useUiLabel } from '../context/LanguageContext';
import React, { useEffect, useRef, useState } from 'react';
import { createPortal } from 'react-dom';
import api from '../utils/api';
import { useDialogFocus } from '../hooks/useDialogFocus';

export default function StaffCredentialsDialog({ person, canReveal, self = false, onClose, onSaved }) {
  const ui = useUiLabel();
  const [username, setUsername] = useState(person.username);
  const [password, setPassword] = useState('');
  const [visible, setVisible] = useState(false);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState('');
  const [editing, setEditing] = useState(false);
  const [fullName, setFullName] = useState(person.full_name);
  const [confirmation, setConfirmation] = useState('');
  const [revealed, setRevealed] = useState('');
  const [revealUnavailable, setRevealUnavailable] = useState(false);
  const canViewStaff = !self && canReveal && !['admin', 'developer'].includes(person.role);
  const [hasViewablePassword, setHasViewablePassword] = useState(person.has_viewable_credentials);
  useEffect(() => {
    if (!canViewStaff || person.has_viewable_credentials === true) return;
    let open = true;
    api.get('/users/' + person.id).then(staff => {
      if (open) setHasViewablePassword(staff.has_viewable_credentials);
    }).catch(failure => { if (open) setError(failure.message); });
    return () => { open = false; };
  }, [person.id, person.has_viewable_credentials, canViewStaff]);
  const needsStaffConfirmation = canViewStaff && (hasViewablePassword === false || revealUnavailable);
  useEffect(() => {
    if (!revealed) return;
    const hide = () => setRevealed('');
    const timer = setTimeout(hide, 30000);
    window.addEventListener('blur', hide);
    return () => { clearTimeout(timer); window.removeEventListener('blur', hide); };
  }, [revealed]);
  async function reveal(event) {
    event.preventDefault();
    if (lock.current) return;
    lock.current = true;
    setSaving(true); setError('');
    try {
      const result = await api.post(self ? '/users/me/profile/confirm' : '/users/'+person.id+'/credentials/reveal', {admin_password: confirmation});
      setRevealed(self ? confirmation : result.password);
    } catch (failure) {
      if (!self && failure.status === 409) setRevealUnavailable(true);
      else setError(failure.message);
    }
    finally { setConfirmation(''); setSaving(false); lock.current = false; }
  }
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
      if (self) Object.assign(payload, {full_name: fullName.trim(), admin_password: confirmation});
      const updated = await api.patch(self ? '/users/me/profile' : `/users/${person.id}/credentials`, payload);
      onSaved(updated, self && (payload.username !== person.username || !!password));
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
        <h2 id="staff-credentials-title" className="text-xl font-bold">{self ? ui('Mening profilim') : ui('Login va parol')}</h2>
        <p className="mt-2 break-words text-slate-300">{person.full_name}</p>
        {!editing ? <div className="mt-4 space-y-4">
          <dl className="grid grid-cols-[auto_1fr] gap-x-4 gap-y-2">
            <dt>{ui("Login")}</dt><dd className="font-semibold break-all">{person.username}</dd>
            <dt>{ui("Joriy parol")}</dt><dd className="break-all">{needsStaffConfirmation ? ui('Xodim tasdig‘i kerak') : <strong>{revealed || '••••••••'}</strong>}</dd>
          </dl>
          {needsStaffConfirmation && <p className="text-sm text-slate-300">
            {ui("Joriy parolni ko‘rish uchun xodim o‘z profilida ismini bosib, «Adminga ko‘rishga ruxsat berish»ni tasdiqlashi kerak.")}
          </p>}
          {(self || (canViewStaff && !needsStaffConfirmation)) &&
            (revealed ? <button type="button" onClick={() => setRevealed('')} className="underline">{ui("Yashirish")}</button> :
            <form onSubmit={reveal} className="space-y-2">
              <label className="block text-sm">{ui("Admin parolingiz")}<input type="password" required autoComplete="current-password" value={confirmation} onChange={e=>setConfirmation(e.target.value)} className="mt-1 block w-full p-2 rounded bg-slate-800" /></label>
              <button disabled={saving} className="underline">{ui("Joriy parolni ko‘rsatish")}</button>
            </form>)}
          <div className="grid grid-cols-2 gap-3">
            <button type="button" disabled={saving} onClick={close} className="min-h-[44px] rounded-lg bg-slate-700">{ui("Yopish")}</button>
            <button type="button" disabled={saving} onClick={()=>{setEditing(true);setError('');setRevealed('');setConfirmation('');}} className="min-h-[44px] rounded-lg bg-emerald-700 font-semibold">{ui("O‘zgartirish")}</button>
          </div>
        </div> : <form className="mt-4 space-y-4" onSubmit={save}>
          {self && <label className="block">{ui("Ism")}<input required minLength={2} maxLength={100} value={fullName} onChange={e=>setFullName(e.target.value)} className="mt-1 w-full rounded-lg border border-slate-600 bg-slate-800 px-3 py-2" /></label>}
          <label className="block">
            <span className="text-sm font-semibold">{ui("Login")}</span>
            <input autoComplete="off" required minLength={3} maxLength={50} value={username} onChange={event => setUsername(event.target.value)} disabled={saving} className="mt-1 w-full rounded-lg border border-slate-600 bg-slate-800 px-3 py-2" />
          </label>
          <label className="block">
            <span className="text-sm font-semibold">{ui("Yangi parol")}</span>
            <input autoComplete="new-password" type={visible ? 'text' : 'password'} minLength={8} maxLength={100} value={password} onChange={event => setPassword(event.target.value)} disabled={saving} className="mt-1 w-full rounded-lg border border-slate-600 bg-slate-800 px-3 py-2" />
          </label>
          <div className="flex items-center justify-between gap-3">
            <p className="text-xs text-slate-300">{ui("Faqat loginni o‘zgartirish uchun parol maydonini bo‘sh qoldiring.")}</p>
            {password && <button type="button" aria-pressed={visible} onClick={() => setVisible(value => !value)} className="min-h-[44px] shrink-0 px-2 text-sm underline">{visible ? ui('Yashirish') : ui('Ko‘rsatish')}</button>}
          </div>
          {self && <label className="block">{ui("Amaldagi admin paroli")}<input type="password" required autoComplete="current-password" value={confirmation} onChange={e=>setConfirmation(e.target.value)} className="mt-1 w-full rounded-lg bg-slate-800 px-3 py-2" /></label>}
          <div className="grid grid-cols-2 gap-3">
            <button type="button" disabled={saving} onClick={close} className="min-h-[48px] rounded-lg bg-slate-700">{ui("Bekor qilish")}</button>
            <button type="submit" disabled={saving} className="min-h-[48px] rounded-lg bg-emerald-700 font-semibold">{saving ? ui('Saqlanmoqda…') : ui('Saqlash')}</button>
          </div>
        </form>}
        {error && <p role="alert" className="mt-3 text-sm text-red-200">{ui(error)}</p>}
      </section>
    </div>, document.body,
  );
}
