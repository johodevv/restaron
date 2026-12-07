import { visibleReportWarnings } from './reportWarnings';
import { useUiLabel, useLanguage } from '../../../context/LanguageContext';
import React, { useState, useEffect, useRef } from 'react';
import api from '../../../utils/api';
import PeriodFilter from './PeriodFilter';
import { reportNumber, shiftLabel } from './periods';
import { downloadReport } from './downloadReport';
import { useReportPeriod } from './ReportPeriodContext';
import ReportOrdersDialog from './ReportOrdersDialog';
import ShiftCashCountDialog from './ShiftCashCountDialog';

const cell = value => value === null || value === undefined ? 'Ma’lumot yo‘q' :
  typeof value === 'object' ? JSON.stringify(value) : String(value);
const titles = {
  name:'Nomi', quantity:'Miqdor', unit:'Birlik', sales_amount:'Savdo', item_sales_amount:'Taom satrlari summasi', orders_count:'Buyurtmalar',
  average_check:'O‘rtacha chek', received_amount:'Tushgan pul', debt_amount:'Qarz',
  time:'Vaqt', created_at:'Yaratilgan', employee:'Xodim', table:'Stol', order_type:'Buyurtma turi',
  purchase_amount:'Xarid qiymati', supplier:'Yetkazib beruvchi', opening_quantity:'Boshlang‘ich qoldiq',
  incoming_quantity:'Kirim', outgoing_quantity:'Chiqim', closing_quantity:'Yakuniy qoldiq',
  closing_value:'Qoldiq qiymati', recipe_consumption:'Retsept sarfi', waste_quantity:'Chiqindi',
  actual_consumption:'Real sarf', opening_amount:'Boshlang‘ich qarz', closing_amount:'Yakuniy qarz',
  new_debt_amount:'Yangi qarz', collected_amount:'Qaytgan qarz', discount_amount:'Chegirma',
  service_amount:'Xizmat', service_share:'Xizmat ulushi', returned_amount:'Qaytarish summasi',
  cancelled_quantity:'Bekor miqdor', method:'To‘lov turi', kind:'Hodisa', event_count:'Hodisalar',
  cashier_id:'Kassir raqami', cashier_name:'Kassir', identity:'Tarixiy identifikator',
  document_id:'Hujjat raqami', opened_at:'Ochilish', closed_at:'Yopilish',is_closed:'Yopilgan',
  cash_amount:'Naqd',card_amount:'Karta',counted_cash:'Sanalgan naqd',cash_difference:'Kassa farqi',
  sales_share:'Savdodagi ulush (%)',cash_received:'Naqd tushum',card_received:'Karta tushumi',click_received:'Click tushumi',
  refund_amount:'Qaytarilgan pul',invoiced_amount:'Hisobga yozilgan',
  opening_cash:'Boshlang‘ich kassa',other_cash_in:'Qo‘shimcha kirim',other_cash_out:'Qo‘shimcha chiqim',expected_cash:'Kutilgan naqd',counted_at:'Sanalgan vaqt',counted_by:'Sanagan xodim',
  details:'Tafsilot',entity_type:'Obyekt turi',entity_id:'Obyekt raqami',dish_name:'Taom',reason:'Sabab',write_off:'Hisobdan chiqarish',comment:'Izoh',amount:'Summa',
};
const formatReportCell = (key,value,ui) => {
  if (value == null) return ui('Ma’lumot yo‘q');
  if (key==='name' && typeof value==='string') return value.replace(/^[xz]_report\b/, prefix => ui(shiftLabel(prefix)));
  if (key==='is_closed' && typeof value==='boolean') return ui(value?'Ha':'Yo‘q');
  if (key==='unit') return ui(value);
  if (['method','kind','order_type'].includes(key)) return ui(({cash:'Naqd',card:'Karta',click:'Click',
    checkout:'Hisob yopilishi',debt_repayment:'Qarz qaytishi',deposit:'Avans',
    dine_in:'Zalda',table:'Zalda',takeaway:'С собой',delivery:'Доставка'})[value]||cell(value));
  if(value!=null&&['time','created_at','opened_at','closed_at','counted_at'].includes(key))return new Date(value).toLocaleString('uz-UZ',{timeZone:'Asia/Tashkent'});
  if(value!=null&&/(amount|quantity|cash|share|count|check|received)$/.test(key)&&Number.isFinite(Number(value)))return reportNumber(value);
  return cell(value);
};

const defaultSort = kind => kind === 'dishes' ? '-quantity' : '-sales_amount';

export default function ReportWorkspace({ restaurantId, canSave, initialKind, fixedKind }) {
  const ui = useUiLabel();
  const { getDishName, getCategoryName, getLocationName } = useLanguage();
  const formattedCell = (key, value) => ['table', 'zone'].includes(key) || (key === 'name' && ['tables', 'zones'].includes(kind)) ? getLocationName(value)
    : key === 'category' || (key === 'name' && kind === 'categories') ? getCategoryName(value)
    : key === 'dish_name' || (key === 'name' && ['dishes', 'abc-xyz', 'weekday-dishes'].includes(kind))
      ? getDishName(value) : formatReportCell(key, value, ui);
  const period=useReportPeriod();
  const [catalog,setCatalog] = useState([]);
  const [kind,setKind] = useState(fixedKind||initialKind||period.reportKind||'summary');
  const range=period.range;
  const [sort,setSort] = useState(() => defaultSort(kind));
  const [offset,setOffset] = useState(0);
  const [data,setData] = useState(null);
  const [loading,setLoading] = useState(false);
  const [busy,setBusy] = useState(false);
  const [error,setError] = useState('');
  const [snapshots,setSnapshots] = useState([]);
  const [snapshot,setSnapshot] = useState(null);
  const [detail,setDetail] = useState(null);
  const [revision,setRevision] = useState(0);
  const [cashShift,setCashShift] = useState(null);
  const [downloadOpen,setDownloadOpen] = useState(false);
  useEffect(()=>{if(initialKind||fixedKind){setKind(fixedKind||initialKind);setSort(defaultSort(fixedKind||initialKind));}},[initialKind,fixedKind]);
  const periodKey = period.preset === 'custom' ? range.from + '/' + range.to : period.preset;
  useEffect(()=>{setOffset(0);setSnapshot(null);},[restaurantId,periodKey]);
  const request = useRef(0);
  const query = new URLSearchParams({restaurant_id:restaurantId,from_at:range.from,to_at:range.to,sort});
  const refreshSnapshots = () => api.get(`/stats/report-snapshots?restaurant_id=${restaurantId}`)
    .then(setSnapshots).catch(err=>setError(err.message));
  useEffect(() => {
    let active=true;
    api.get('/stats/report-catalog').then(value=>{if(active)setCatalog(value.filter(row=>!['preorders','preorder-times','couriers','ingredients','receipts','ingredient-movements'].includes(row.type)));}).catch(err=>{if(active)setError(err.message);});
    api.get(`/stats/report-snapshots?restaurant_id=${restaurantId}`).then(value=>{if(active)setSnapshots(value);}).catch(err=>{if(active)setError(err.message);});
    return ()=>{active=false;};
  },[restaurantId]);
  const endpoint = snapshot ? `/stats/report-snapshots/${snapshot}` : `/stats/reports/${kind}?${query}&offset=${offset}&limit=100`;
  const autoRevision = snapshot ? 0 : period.revision;
  const displayKey = JSON.stringify([restaurantId,kind,periodKey,sort,snapshot,snapshot ? 0 : offset]);
  const lastDisplay = useRef(null);
  useEffect(() => {
    const id = ++request.current;
    const controller = new AbortController();
    if (lastDisplay.current !== displayKey) {
      setData(null);
      setDetail(null);
      lastDisplay.current = displayKey;
    }
    setLoading(true); setError('');
    api.get(endpoint,{signal:controller.signal}).then(value=>{
      if (id===request.current) setData(snapshot ? value.result : value);
    }).catch(err=>{if(id===request.current)setError(err.message);})
      .finally(()=>{if(id===request.current)setLoading(false);});
    return ()=>{request.current++;controller.abort();};
  },[endpoint,displayKey,snapshot,revision,autoRevision]);
  const change = update => {setSnapshot(null);setOffset(0);update();};
  const save = async supersedesId => {
    setBusy(true);setError('');
    try {
      const saved=await api.post('/stats/report-snapshots',{restaurant_id:restaurantId,
        report_type:supersedesId?data.report_type:kind,from_at:supersedesId?data.period.from_at:range.from,to_at:supersedesId?data.period.to_at:range.to,sort:supersedesId?data.sort:sort,supersedes_id:supersedesId});
      await refreshSnapshots();setSnapshot(saved.id);
    } catch(err) {setError(err.message);} finally {setBusy(false);}
  };
  const exporting = async format => {
    setDownloadOpen(false);
    setBusy(true);setError('');
    try {
      const endpoint=snapshot ? `/stats/report-snapshots/${snapshot}/export?format=${format}` : `/stats/reports/${kind}/export?${query}&format=${format}`;
      await downloadReport(endpoint,`JavaPos-${data.report_type}-${snapshot||'joriy'}.${format}`);
    } catch(err) {setError(err.message);} finally {setBusy(false);}
  };
  const visibleRows=snapshot?(data?.rows||[]).slice(offset,offset+100):(data?.rows||[]);
  const totalRows=snapshot?(data?.rows.length||0):(data?.pagination?.total||0);
  const columns=[...new Set(visibleRows.flatMap(row=>Object.keys(row)))].filter(key=>!(fixedKind==='employees' && key==='service_share') && !['order_ids','items','id','identity','entity_type','entity_id','details','cashier_id'].includes(key));
  return <div className="space-y-4">
    <div className="flex flex-wrap gap-3 items-end">
      {!fixedKind && <label>{ui("Hisobot turi")}<select aria-label={ui("Hisobot turi")} value={kind} disabled={!catalog.length} onChange={event=>change(()=>{setKind(event.target.value);setSort(defaultSort(event.target.value));period.setReportKind?.(event.target.value);})} className="block p-2 rounded bg-theme-surface border border-theme-border">
        {!catalog.length && <option value={kind}>{ui('Hisobot yuklanmoqda...')}</option>}
        {[
          ['Savdo',['summary','orders','days','dishes','categories','tables','zones','order-types']],
          ['Kassa va qarz',['payments','payment-types','services','debts','shifts']],
          ['Xodim va nazorat',['employees','cancellations','discounts']],
        ].map(([title,kinds])=><optgroup key={title} label={ui(title)}>{catalog.filter(item=>kinds.includes(item.type)).map(item=><option key={item.type} value={item.type}>{ui(item.title)}</option>)}</optgroup>)}
      </select></label>}
      <label>{ui("Saralash")}<select aria-label={ui("Saralash")} value={sort} onChange={event=>change(()=>setSort(event.target.value))} className="block p-2 rounded bg-theme-surface border border-theme-border">
        <option value="-sales_amount">{ui("Savdo kamayish")}</option><option value="-quantity">{ui("Miqdor kamayish")}</option>
        <option value="-orders_count">{ui("Buyurtma soni kamayish")}</option><option value="name">{ui("Nom bo‘yicha")}</option>
      </select></label>
      <button onClick={()=>change(()=>setRevision(value=>value+1))} className="p-2 border rounded">{ui("Joriy hisobotni yangilash")}</button>
    </div>
    {!snapshot && !period.shared && <PeriodFilter range={range} onChange={(value,key)=>change(()=>period.setPeriod(value,key))} />}
    <div className="flex flex-wrap gap-2 items-center">
      <label>{ui("Saqlangan nusxa")}<select aria-label={ui("Saqlangan nusxa")} value={snapshot||''} onChange={event=>{setOffset(0);setSnapshot(event.target.value?Number(event.target.value):null);}} className="ml-2 p-2 bg-theme-surface border rounded">
        <option value="">{ui("Joriy hisobot")}</option>{snapshots.map(item=><option key={item.id} value={item.id}>#{item.id} {ui(catalog.find(c=>c.type===item.report_type)?.title)} · {item.created_by}</option>)}
      </select></label>
      {canSave && <button disabled={loading||busy||!data||!!snapshot} onClick={()=>save(null)} className="p-2 border rounded disabled:opacity-40">{ui("Nusxani saqlash")}</button>}
      {canSave && snapshot && <button disabled={loading||busy||!data} onClick={()=>save(snapshot)} className="p-2 border rounded">{ui("Yangi tuzatish nusxasi")}</button>}
      <button onClick={async()=>{try {const more=await api.get(`/stats/report-snapshots?restaurant_id=${restaurantId}&offset=${snapshots.length}`);setSnapshots(values=>[...values,...more]);}catch(err){setError(err.message);}}}>{ui("Eski nusxalarni yuklash")}</button>
      <div className="relative"><button type="button" aria-expanded={downloadOpen} disabled={loading||busy||!data} onClick={()=>setDownloadOpen(v=>!v)} className="min-h-[44px] px-3 border rounded disabled:opacity-40">{ui("Yuklab olish ▾")}</button>{downloadOpen&&<div className="absolute top-full left-0 z-10 flex flex-col p-2 border border-theme-border rounded-lg bg-slate-900 shadow-xl">{['csv','xlsx','pdf'].map(format=><button key={format} onClick={()=>exporting(format)} className="min-h-[44px] px-4 text-left hover:bg-slate-700">{format==='xlsx'?'Excel (XLSX)':format.toUpperCase()}</button>)}</div>}</div>
    </div>
    {error && <p role="alert" className="p-3 text-red-300">{ui(error)}</p>}
    {loading && !data && <p role="status">{ui("Hisobot yuklanmoqda...")}</p>}
    {data && <>
      <h2 className="text-xl font-bold">{ui(data.title)}{snapshot?ui(" · Saqlangan nusxa #{0}", snapshot):''}</h2>
      <p className="text-sm text-theme-muted">{formattedCell('time',data.period.from_at)} — {formattedCell('time',data.period.to_at)} {ui("· Toshkent vaqti ·")} {ui(({complete:'Ma’lumotlar mavjud',partial:'Tarix qisman',not_recorded:'Ma’lumot kiritilmagan',not_used:'Hozir ishlatilmaydi'})[data.data_status])}</p>
      {visibleReportWarnings(data.warnings).length>0&&<details className="p-3 border border-amber-500/40 rounded-lg"><summary className="cursor-pointer">{ui("Ma’lumot to‘liqligi haqida (")}{visibleReportWarnings(data.warnings).length})</summary>{visibleReportWarnings(data.warnings).map(warning=><p key={warning} className="mt-2 text-sm text-amber-200">{ui(warning)}</p>)}</details>}
      {data.totals && <dl className="flex gap-6 flex-wrap">{Object.entries(data.totals).map(([key,value])=><div key={key}><dt className="text-sm text-theme-muted">{key==='sales_amount'&&['dishes','categories'].includes(data.report_type)?ui('Yopilgan hisoblar jami'):ui(titles[key])||key}</dt><dd className="font-bold">{formattedCell(key,value)}</dd></div>)}</dl>}
      {!data.rows.length ? <p>{ui("Tanlangan davrda qayd etilgan ma’lumot yo‘q.")}</p> : <div className="overflow-x-auto rounded border border-theme-border"><table className="w-full text-sm"><thead><tr>{columns.map(key=><th className="text-left p-3 border-b" key={key}>{ui(titles[key])||key}</th>)}<th>{ui("Buyurtma / amal")}</th></tr></thead><tbody>
        {visibleRows.map((row,index)=><tr key={row.id||index}>{columns.map(key=><td className="p-3 border-b align-top" key={key}>{formattedCell(key,row[key])}</td>)}<td className="p-3">{row.order_ids?.length>0&&<button className="min-h-[44px] px-2 underline" onClick={()=>setDetail(row.order_ids)}>{ui("Cheklar (")}{row.order_ids.length})</button>}{data.report_type==='shifts'&&!snapshot&&row.is_closed&&row.name?.startsWith('z_report')&&row.counted_cash==null&&<button className="min-h-[44px] px-2 underline" onClick={()=>setCashShift(row)}>{ui("Kassani sanash")}</button>}</td></tr>)}
      </tbody></table></div>}
      <div className="flex gap-3 items-center"><button disabled={offset===0||loading} onClick={()=>setOffset(value=>Math.max(0,value-100))}>{ui("Oldingi")}</button><span>{totalRows?offset+1:0} — {offset+visibleRows.length} / {totalRows}</span><button disabled={loading||offset+100>=totalRows} onClick={()=>setOffset(value=>value+100)}>{ui("Keyingi")}</button></div>
    </>}
    {detail && <ReportOrdersDialog ids={detail} onClose={()=>setDetail(null)} />}
    {cashShift && <ShiftCashCountDialog row={cashShift} onClose={()=>setCashShift(null)} onSaved={()=>{setCashShift(null);setRevision(n=>n+1);}} />}
  </div>;
}
