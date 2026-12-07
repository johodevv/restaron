import { useUiLabel } from '../../context/LanguageContext';
import React, { useEffect, useState } from 'react';
import api from '../../utils/api';
import { useWebSocket } from '../../context/WebSocketContext';
import {useReportPeriod} from './reports/ReportPeriodContext';

const pageSize = 100;
export default function KitchenCancellationsTab({ restaurantId, reportPeriod, onRefresh }) {
  const ui = useUiLabel();
  const { addEventListener } = useWebSocket();
  const sharedPeriod=useReportPeriod();
  const period=reportPeriod || sharedPeriod;
  const [rows, setRows] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [revision, setRevision] = useState(0);
  const refresh = () => onRefresh ? onRefresh() : setRevision(value => value + 1);
  useEffect(() => {
    if (period.shared && !period.range) { setRows([]); setLoading(false); setError(''); return; }
    let disposed = false;
    setLoading(true); setError('');
    async function load() {
      const events = new Map();
      try {
        for (let offset = 0; !disposed; offset += pageSize) {
          const params = new URLSearchParams({ restaurant_id: restaurantId, limit: pageSize, offset });
          if (period.shared) { params.set('from_at', period.range.from); params.set('to_at', period.range.to); }
          const page = await api.get('/audit-logs/kitchen-cancellations?' + params);
          for (const row of page) events.set(row.id, row);
          if (page.length < pageSize) break;
        }
        if (!disposed) setRows([...events.values()]);
      } catch (failure) {
        if (!disposed) setError(failure.message);
      } finally {
        if (!disposed) setLoading(false);
      }
    }
    setRows([]);
    load();
    return () => { disposed = true; };
  }, [restaurantId, period.shared, revision, period.range?.from,period.range?.to,period.revision]);
  useEffect(() => {
    const refresh = () => onRefresh ? onRefresh() : setRevision(value => value + 1);
    const unsubscribe = addEventListener('kitchen_item_cancelled', refresh);
    window.addEventListener('restaron:ws-open', refresh);
    return () => { unsubscribe(); window.removeEventListener('restaron:ws-open', refresh); };
  }, [addEventListener, onRefresh]);
  if (period.shared && !period.range) return null;
  const days = new Map();
  for (const row of rows) {
    const day = new Date(row.created_at).toLocaleDateString('uz-UZ', {timeZone:'Asia/Tashkent'});
    if (!days.has(day)) days.set(day, new Map());
    const employees = days.get(day);
    const key = row.user_id ?? row.user_name;
    if (!employees.has(key)) employees.set(key, []);
    employees.get(key).push(row);
  }
  return <section className="space-y-4" data-testid="kitchen-cancellations">
    <div className="flex flex-wrap items-center justify-between gap-3">
      <div><h2 className="text-xl font-bold">{ui("Taom bekor qilishlar")}</h2>
        <p className="text-sm text-slate-400">{ui("Ofitsiantlar oshxonaga yuborilgan taomni o‘chirgan yoki kamaytirgan holatlar.")}</p></div>
      <button type="button" onClick={refresh} className="min-h-[44px] px-4 rounded-xl border border-slate-600">{ui("Yangilash")}</button>
    </div>
    {error && <p role="alert" className="text-red-300">{ui(error)}</p>}
    {loading && <p role="status">{ui("Yuklanmoqda...")}</p>}
    {!loading && !error && !rows.length && <p>{ui("Bekor qilishlar yo‘q.")}</p>}
    {!error && Array.from(days, ([day, employees]) => <details key={day} className="p-3 border rounded-xl">
      <summary className="cursor-pointer font-bold">{day}</summary>
      {Array.from(employees, ([key, events]) => <details key={key} className="mt-2 p-2">
        <summary className="cursor-pointer">{events[0].user_name || ui('Ismi qayd etilmagan')} · {events.length} {ui("amal")}</summary>
        {events.map(row => <article key={row.id} className="p-4 rounded-2xl border border-amber-700/60 bg-slate-800 space-y-2">
      <div className="flex flex-wrap justify-between gap-2"><strong>{row.user_name || ui('Ofitsiant')}</strong>
        <time className="text-sm text-slate-300">{new Date(row.created_at).toLocaleString('uz-UZ', { timeZone: 'Asia/Tashkent' })}</time></div>
      <p className="font-bold">{row.details?.dish_name || ui('Taom')} — {row.details?.cancelled_qty ?? '—'} {ui("porsiya bekor qilindi")}</p>
      <p className="text-sm text-slate-300">{ui("Stol:")} {row.details?.table ?? ui('Stolsiz buyurtma')} {ui("· Buyurtma: #")}{row.details?.order_id}</p>
      {row.details?.new_qty != null && <p className="text-sm">{ui("Qolgan miqdor:")} {row.details.new_qty}</p>}
    </article>)}
      </details>)}
    </details>)}
  </section>;
}
