import React, { useEffect, useState } from 'react';
import api from '../../utils/api';
import { useWebSocket } from '../../context/WebSocketContext';
import {useReportPeriod} from './reports/ReportPeriodContext';

const pageSize = 20;
export default function KitchenCancellationsTab({ restaurantId }) {
  const { addEventListener } = useWebSocket();
  const period=useReportPeriod();
  const [rows, setRows] = useState([]);
  const [offset, setOffset] = useState(0);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [revision, setRevision] = useState(0);
  useEffect(() => {
    let disposed = false;
    setLoading(true); setError('');
    api.get(`/audit-logs/kitchen-cancellations?${new URLSearchParams({restaurant_id:restaurantId,limit:pageSize,offset,...(period.shared?{from_at:period.range.from,to_at:period.range.to}:{})})}`)
      .then(data => { if (!disposed) setRows(data); })
      .catch(failure => { if (!disposed) setError(failure.message); })
      .finally(() => { if (!disposed) setLoading(false); });
    return () => { disposed = true; };
  }, [restaurantId, offset, revision, period.range.from,period.range.to,period.revision]);
  useEffect(()=>setOffset(0),[period.range.from,period.range.to]);
  useEffect(() => {
    const refresh = () => setRevision(value => value + 1);
    const unsubscribe = addEventListener('kitchen_item_cancelled', refresh);
    window.addEventListener('restaron:ws-open', refresh);
    return () => { unsubscribe(); window.removeEventListener('restaron:ws-open', refresh); };
  }, [addEventListener]);
  return <section className="space-y-4" data-testid="kitchen-cancellations">
    <div className="flex flex-wrap items-center justify-between gap-3">
      <div><h2 className="text-xl font-bold">Taom bekor qilishlar</h2>
        <p className="text-sm text-slate-400">Ofitsiantlar oshxonaga yuborilgan taomni o‘chirgan yoki kamaytirgan holatlar.</p></div>
      <button type="button" onClick={() => setRevision(value => value + 1)} className="min-h-[44px] px-4 rounded-xl border border-slate-600">Yangilash</button>
    </div>
    {error && <p role="alert" className="text-red-300">{error}</p>}
    {loading && <p role="status">Yuklanmoqda...</p>}
    {!loading && !error && !rows.length && <p>Bekor qilishlar yo‘q.</p>}
    {!error && rows.map(row => <article key={row.id} className="p-4 rounded-2xl border border-amber-700/60 bg-slate-800 space-y-2">
      <div className="flex flex-wrap justify-between gap-2"><strong>{row.user_name || 'Ofitsiant'}</strong>
        <time className="text-sm text-slate-300">{new Date(row.created_at).toLocaleString('uz-UZ', { timeZone: 'Asia/Tashkent' })}</time></div>
      <p className="font-bold">{row.details?.dish_name || 'Taom'} — {row.details?.cancelled_qty ?? '—'} porsiya bekor qilindi</p>
      <p className="text-sm text-slate-300">Stol: {row.details?.table ?? 'Stolsiz buyurtma'} · Buyurtma: #{row.details?.order_id}</p>
      {row.details?.new_qty != null && <p className="text-sm">Qolgan miqdor: {row.details.new_qty}</p>}
    </article>)}
    <div className="flex items-center gap-3">
      <button type="button" disabled={loading || offset === 0} onClick={() => setOffset(value => Math.max(0, value-pageSize))} className="min-h-[44px] px-4 rounded-xl border border-slate-600 disabled:opacity-40">Oldingi</button>
      <span>{offset/pageSize+1}</span>
      <button type="button" disabled={loading || rows.length < pageSize} onClick={() => setOffset(value => value+pageSize)} className="min-h-[44px] px-4 rounded-xl border border-slate-600 disabled:opacity-40">Keyingi</button>
    </div>
  </section>;
}
