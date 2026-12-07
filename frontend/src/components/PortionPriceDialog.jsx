import React, { useState } from 'react';
import { useLanguage } from '../context/LanguageContext';
import { X } from 'lucide-react';
import { portionPrice, portionText } from '../utils/portionPrice';
import { isGramsEntry, isMassUnit, kilogramText } from '../utils/weightedItem';

export default function PortionPriceDialog({ item, label, saving, onSave, onClose }) {
  const { getDishName } = useLanguage();
  const [field, setField] = useState('quantity');
  const [input, setInput] = useState(portionText(item.quantity));
  // Dishes sold by the kilogram accept grams too: "1450" is 1.450 kg.
  const grams = field === 'quantity' && isMassUnit(item.unit) && item.unit && isGramsEntry(input);
  const result = portionPrice(item.unit_price, field, grams ? kilogramText(input) : input);
  function change(nextField, value) {
    setField(nextField);
    setInput(value);
  }
  const inputStyle = 'mt-1 w-full min-h-[44px] px-3 rounded-xl bg-slate-950 border border-slate-700 text-white';
  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-black/75 backdrop-blur-sm">
      <form role="dialog" aria-modal="true" aria-labelledby="portion-title"
        className="scrollable-dialog bg-slate-900 border border-slate-700 rounded-3xl max-w-md w-full p-5 space-y-4 shadow-2xl"
        onSubmit={event => { event.preventDefault(); if (result && !saving) onSave(result); }}>
        <div className="flex items-center justify-between">
          <div><h3 id="portion-title" className="font-black text-white">{getDishName(item.menu_item_name)}</h3>
            <p className="text-sm text-slate-400">{label('Narxi')}: {item.unit_price.toLocaleString()} {label('so‘m')}</p></div>
          <button type="button" aria-label={label('Yopish')} disabled={saving} onClick={onClose} className="p-3"><X size={20}/></button>
        </div>
        <div className="grid grid-cols-4 gap-2">
          {[0.5, 1, 1.5, 2].map(q => <button key={q} type="button" disabled={saving}
            aria-pressed={result?.quantity === q} onClick={() => change('quantity', String(q))}
            className="min-h-[44px] rounded-xl font-bold bg-slate-800 aria-pressed:bg-amber-500 aria-pressed:text-slate-950">{q}</button>)}
        </div>
        <div className="grid grid-cols-2 gap-3">
          <label>{label('Miqdor')}<input inputMode="decimal" className={inputStyle} disabled={saving}
            value={field === 'quantity' ? input : result ? portionText(result.quantity) : ''} onChange={e => change('quantity', e.target.value)}/></label>
          <label>{label('Summa')} ({label('so‘m')})<input inputMode="decimal" className={inputStyle} disabled={saving || !item.unit_price}
            value={field === 'amount' ? input : result?.amount ?? ''} onChange={e => change('amount', e.target.value)}/></label>
        </div>
        {grams && result && <p role="status" className="text-sm font-bold text-cyan-200">= {portionText(result.quantity)} {item.unit}</p>}
        {!result && input && <p role="status" className="text-sm text-amber-300">{label('Miqdor yoki summani tekshiring')}</p>}
        <button disabled={!result || saving} className="w-full min-h-[44px] rounded-xl bg-amber-500 text-slate-950 font-black disabled:opacity-40">
          {label(saving ? 'Saqlanmoqda...' : 'Saqlash')}
        </button>
      </form>
    </div>
  );
}
