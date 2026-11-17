import React, { useState, useEffect, useRef } from 'react';
import api from '../../../utils/api';
import PeriodFilter from './PeriodFilter';
import { periodRange } from './periods';
import { downloadReport } from './downloadReport';

const cell = value => value === null || value === undefined ? 'Ma’lumot yo‘q' :
  typeof value === 'object' ? JSON.stringify(value) : String(value);
const titles = {
  name:'Nomi', quantity:'Miqdor', unit:'Birlik', sales_amount:'Savdo', orders_count:'Buyurtmalar',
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
  details:'Tafsilot',entity_type:'Obyekt turi',entity_id:'Obyekt raqami',
};
const formattedCell = (key,value) => {
  if (key==='is_closed') return value?'Ha':'Yo‘q';
  if (['method','kind','order_type'].includes(key)) return ({cash:'Naqd',card:'Karta',click:'Click',
    checkout:'Hisob yopilishi',debt_repayment:'Qarz qaytishi',deposit:'Avans',
    dine_in:'Zalda',table:'Zalda',takeaway:'С собой',delivery:'Доставка'})[value]||cell(value);
  return cell(value);
};

export default function ReportWorkspace({ restaurantId, canSave }) {
  const [catalog,setCatalog] = useState([]);
  const [kind,setKind] = useState('summary');
  const [range,setRange] = useState(() => periodRange('24h'));
  const [sort,setSort] = useState('-sales_amount');
  const [offset,setOffset] = useState(0);
  const [data,setData] = useState(null);
  const [loading,setLoading] = useState(false);
  const [busy,setBusy] = useState(false);
  const [error,setError] = useState('');
  const [snapshots,setSnapshots] = useState([]);
  const [snapshot,setSnapshot] = useState(null);
  const [detail,setDetail] = useState(null);
  const [revision,setRevision] = useState(0);
  const request = useRef(0);
  const query = new URLSearchParams({restaurant_id:restaurantId,from_at:range.from,to_at:range.to,sort});
  const refreshSnapshots = () => api.get(`/stats/report-snapshots?restaurant_id=${restaurantId}`)
    .then(setSnapshots).catch(err=>setError(err.message));
  useEffect(() => {
    let active=true;
    api.get('/stats/report-catalog').then(value=>{if(active)setCatalog(value);}).catch(err=>{if(active)setError(err.message);});
    api.get(`/stats/report-snapshots?restaurant_id=${restaurantId}`).then(value=>{if(active)setSnapshots(value);}).catch(err=>{if(active)setError(err.message);});
    return ()=>{active=false;};
  },[restaurantId,revision]);
  useEffect(() => {
    const id=++request.current;
    setLoading(true); setError(''); setData(null); setDetail(null);
    const endpoint=snapshot ? `/stats/report-snapshots/${snapshot}` : `/stats/reports/${kind}?${query}&offset=${offset}&limit=100`;
    api.get(endpoint).then(value=>{if(id===request.current)setData(snapshot?value.result:value);})
      .catch(err=>{if(id===request.current)setError(err.message);})
      .finally(()=>{if(id===request.current)setLoading(false);});
    return ()=>{request.current++;};
  },[restaurantId,kind,range.from,range.to,sort,offset,snapshot,revision]);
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
    setBusy(true);setError('');
    try {
      const endpoint=snapshot ? `/stats/report-snapshots/${snapshot}/export?format=${format}` : `/stats/reports/${kind}/export?${query}&format=${format}`;
      await downloadReport(endpoint,`RestAron-${data.report_type}-${snapshot||'joriy'}.${format}`);
    } catch(err) {setError(err.message);} finally {setBusy(false);}
  };
  const visibleRows=snapshot?(data?.rows||[]).slice(offset,offset+100):(data?.rows||[]);
  const totalRows=snapshot?(data?.rows.length||0):(data?.pagination?.total||0);
  const columns=[...new Set(visibleRows.flatMap(row=>Object.keys(row)))].filter(key=>!['order_ids','items','id'].includes(key));
  return <div className="space-y-4">
    <div className="flex flex-wrap gap-3 items-end">
      <label>Hisobot turi<select aria-label="Hisobot turi" value={kind} onChange={event=>change(()=>setKind(event.target.value))} className="block p-2 rounded bg-theme-surface border border-theme-border">
        {catalog.map(item=><option key={item.type} value={item.type}>{item.title}</option>)}
      </select></label>
      <label>Saralash<select aria-label="Saralash" value={sort} onChange={event=>change(()=>setSort(event.target.value))} className="block p-2 rounded bg-theme-surface border border-theme-border">
        <option value="-sales_amount">Savdo kamayish</option><option value="-quantity">Miqdor kamayish</option>
        <option value="-orders_count">Buyurtma soni kamayish</option><option value="name">Nom bo‘yicha</option>
      </select></label>
      <button onClick={()=>{setSnapshot(null);setRevision(value=>value+1);}} className="p-2 border rounded">Joriy hisobotni yangilash</button>
    </div>
    {!snapshot && <PeriodFilter range={range} onChange={value=>change(()=>setRange(value))} />}
    <div className="flex flex-wrap gap-2 items-center">
      <label>Saqlangan nusxa<select aria-label="Saqlangan nusxa" value={snapshot||''} onChange={event=>{setOffset(0);setSnapshot(event.target.value?Number(event.target.value):null);}} className="ml-2 p-2 bg-theme-surface border rounded">
        <option value="">Joriy hisobot</option>{snapshots.map(item=><option key={item.id} value={item.id}>#{item.id} {catalog.find(c=>c.type===item.report_type)?.title} · {item.created_by}</option>)}
      </select></label>
      {canSave && <button disabled={loading||busy||!data||!!snapshot} onClick={()=>save(null)} className="p-2 border rounded disabled:opacity-40">Nusxani saqlash</button>}
      {canSave && snapshot && <button disabled={loading||busy||!data} onClick={()=>save(snapshot)} className="p-2 border rounded">Yangi tuzatish nusxasi</button>}
      <button onClick={async()=>{try {const more=await api.get(`/stats/report-snapshots?restaurant_id=${restaurantId}&offset=${snapshots.length}`);setSnapshots(values=>[...values,...more]);}catch(err){setError(err.message);}}}>Eski nusxalarni yuklash</button>
      {['csv','xlsx','pdf'].map(format=><button key={format} disabled={loading||busy||!data} onClick={()=>exporting(format)} className="p-2 border rounded disabled:opacity-40">{format.toUpperCase()}</button>)}
    </div>
    {error && <p role="alert" className="p-3 text-red-300">{error}</p>}
    {loading && <p role="status">Hisobot yuklanmoqda...</p>}
    {data && <>
      <h2 className="text-xl font-bold">{data.title}{snapshot?` · Saqlangan nusxa #${snapshot}`:''}</h2>
      <p className="text-sm text-theme-muted">{data.period.from_at} — {data.period.to_at} · Asia/Tashkent · {({complete:'Ma’lumotlar mavjud',partial:'Tarix qisman',not_recorded:'Ma’lumot kiritilmagan',not_used:'Hozir ishlatilmaydi'})[data.data_status]}</p>
      {data.warnings.map(warning=><p key={warning} className="p-3 rounded bg-amber-900/25 text-amber-200">{warning}</p>)}
      {data.totals && <dl className="flex gap-6 flex-wrap">{Object.entries(data.totals).map(([key,value])=><div key={key}><dt className="text-sm text-theme-muted">{titles[key]||key}</dt><dd className="font-bold">{cell(value)}</dd></div>)}</dl>}
      {!data.rows.length ? <p>Tanlangan davrda qayd etilgan ma’lumot yo‘q.</p> : <div className="overflow-x-auto rounded border border-theme-border"><table className="w-full text-sm"><thead><tr>{columns.map(key=><th className="text-left p-3 border-b" key={key}>{titles[key]||key}</th>)}<th>Buyurtma</th></tr></thead><tbody>
        {visibleRows.map((row,index)=><tr key={row.id||index}>{columns.map(key=><td className="p-3 border-b align-top" key={key}>{formattedCell(key,row[key])}</td>)}<td className="p-3">{row.order_ids?.map(id=><button key={id} className="block underline" onClick={async()=>{const generation=request.current;try {const order=await api.get(`/stats/report-orders/${id}`);if(generation===request.current)setDetail(order);}catch(err){if(generation===request.current)setError(err.message);}}}>#{id}</button>)}</td></tr>)}
      </tbody></table></div>}
      <div className="flex gap-3 items-center"><button disabled={offset===0||loading} onClick={()=>setOffset(value=>Math.max(0,value-100))}>Oldingi</button><span>{totalRows?offset+1:0} — {offset+visibleRows.length} / {totalRows}</span><button disabled={loading||offset+100>=totalRows} onClick={()=>setOffset(value=>value+100)}>Keyingi</button></div>
    </>}
    {detail && <section className="p-4 border rounded"><button onClick={()=>setDetail(null)}>Buyurtma tafsilotini yopish</button><h3 className="font-bold mt-3">Buyurtma #{detail.order_number}</h3><p>Jami: {detail.total} so‘m · Qarz: {detail.debt_amount||0} so‘m</p><ul>{detail.items?.map(item=><li key={item.id}>{item.name||"Tarixiy nom yo‘q"} · {item.quantity} · {item.total_price} so‘m</li>)}</ul></section>}
  </div>;
}
