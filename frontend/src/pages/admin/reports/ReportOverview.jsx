import React,{useEffect,useState} from 'react';
import api from '../../../utils/api';
import {useReportPeriod} from './ReportPeriodContext';
import {comparisonRange,reportNumber,changePercent} from './periods';
import ReportOrdersDialog from './ReportOrdersDialog';

export default function ReportOverview({restaurantId,onReport}) {
  const {range,preset,compare,revision,setReportKind}=useReportPeriod();
  const showReport=kind=>{setReportKind?.(kind);onReport(kind);};
  const [data,setData]=useState(null),[error,setError]=useState(''),[ids,setIds]=useState(null);
  useEffect(()=>{
    let active=true;setData(null);setError('');
    const q=new URLSearchParams({restaurant_id:restaurantId,from_at:range.from,to_at:range.to});
    if(compare){const previous=comparisonRange(preset,range);q.set('compare_from',previous.from);q.set('compare_to',previous.to);}
    api.get('/stats/report-overview?'+q).then(d=>{if(active)setData(d);}).catch(e=>{if(active)setError(e.message);});
    return()=>{active=false;};
  },[restaurantId,range.from,range.to,preset,compare,revision]);
  if(error)return <p role="alert" className="text-red-300">{error}</p>;
  if(!data)return <p role="status">Xulosa yuklanmoqda...</p>;
  const values=data.current.totals,previous=data.previous?.totals;
  const cards=[['sales_amount','To‘langan savdo',values.sales_amount],['received_amount','Kelib tushgan pul',values.received_amount],['orders_count','Yopilgan buyurtmalar',values.orders_count],['average_check','O‘rtacha chek',values.average_check],['cash_received','Naqd tushum',values.cash_received],['card_received','Karta tushumi',values.card_received],['click_received','Click tushumi',values.click_received],['new_debt_amount','Qarzga savdo',values.new_debt_amount],['discount_amount','Chegirmalar',values.discount_amount],['service_amount','Xizmat va dastavka ustamasi',values.service_amount]];
  return <section aria-label="Savdo xulosasi" className="space-y-4">
    <div className="flex flex-wrap items-end justify-between gap-2"><h2 className="text-2xl font-bold">Xulosa</h2><p className="text-xs text-theme-muted">Yangilangan: {new Date(data.updated_at).toLocaleString('uz-UZ',{timeZone:'Asia/Tashkent'})}</p></div>
    <p className="text-sm text-theme-muted">Savdo — yopilgan hisoblar. Kelib tushgan pulga qarz qaytishi va olingan avans ham kiradi.</p>
    {data.previous&&<p className="text-sm text-theme-muted">Taqqoslash: {data.previous.period.from_at.slice(0,19).replace('T',' ')} — {data.previous.period.to_at.slice(0,19).replace('T',' ')}</p>}
    <div className="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-4 gap-3">{cards.map(([key,title,value])=>{
      const delta=changePercent(value,previous?.[key]);
      return <button key={key} onClick={()=>showReport(key.endsWith('_received')||key==='received_amount'?'payments':key==='service_amount'?'services':key==='discount_amount'?'discounts':key==='new_debt_amount'?'debts':'orders')} className="p-4 rounded-2xl border border-theme-border bg-theme-surface text-left min-h-[104px]">
        <span className="block text-sm text-theme-muted">{title}</span><strong className="block mt-2 text-2xl tabular-nums">{reportNumber(value)}{key!=='orders_count'&&value!=null?<small className="text-xs ml-1">so‘m</small>:null}</strong>
        {compare&&<span className={'block mt-2 text-xs '+(delta===null?'text-theme-muted':delta>=0?'text-emerald-300':'text-amber-300')}>{delta===null?'Oldingi davrda hisoblash uchun asos yo‘q':(delta>=0?'+':'')+delta.toFixed(1)+'% · oldin '+reportNumber(previous?.[key])}</span>}
      </button>;
    })}</div>
    <button onClick={()=>setIds(data.open_accounts.order_ids)} className="w-full p-4 text-left rounded-2xl border border-amber-500/40 bg-amber-900/10"><span className="text-sm">Hozirgi ochiq hisoblar — {data.open_accounts.orders_count} ta</span><strong className="block text-xl mt-1">{reportNumber(data.open_accounts.amount)} so‘m</strong><span className="text-xs text-theme-muted">Joriy holat; tanlangan eski davrning qoldig‘i sifatida hisoblanmaydi.</span></button>
    {data.current.warnings.length>0&&<details className="p-3 border border-amber-500/40 rounded-xl"><summary className="cursor-pointer">Ma’lumot to‘liqligi haqida ({data.current.warnings.length})</summary>{data.current.warnings.map(w=><p key={w} className="text-sm mt-2 text-amber-200">{w}</p>)}</details>}
    <div className="flex justify-between gap-3 items-center"><h3 className="font-bold text-lg">Eng ko‘p savdo qilgan taomlar</h3><button onClick={()=>showReport('dishes')} className="min-h-[44px] underline">Barchasini ko‘rish</button></div>
    {!data.top_dishes.length?<p>Tanlangan davrda sotilgan taom yo‘q.</p>:<div className="overflow-x-auto"><table className="w-full text-sm"><thead><tr><th className="p-3 text-left">Taom</th><th>Miqdor</th><th>Buyurtmalar</th><th>Taomlar summasi</th></tr></thead><tbody>{data.top_dishes.map((row,i)=><tr key={i} className="border-t border-theme-border"><td className="p-3">{row.name||'Qayd etilmagan'}</td><td className="text-center">{reportNumber(row.quantity)} {row.unit||''}</td><td className="text-center"><button className="min-h-[44px] px-3 underline" onClick={()=>setIds(row.order_ids)}>{row.orders_count}</button></td><td className="text-right">{reportNumber(row.sales_amount)}</td></tr>)}</tbody></table></div>}
    {ids&&<ReportOrdersDialog ids={ids} onClose={()=>setIds(null)}/>}</section>;
}
