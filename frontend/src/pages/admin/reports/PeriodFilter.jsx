import React, { useState } from 'react';
import { PERIODS, periodRange, customPeriod } from './periods';

export default function PeriodFilter({range,onChange}) {
  const [preset,setPreset]=useState('24h');
  const [from,setFrom]=useState(range.from.slice(0,19));
  const [to,setTo]=useState(range.to.slice(0,19));
  const [error,setError]=useState('');
  const select = key => {
    const next=periodRange(key);
    setPreset(key); setError(''); setFrom(next.from.slice(0,19)); setTo(next.to.slice(0,19)); onChange(next);
  };
  return <section aria-label="Hisobot davri" className="p-4 rounded-2xl border border-theme-border bg-theme-surface space-y-3">
    <p className="text-sm text-theme-muted">Asia/Tashkent (UTC+5). Boshlanish kiradi, tugash kirmaydi. Shu hafta va shu oy — hozirgacha.</p>
    <div className="flex flex-wrap gap-2">{PERIODS.map(([key,label])=><button key={key} type="button" aria-pressed={preset===key} onClick={()=>select(key)} className={`px-3 py-2 rounded-lg border ${preset===key?'border-theme-primary text-theme-primary':'border-theme-border text-theme-muted'}`}>{label}</button>)}</div>
    <form onSubmit={event=>{event.preventDefault();try {onChange(customPeriod(from,to));setPreset('custom');setError('');}catch(err){setError(err.message);}}} className="flex flex-wrap items-end gap-3">
      <label className="text-sm text-theme-muted">Boshlanish<input aria-label="Boshlanish" type="datetime-local" step="1" required value={from} onChange={event=>setFrom(event.target.value)} className="block bg-theme-surface border border-theme-border rounded p-2 text-white" /></label>
      <label className="text-sm text-theme-muted">Tugash (kirmaydi)<input aria-label="Tugash" type="datetime-local" step="1" required value={to} onChange={event=>setTo(event.target.value)} className="block bg-theme-surface border border-theme-border rounded p-2 text-white" /></label>
      <button className="px-4 py-2 rounded border border-theme-primary text-theme-primary">Davrni qo‘llash</button>
    </form>
    {error && <p role="alert" className="text-red-300">{error}</p>}
    <p className="text-xs text-theme-muted">Amaldagi davr: {range.from.slice(0,19).replace('T',' ')} — {range.to.slice(0,19).replace('T',' ')}</p>
  </section>;
}
