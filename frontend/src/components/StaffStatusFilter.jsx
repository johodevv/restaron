import { useUiLabel } from '../context/LanguageContext';
import React from 'react';

export const staffStatuses = {
  active: 'Faol',
  paused: 'Vaqtincha nofaol',
  dismissed: 'Bo‘shatilgan',
  all: 'Barchasi',
};

export default function StaffStatusFilter({ value, onChange }) {
  const ui = useUiLabel();
  return <label className="inline-flex flex-wrap items-center gap-2 text-sm text-theme-muted">
    {ui("Xodim holati")}
    <select value={value} onChange={event => onChange(event.target.value)}
      className="px-3 py-2 rounded-xl bg-theme-surface border border-theme-border text-white">
      {Object.entries(staffStatuses).map(([status, label]) => <option key={status} value={status}>{ui(label)}</option>)}
    </select>
  </label>;
}
