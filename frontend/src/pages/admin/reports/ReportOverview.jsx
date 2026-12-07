import { visibleReportWarnings } from './reportWarnings';
import { ChevronRight, ArrowLeft } from 'lucide-react';
import SalesTimeline from './SalesTimeline';
import { useUiLabel } from '../../../context/LanguageContext';
import React,{useEffect,useState,useRef} from 'react';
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
  const returnTarget = useRef(null);
  const backButton = useRef(null);
  const showReport = kind => {
    returnTarget.current = document.activeElement;
    setReportKind?.(kind);
    setSelection(previous => ({kind, version:previous.version + 1}));
    setToolsOpen(true);
  };
  useEffect(() => {
    if (toolsOpen) backButton.current?.focus();
    else if (returnTarget.current) {
      returnTarget.current.focus();
      returnTarget.current = null;
    }
  }, [toolsOpen]);
  const viewKey=JSON.stringify([restaurantId,preset,compare,preset==='custom' ? range : null]);
  const [snapshot,setSnapshot]=useState(null),[error,setError]=useState(''),[ids,setIds]=useState(null);
  useEffect(()=>{
    if (toolsOpen) return;
    let active=true;const controller=new AbortController();setError('');
    const q=new URLSearchParams({restaurant_id:restaurantId,from_at:range.from,to_at:range.to});
    if(compare){const previous=comparisonRange(preset,range);q.set('compare_from',previous.from);q.set('compare_to',previous.to);}
    api.get('/stats/report-overview?'+q,{signal:controller.signal}).then(data=>{if(active)setSnapshot({key:viewKey,data});}).catch(e=>{if(active)setError(e.message);});
    return()=>{active=false;controller.abort();};
  },[restaurantId,range.from,range.to,preset,compare,revision,viewKey,toolsOpen]);
  const data=toolsOpen || snapshot?.key===viewKey ? snapshot?.data : null;
  if(error && !data && !toolsOpen)return <p role="alert" className="text-red-300">{ui(error)}</p>;
  if(!data && !toolsOpen)return <p role="status">{ui("Xulosa yuklanmoqda...")}</p>;
  const workspace = toolsOpen && <section className="space-y-3">
    <button type="button" ref={backButton} className="inline-flex min-h-[44px] items-center gap-2 font-semibold" onClick={()=>setToolsOpen(false)}>
      <ArrowLeft size={18}/>{ui('Xulosaga qaytish')}
    </button>
    <ReportWorkspace restaurantId={restaurantId} key={selection.version} initialKind={selection.kind} canSave={canSave}/>
  </section>;
  if (!data) return <>{workspace}</>;
  const values = data.current.totals;
  const previous = data.previous?.totals;
  const open = data.open_accounts;
  const money = value => value == null ? ui('Ma’lumot yo‘q') : reportNumber(value) + ' ' + ui('so‘m');
  const cards = [
    ['sales_amount', 'Yopilgan hisoblar summasi', 'orders'],
    ['received_amount', 'Kelib tushgan pul', 'payments'],
    ['orders_count', 'Yopilgan buyurtmalar', 'orders'],
  ];
  const dishes = data.top_dishes.slice(0, 5);
  return <>{workspace}<section hidden={toolsOpen} aria-label={ui('Savdo xulosasi')} className="space-y-4">
    <div className="flex flex-wrap items-baseline justify-between gap-2">
      <h2 className="text-2xl font-bold">{ui('Savdo xulosasi')}</h2>
      <span className="text-xs text-theme-muted">{ui('Yangilangan:')} {new Date(data.updated_at).toLocaleTimeString('uz-UZ',{timeZone:'Asia/Tashkent',hour:'2-digit',minute:'2-digit'})}</span>
    </div>
    {error && <p role="alert" className="text-sm text-amber-400">{ui('Yangilash amalga oshmadi. Oxirgi natija ko‘rsatilmoqda.')}</p>}
    <div className="grid grid-cols-2 sm:grid-cols-3 gap-2 sm:gap-3">
      {cards.map(([key,title,kind],index)=>{
        const delta=changePercent(values[key],previous?.[key]);
        return <button key={key} onClick={()=>showReport(kind)}
          className={'min-w-0 break-words rounded-xl border p-3 sm:p-4 text-left ' + (index===0?'col-span-2 sm:col-span-1 bg-theme-surface border-theme-primary':'bg-theme-surface border-theme-border')}>
          <span className="flex items-start justify-between gap-1 text-sm text-theme-muted">{ui(title)}<ChevronRight aria-hidden="true" size={16} className="shrink-0"/></span>
          <strong className="block mt-1 text-xl sm:text-2xl tabular-nums">{key==='orders_count' ? reportNumber(values[key]) : money(values[key])}</strong>
          {compare && previous && <span className="block mt-1 text-xs text-theme-muted">{ui('Oldingi davr')} · {key==='orders_count'?reportNumber(previous[key]):money(previous[key])}
            {delta!==null && ' ('+(delta>=0?'+':'')+reportNumber(delta)+'%)'}</span>}
        </button>;
      })}
    </div>
    <div className="grid gap-3 lg:grid-cols-2 items-start">
      <section className="min-w-0 p-4 rounded-xl border border-theme-border bg-theme-surface">
        <div className="flex flex-wrap items-center justify-between gap-x-3">
          <h3 className="text-lg font-bold">{ui('Eng ko‘p sotilgan taomlar')}</h3>
          {!!dishes.length && <button className="min-h-[44px] underline text-sm" onClick={()=>showReport('dishes')}>{ui('Barchasini ko‘rish')}</button>}
        </div>
        {dishes.length ? <ul className="divide-y divide-theme-border">
          {dishes.map(row=><li key={JSON.stringify([row.name,row.unit])}>
            <button onClick={()=>setIds(row.order_ids)} className="flex w-full items-center justify-between gap-3 py-2.5 text-left">
              <span className="min-w-0"><strong className="block break-words">{row.name || ui('Qayd etilmagan')}</strong>
                <span className="text-xs text-theme-muted">{ui('Buyurtmalar')}: {row.orders_count} · {money(row.sales_amount)}</span></span>
              <strong className="shrink-0 tabular-nums">{row.quantity==null ? ui('Ma’lumot yo‘q') : reportNumber(row.quantity)+' '+ui(row.unit||'')}</strong>
            </button>
          </li>)}
        </ul> : <p className="py-3 text-sm text-theme-muted">{ui('Tanlangan davrda sotilgan taom yo‘q.')}</p>}
      </section>
      {data.timeline && <SalesTimeline timeline={data.timeline}/>}
    </div>
    <details className="rounded-xl border border-theme-border p-3">
      <summary className="cursor-pointer font-semibold">{ui('Qarz, chegirma va ochiq hisoblar')}</summary>
      <div className="mt-2 divide-y divide-theme-border">
        {[['Qarzga savdo',values.new_debt_amount,()=>showReport('debts')],['Chegirmalar',values.discount_amount,()=>showReport('discounts')],
          [ui('Hozirgi ochiq hisoblar —')+' '+open.orders_count+' '+ui('ta'),open.amount,()=>setIds(open.order_ids)]].map(([name,value,action],index)=>
          <button key={index} onClick={action} className="flex w-full justify-between gap-2 py-3 text-left"><span>{index===2?name:ui(name)}</span><strong>{money(value)}</strong></button>)}
      </div>
      <p className="text-sm text-theme-muted">{ui('Savdo — yopilgan hisoblar. Kelib tushgan pulga qarz qaytishi va olingan avans ham kiradi.')}</p>
    </details>
    <button type="button" className="flex items-center gap-2 min-h-[44px] font-semibold" onClick={()=>showReport('summary')}>
      {ui('Saqlangan hisobotlar va yuklab olish')} <ChevronRight size={18}/>
    </button>
    {visibleReportWarnings(data.current.warnings).length>0 && <details className="text-sm text-theme-muted">
      <summary className="cursor-pointer">{ui('Ma’lumot to‘liqligi haqida (')}{visibleReportWarnings(data.current.warnings).length})</summary>
      {visibleReportWarnings(data.current.warnings).map(w=><p key={w} className="mt-1">{ui(w)}</p>)}
    </details>}
    {ids && <ReportOrdersDialog ids={ids} onClose={()=>setIds(null)}/>}
  </section></>;
}
