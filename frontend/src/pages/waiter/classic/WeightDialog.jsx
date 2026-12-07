
import React from 'react';
import { isGramsEntry, parseKilograms } from '../../../utils/weightedItem';
import { X } from 'lucide-react';

/** Price and weight of a weighed dish (fish, meat). */
export default function WeightDialog({ pos }) {
  const { getDishName, handleSaveWeight, label, priceValue, savingWeight, setWeightInput, setWeightModalItem, ui, weightDialogRef, weightModalItem, weightValue } = pos;
  return (
    <>
      {weightModalItem && (
        <div className="fixed inset-0 z-[55] flex items-center justify-center p-4 bg-black/80 backdrop-blur-sm animate-in fade-in">
          <div ref={weightDialogRef} role="dialog" aria-modal="true" aria-label={ui("Tortiladigan taom narxi va og‘irligi")} className="bg-slate-900 border-2 border-cyan-600/60 rounded-3xl max-w-md w-full p-5 shadow-2xl max-h-[90dvh] overflow-y-auto">
            <div className="flex items-start justify-between mb-1">
              <div>
                <h3 className="text-base font-black text-white">{label('Narx va og‘irlik')}</h3>
                <p className="text-xs font-bold text-cyan-300 mt-0.5">
                  {getDishName(weightModalItem.menu_item_name) || ui('Taom')}
                </p>
              </div>
              <button
                aria-label={ui("Narx oynasini yopish")}
                disabled={savingWeight}
                onClick={() => setWeightModalItem(null)}
                className="text-slate-400 hover:text-white p-1"
              >
                <X className="w-5 h-5" />
              </button>
            </div>

            <p className="text-xs text-slate-400 mb-3">{label('Narx yoki og‘irlikni yozing — ikkinchisi avtomatik hisoblanadi. Oshxonaga yuborilgandan keyin ham tuzatish mumkin.')}</p>
            {weightModalItem.quantity > 1 && <p className="text-xs text-cyan-200 mb-3">{ui("Summa —")} {weightModalItem.quantity} {ui("ta uchun jami; og‘irlik — bittasi uchun.")}</p>}

            <div className="p-3 rounded-2xl bg-cyan-500/10 border border-cyan-500/30 mb-3">
              <div className="flex justify-between text-xs text-slate-300 font-semibold">
                <span>1 {weightModalItem.unit || ui('kg')} {label("narxi:")}</span>
                <span className="font-mono font-black text-white">
                  {(weightModalItem.unit_price || 0).toLocaleString('uz-UZ')} {label("so'm")}</span>
              </div>
            </div>

            {/* ASOSIY maydon — SUMMA */}
            <label className="block text-xs font-bold text-emerald-400 mb-1.5">{label('Summa (so‘m)')}</label>
            <input
              type="text"
              inputMode="decimal"
              aria-label={ui("Taom summasi")}
              disabled={savingWeight}
              autoFocus
              value={priceValue}
              onChange={event => setWeightInput('price', event.target.value)}
              onKeyDown={(e) => {
                if (e.key === 'Enter') handleSaveWeight();
              }}
              placeholder={label("masalan: 204000")}
              className="w-full p-3.5 rounded-xl bg-slate-950 border-2 border-emerald-600 text-3xl text-white font-mono font-black text-center focus:outline-none focus:border-emerald-400 mb-1"
            />
            {(() => {
              const pr = parseFloat(String(priceValue).replace(',', '.')) || 0;
              if (pr <= 0) return <div className="mb-3" />;
              return (
                <p className="text-center text-sm font-black text-emerald-400 font-mono mb-3">
                  {pr.toLocaleString('uz-UZ', { maximumFractionDigits: 2 })} {label("so'm")}</p>
              );
            })()}

            <label className="block text-xs font-bold text-slate-300 mb-1.5">{label("Og'irlik (")}{weightModalItem.unit || ui('kg')})</label>
            <input
              type="text"
              inputMode="decimal"
              aria-label={ui("Taom og‘irligi")}
              disabled={savingWeight}
              value={weightValue}
              onChange={event => setWeightInput('weight', event.target.value)}
              onKeyDown={(e) => {
                if (e.key === 'Enter') handleSaveWeight();
              }}
              placeholder={ui("masalan: 1,5")}
              className={`w-full p-2.5 rounded-xl bg-slate-950 border border-slate-700 text-base text-slate-200 font-mono font-bold text-center focus:outline-none focus:border-cyan-500 ${isGramsEntry(weightValue) ? 'mb-1' : 'mb-4'}`}
            />
            {isGramsEntry(weightValue) && <p data-testid="weight-grams-reading" className="mb-4 text-center text-sm font-bold text-cyan-200 font-mono">= {parseKilograms(weightValue)} {weightModalItem.unit || ui('kg')}</p>}

            <div className="flex items-center gap-2">
              <button
                disabled={savingWeight}
                onClick={() => setWeightModalItem(null)}
                className="min-h-[44px] px-4 py-2.5 rounded-xl bg-slate-800 hover:bg-slate-700 text-sm font-bold text-slate-300"
              >{label("Keyinroq")}</button>
              <button
                onClick={handleSaveWeight}
                disabled={savingWeight}
                className="min-h-[44px] flex-1 py-2.5 rounded-xl bg-cyan-500 hover:bg-cyan-400 text-slate-950 font-black text-sm disabled:opacity-40 active:scale-95 transition-all flex items-center justify-center"
              >
                {savingWeight ? ui('Saqlanmoqda...') : ui('Saqlash')}
              </button>
            </div>
          </div>
        </div>
      )}
    </>
  );
}
