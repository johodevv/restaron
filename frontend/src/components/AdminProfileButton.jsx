import { useUiLabel } from '../context/LanguageContext';
import React, { useState } from 'react';
import { useAuth } from '../context/AuthContext';
import StaffCredentialsDialog from './StaffCredentialsDialog';
import ShareOwnPasswordDialog from './ShareOwnPasswordDialog';

export default function AdminProfileButton({ children, className }) {
  const ui = useUiLabel();
  const { user, updateOwnProfile, closeSession } = useAuth();
  const [open, setOpen] = useState(false);
  const isStaff = ['waiter', 'chef', 'cashier'].includes(user?.role);
  if (!isStaff && user?.role !== 'admin') return <div className={className}>{children}</div>;
  return <>
    <button type="button" aria-label={ui("Mening profilim")} onClick={() => setOpen(true)} className={className}>{children}</button>
    {open && isStaff && <ShareOwnPasswordDialog person={user} onClose={() => setOpen(false)} />}
    {open && !isStaff && <StaffCredentialsDialog self person={user} onClose={() => setOpen(false)} onSaved={(updated, credentialsChanged) => {
      setOpen(false);
      if (credentialsChanged) closeSession();
      else updateOwnProfile(updated);
    }} />}
  </>;
}
