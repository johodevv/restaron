import { useUiLabel } from '../../../context/LanguageContext';
import React, { useState, useEffect } from 'react';
import { PERIODS, periodRange, customPeriod } from './periods';

export default function PeriodFilter({range,onChange,preset:controlledPreset,compact=false}) {
  const ui = useUiLabel();
  const [localPreset,setPreset]=useState('24h');
  const preset=controlledPreset||localPreset;
  const [from,setFrom]=useState(range.from.slice(0,19));
  const [to,setTo]=useState(range.to.slice(0,19));
  const [error,setError]=useState('');
  useEffect(()=>{setFrom(range.from.slice(0,19));setTo(range.to.slice(0,19));},[range.from,range.to]);
  const select = key => {
    const next=periodRange(key);
    setPreset(key); setError(''); setFrom(next.from.slice(0,19)); setTo(next.to.slice(0,19)); onChange(next,key);
  };
  return <section aria-label={ui("Hisobot davri")} className="p-4 rounded-2xl border border-theme-border bg-theme-surface space-y-3">
    <p className="text-xs text-theme-muted">{ui("Toshkent vaqti · Asia/Tashkent (UTC+5). Shu hafta va shu oy — hozirgacha.")}</p>
    <div className="flex gap-2 overflow-x-auto pb-1">{PERIODS.map(([key,label])=><button key={key} type="button" aria-pressed={preset===key} onClick={()=>select(key)} className={`min-h-[44px] shrink-0 px-3 py-2 rounded-lg border ${preset===key?'border-theme-primary text-theme-primary':'border-theme-border text-theme-muted'}`}>{ui(label)}</button>)}</div>
    <details open={compact?undefined:true}><summary className="cursor-pointer text-sm min-h-[32px]">{ui("Sana va vaqtni tanlash")}</summary>
    <form onSubmit={event=>{event.preventDefault();try {onChange(customPeriod(from,to),'custom');setPreset('custom');setError('');}catch(err){setError(err.message);}}} className="flex flex-wrap items-end gap-3">
      <label className="text-sm text-theme-muted">{ui("Boshlanish")}<input aria-label={ui("Boshlanish")} type="datetime-local" step="1" required value={from} onChange={event=>setFrom(event.target.value)} className="block bg-theme-surface border border-theme-border rounded p-2 text-white" /></label>
      <label className="text-sm text-theme-muted">{ui("Tugash (kirmaydi)")}<input aria-label={ui("Tugash")} type="datetime-local" step="1" required value={to} onChange={event=>setTo(event.target.value)} className="block bg-theme-surface border border-theme-border rounded p-2 text-white" /></label>
      <button className="px-4 py-2 rounded border border-theme-primary text-theme-primary">{ui("Davrni qo‘llash")}</button>
    </form></details>
    {error && <p role="alert" className="text-red-300">{ui(error)}</p>}
    <p className="text-xs text-theme-muted">{ui("Amaldagi davr:")} {range.from.slice(0,19).replace('T',' ')} — {range.to.slice(0,19).replace('T',' ')}</p>
  </section>;
}
