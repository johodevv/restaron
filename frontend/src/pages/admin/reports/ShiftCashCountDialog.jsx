import { useUiLabel } from '../../../context/LanguageContext';
import React,{useState} from 'react';
import {createPortal} from 'react-dom';
import api from '../../../utils/api';
import {useDialogFocus} from '../../../hooks/useDialogFocus';
import {reportNumber,shiftLabel} from './periods';

export default function ShiftCashCountDialog({row,onClose,onSaved}) {
  const ui = useUiLabel();
  const [values,setValues]=useState({opening_cash:'',counted_cash:'',other_cash_in:'0',other_cash_out:'0'});
  const [error,setError]=useState(''),[busy,setBusy]=useState(false);
  const ref=useDialogFocus(true,()=>{if(!busy)onClose();});
  const amount=value=>Number(value.replace(',','.'));
  const expected=amount(values.opening_cash)+Number(row.cash_amount)+amount(values.other_cash_in)-amount(values.other_cash_out);
  async function save(e){
    e.preventDefault();if(busy)return;
    const payload=Object.fromEntries(Object.entries(values).map(([k,v])=>[k,Number(v.replace(',','.'))]));
    if(Object.values(values).some(v=>!/^\d+(?:[.,]\d{1,2})?$/.test(v))||Object.values(payload).some(v=>!Number.isFinite(v)||v<0||v>10_000_000_000)){setError('Summalarni 0 yoki musbat son bilan kiriting.');return;}
    setBusy(true);setError('');
    try{await api.post('/stats/shifts/'+row.id+'/cash-count',payload);onSaved();}catch(e){setError(e.message);}finally{setBusy(false);}
  }
  return createPortal(<div className="fixed inset-0 z-[90] bg-black/75 flex items-center justify-center p-3"><section ref={ref} role="dialog" aria-modal="true" aria-label={ui("Kassani sanash")} className="w-full max-w-lg max-h-[90dvh] overflow-y-auto p-4 space-y-4 rounded-2xl bg-slate-900 text-white border border-slate-600">
    <h2 className="text-xl font-bold">{ui("Kassani sanash ·")} {shiftLabel(row.name)}</h2>
    <p className="text-sm text-slate-300">{ui("Boshlang‘ich kassa + dasturdagi naqd harakat + qo‘shimcha kirim − qo‘shimcha chiqim = kutilgan naqd. Qo‘shimcha summalarga dasturda avval qayd qilingan to‘lov yoki avansni qayta kiritmang.")}</p>
    <p>{ui("Dasturdagi naqd harakat:")} <strong>{reportNumber(row.cash_amount)} {ui("so‘m")}</strong></p>
    <form onSubmit={save} className="space-y-3">{[['opening_cash','Smena boshidagi naqd'],['other_cash_in','Qayd etilmagan qo‘shimcha kirim'],['other_cash_out','Qayd etilmagan qo‘shimcha chiqim'],['counted_cash','Haqiqiy sanalgan naqd']].map(([key,title])=><label key={key} className="block text-sm">{ui(title)}<input required inputMode="decimal" disabled={busy} value={values[key]} onChange={e=>setValues(v=>({...v,[key]:e.target.value}))} className="block w-full mt-1 min-h-[44px] p-2 bg-slate-800 border border-slate-600 rounded-lg" /></label>)}
      <p>{ui("Kutilgan naqd:")} {Number.isFinite(expected)?reportNumber(expected):'—'} {ui("so‘m")}</p>
      <p className="text-xs text-amber-200">{ui("Sanoq bir marta saqlanadi; kim va qachon kiritgani tarixda qoladi.")}</p>
      {error&&<p role="alert" className="text-red-300">{ui(error)}</p>}
      <div className="flex gap-3"><button disabled={busy} className="min-h-[44px] px-4 rounded-lg bg-emerald-700">{busy?ui('Saqlanmoqda...'):ui('Sanoqni saqlash')}</button><button type="button" disabled={busy} onClick={onClose} className="min-h-[44px] px-4 border rounded-lg">{ui("Bekor qilish")}</button></div>
    </form>
  </section></div>,document.body);
}
