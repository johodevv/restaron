import React, { useMemo, useState } from 'react';
import { ChevronLeft, ChevronRight } from 'lucide-react';
import { useLanguage } from '../../../context/LanguageContext';
import { reportNumber } from './periods';

const locales = { uz: 'uz-Latn', oz: 'uz-Cyrl', ru: 'ru', en: 'en-GB' };

export default function SalesTimeline({ timeline }) {
  const { lang, ui } = useLanguage();
  const [metric, setMetric] = useState('sales_amount');
  const [selected, setSelected] = useState('');
  const { unit, rows } = timeline;
  const format = useMemo(() => new Intl.DateTimeFormat(locales[lang], {
    timeZone: 'Asia/Tashkent',
    ...(unit === 'month' ? { month: 'short', year: 'numeric' }
      : unit === 'hour' ? { day: '2-digit', month: '2-digit', hour: '2-digit', minute: '2-digit', hourCycle: 'h23' }
      : { month: 'short', day: 'numeric' }),
  }), [lang, unit]);
  const peak = rows.reduce((best, row) => row[metric] != null && (!best || Number(row[metric]) > Number(best[metric])) ? row : best, null);
  const maximum = Number(peak?.[metric]) || 1;
  const current = rows.find(row => row.start === selected) || peak || rows[0];
  const index = rows.indexOf(current);
  const value = row => row[metric] == null ? ui('Ma’lumot yo‘q')
    : reportNumber(row[metric]) + ' ' + ui(metric === 'sales_amount' ? 'so‘m' : 'ta');
  const tick = row => format.format(new Date(row.start));
  return <section className="min-w-0 p-4 rounded-xl bg-theme-surface border border-theme-border">
    <div className="flex flex-wrap items-center justify-between gap-2">
      <h3 className="text-lg font-bold">{ui({ hour: 'Soatlar bo‘yicha savdo', day: 'Kunlar bo‘yicha savdo', month: 'Oylar bo‘yicha savdo' }[unit])}</h3>
      <div className="flex flex-wrap gap-1">
        {[['sales_amount', 'Savdo'], ['orders_count', 'Buyurtmalar']].map(([key, name]) =>
          <button type="button" key={key} aria-pressed={key === metric} onClick={() => {setMetric(key); setSelected('');}}
            className="min-h-[44px] px-3 rounded-lg border border-theme-border aria-pressed:bg-emerald-700 aria-pressed:text-white">{ui(name)}</button>)}
      </div>
    </div>
    {rows.some(row => row.orders_count > 0) ? <>
      <div aria-hidden="true" className="flex h-32 items-end gap-px sm:gap-1 mt-3 border-b border-theme-border">
        {rows.map(row => <div key={row.start} onClick={() => setSelected(row.start)}
          title={tick(row) + ' · ' + value(row)} className="flex h-full min-w-0 flex-1 cursor-pointer items-end">
          <span className={'block w-full rounded-t-sm ' + (row[metric] == null ? 'border-t border-dashed border-amber-400' :
            row.start === current.start ? 'bg-emerald-400' : 'bg-emerald-600')}
            style={{ height: Math.max(0, Number(row[metric]) / maximum * 100) + '%', minHeight: Number(row[metric]) > 0 ? 2 : 0 }} />
        </div>)}
      </div>
      <div className="flex justify-between text-xs mt-1 text-theme-muted"><span>{tick(rows[0])}</span>{rows.length > 1 && <span>{tick(rows.at(-1))}</span>}</div>
      <div className="flex items-center justify-between gap-2 mt-3">
        <div aria-live="polite"><span className="block text-xs text-theme-muted">
          {ui(!selected && peak ? (metric==='sales_amount'?'Eng yuqori savdo':'Eng ko‘p buyurtma') : 'Tanlangan vaqt')} · {tick(current)}
        </span><strong className="text-lg tabular-nums">{value(current)}</strong></div>
        <div className="flex shrink-0">
          <button type="button" aria-label={ui('Oldingi vaqt')} disabled={index===0} onClick={()=>setSelected(rows[index-1].start)}
            className="p-3 disabled:opacity-30"><ChevronLeft size={18}/></button>
          <button type="button" aria-label={ui('Keyingi vaqt')} disabled={index===rows.length-1} onClick={()=>setSelected(rows[index+1].start)}
            className="p-3 disabled:opacity-30"><ChevronRight size={18}/></button>
        </div>
      </div>
    </> : <p className="py-4 text-theme-muted">{ui('Bu davrda yopilgan buyurtma yo‘q.')}</p>}
  </section>;
}
