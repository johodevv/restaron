
import React from 'react';
import { CheckCircle2, Check } from 'lucide-react';

/** Dishes the kitchen has finished. */
export default function ReadyScreen({ pos }) {
  const { allItems, getLocalizedName, handleDeliverOrder, label, readyOrders, setActiveTab, ui } = pos;
  return (
        <div className="max-w-4xl mx-auto p-6 flex-1 min-h-0 overflow-y-auto w-full">
          <div className="flex items-center justify-between mb-4">
            <h2 className="text-lg font-bold text-white flex items-center gap-2">
              <CheckCircle2 className="w-5 h-5 text-emerald-400" />
              <span>{label("Oshxonadan tayyor bo'lgan buyurtmalar (")}{readyOrders.length})</span>
            </h2>
            <button
              onClick={() => setActiveTab('pos')}
              className="min-h-[44px] px-3 py-2 text-sm text-slate-400 hover:text-white underline flex items-center"
            >{label("← POS Ekraniga qaytish")}</button>
          </div>

          {readyOrders.length === 0 ? (
            <div className="p-12 text-center bg-slate-900/60 rounded-3xl border border-slate-800 text-slate-400">
              <p className="font-bold text-white text-base">{label("Hozirda oshxonada tayyor buyurtma yo'q")}</p>
            </div>
          ) : (
            <div className="grid gap-3">
              {readyOrders.map((ord) => (
                <div
                  key={ord.id}
                  className="p-5 rounded-2xl bg-slate-900 border border-emerald-500/40 flex items-center justify-between shadow-xl"
                >
                  <div>
                    <div className="flex items-center gap-2">
                      <span className="px-2.5 py-1 rounded-lg bg-emerald-500/20 text-emerald-400 font-mono text-sm font-black">
                        {ord.order_number}
                      </span>
                      <span className="text-base font-extrabold text-white">{label("Stol #")}{ord.table_number || ord.table_id} {ord.room ? `(${ord.room})` : ''}
                      </span>
                    </div>
                    <div className="mt-2 text-sm text-slate-300">
                      {(ord.items || []).map((it) => (
                        <span key={it.id} className="mr-3 font-medium">
                          {getLocalizedName(allItems.find(item => item.id === it.menu_item_id) || {name: it.menu_item_name}) || ui('Taom')}{label("x")}{it.quantity}
                        </span>
                      ))}
                    </div>
                  </div>

                  <button
                    onClick={() => handleDeliverOrder(ord.id)}
                    className="min-h-[44px] px-5 py-2.5 rounded-xl bg-emerald-500 hover:bg-emerald-400 text-slate-950 font-black text-sm shadow-lg shadow-emerald-500/30 transition-all active:scale-95 flex items-center gap-2"
                  >
                    <Check className="w-4 h-4 stroke-[3]" />
                    <span>{label("Yetkazib berdim")}</span>
                  </button>
                </div>
              ))}
            </div>
          )}
        </div>
  );
}
