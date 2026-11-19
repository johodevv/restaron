import { useUiLabel } from '../../../context/LanguageContext';
import React,{useEffect,useState} from 'react';
import api from '../../../utils/api';
import {useReportPeriod} from './ReportPeriodContext';
import {comparisonRange,reportNumber,changePercent} from './periods';
import ReportWorkspace from './ReportWorkspace';
import ReportOrdersDialog from './ReportOrdersDialog';

export default function ReportOverview({restaurantId,canSave}) {
  const ui = useUiLabel();
  const {range,preset,compare,revision,setReportKind}=useReportPeriod();
  const [toolsOpen,setToolsOpen]=useState(false);
  const [selection,setSelection]=useState({kind:'summary',version:0});
  const showReport=kind=>{setReportKind?.(kind);setSelection(previous=>({kind,version:previous.version+1}));setToolsOpen(true);};
  const [data,setData]=useState(null),[error,setError]=useState(''),[ids,setIds]=useState(null);
  useEffect(()=>{
    let active=true;setData(null);setError('');
    const q=new URLSearchParams({restaurant_id:restaurantId,from_at:range.from,to_at:range.to});
    if(compare){const previous=comparisonRange(preset,range);q.set('compare_from',previous.from);q.set('compare_to',previous.to);}
    api.get('/stats/report-overview?'+q).then(d=>{if(active)setData(d);}).catch(e=>{if(active)setError(e.message);});
    return()=>{active=false;};
  },[restaurantId,range.from,range.to,preset,compare,revision]);
  if(error)return <p role="alert" className="text-red-300">{ui(error)}</p>;
  if(!data)return <p role="status">{ui("Xulosa yuklanmoqda...")}</p>;
  const values=data.current.totals,previous=data.previous?.totals;
  const cards=[['sales_amount','To‘langan savdo',values.sales_amount],['received_amount','Kelib tushgan pul',values.received_amount],['orders_count','Yopilgan buyurtmalar',values.orders_count],['new_debt_amount','Qarzga savdo',values.new_debt_amount],['discount_amount','Chegirmalar',values.discount_amount]];
  return <section aria-label={ui("Savdo xulosasi")} className="space-y-4">
    <div className="flex flex-wrap items-end justify-between gap-2"><h2 className="text-2xl font-bold">{ui("Xulosa")}</h2><p className="text-xs text-theme-muted">{ui("Yangilangan:")} {new Date(data.updated_at).toLocaleString('uz-UZ',{timeZone:'Asia/Tashkent'})}</p></div>
    <button className="min-h-[44px] underline" aria-expanded={toolsOpen} onClick={()=>setToolsOpen(!toolsOpen)}>{ui("Saqlangan hisobotlar va yuklab olish")}</button>
    {toolsOpen && <ReportWorkspace restaurantId={restaurantId} key={selection.version} initialKind={selection.kind} canSave={canSave} />}
    <p className="text-sm text-theme-muted">{ui("Savdo — yopilgan hisoblar. Kelib tushgan pulga qarz qaytishi va olingan avans ham kiradi.")}</p>
    {data.previous&&<p className="text-sm text-theme-muted">{ui("Taqqoslash:")} {data.previous.period.from_at.slice(0,19).replace('T',' ')} — {data.previous.period.to_at.slice(0,19).replace('T',' ')}</p>}
    <div className="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-4 gap-3">{cards.map(([key,title,value])=>{
      const delta=changePercent(value,previous?.[key]);
      return <button key={key} onClick={()=>showReport(key.endsWith('_received')||key==='received_amount'?'payments':key==='service_amount'?'services':key==='discount_amount'?'discounts':key==='new_debt_amount'?'debts':'orders')} className="p-4 rounded-2xl border border-theme-border bg-theme-surface text-left min-h-[104px]">
        <span className="block text-sm text-theme-muted">{ui(title)}</span><strong className="block mt-2 text-2xl tabular-nums">{reportNumber(value)}{key!=='orders_count'&&value!=null?<small className="text-xs ml-1">{ui("so‘m")}</small>:null}</strong>
        {compare&&<span className={'block mt-2 text-xs '+(delta===null?'text-theme-muted':delta>=0?'text-emerald-300':'text-amber-300')}>{delta===null?ui('Oldingi davrda hisoblash uchun asos yo‘q'):(delta>=0?'+':'')+delta.toFixed(1)+'% · oldin '+reportNumber(previous?.[key])}</span>}
      </button>;
    })}</div>
    <button onClick={()=>setIds(data.open_accounts.order_ids)} className="w-full p-4 text-left rounded-2xl border border-amber-500/40 bg-amber-900/10"><span className="text-sm">{ui("Hozirgi ochiq hisoblar —")} {data.open_accounts.orders_count} {ui("ta")}</span><strong className="block text-xl mt-1">{reportNumber(data.open_accounts.amount)} {ui("so‘m")}</strong><span className="text-xs text-theme-muted">{ui("Joriy holat; tanlangan eski davrning qoldig‘i sifatida hisoblanmaydi.")}</span></button>
    {data.current.warnings.length>0&&<details className="p-3 border border-amber-500/40 rounded-xl"><summary className="cursor-pointer">{ui("Ma’lumot to‘liqligi haqida (")}{data.current.warnings.length})</summary>{data.current.warnings.map(w=><p key={w} className="text-sm mt-2 text-amber-200">{ui(w)}</p>)}</details>}
    <div className="flex justify-between gap-3 items-center"><h3 className="font-bold text-lg">{ui("Eng ko‘p sotilgan taomlar")}</h3><button onClick={()=>showReport('dishes')} className="min-h-[44px] underline">{ui("Barchasini ko‘rish")}</button></div>
    {!data.top_dishes.length?<p>{ui("Tanlangan davrda sotilgan taom yo‘q.")}</p>:<div className="overflow-x-auto"><table className="w-full text-sm"><thead><tr><th className="p-3 text-left">{ui("Taom")}</th><th>{ui("Miqdor")}</th><th>{ui("Buyurtmalar")}</th><th>{ui("Taomlar summasi")}</th></tr></thead><tbody>{data.top_dishes.map((row,i)=><tr key={i} className="border-t border-theme-border"><td className="p-3">{row.name||ui('Qayd etilmagan')}</td><td className="text-center">{reportNumber(row.quantity)} {ui(row.unit||'')}</td><td className="text-center"><button className="min-h-[44px] px-3 underline" onClick={()=>setIds(row.order_ids)}>{row.orders_count}</button></td><td className="text-right">{reportNumber(row.sales_amount)}</td></tr>)}</tbody></table></div>}
    {ids&&<ReportOrdersDialog ids={ids} onClose={()=>setIds(null)}/>}</section>;
}
