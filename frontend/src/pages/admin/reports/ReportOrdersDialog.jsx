import { useUiLabel, useLanguage } from '../../../context/LanguageContext';
import React,{useEffect,useState} from 'react';
import {createPortal} from 'react-dom';
import api from '../../../utils/api';
import {useDialogFocus} from '../../../hooks/useDialogFocus';
import {reportNumber} from './periods';

export default function ReportOrdersDialog({ids,onClose}) {
  const ui = useUiLabel();
  const { getDishName } = useLanguage();
  const [index,setIndex]=useState(0),[order,setOrder]=useState(null),[error,setError]=useState('');
  const ref=useDialogFocus(true,onClose);
  useEffect(()=>{
    let active=true;setOrder(null);setError('');
    if(ids[index])api.get('/stats/report-orders/'+ids[index]).then(o=>{if(active)setOrder(o);}).catch(e=>{if(active)setError(e.message);});
    return()=>{active=false;};
  },[ids,index]);
  return createPortal(<div className="fixed inset-0 z-[90] bg-black/75 flex items-center justify-center p-3" onClick={e=>{if(e.target===e.currentTarget)onClose();}}>
    <section ref={ref} role="dialog" aria-modal="true" aria-label={ui("Hisobotdagi buyurtmalar")} className="w-full max-w-2xl max-h-[85dvh] overflow-y-auto rounded-2xl p-4 bg-slate-900 text-white border border-slate-600 space-y-4">
      <div className="flex items-center justify-between gap-2"><h2 className="text-xl font-bold">{ui("Buyurtma tafsilotlari")}</h2><button type="button" onClick={onClose} className="min-h-[44px] px-3 border rounded-lg">{ui("Yopish")}</button></div>
      <div className="flex items-center gap-3"><button disabled={!index} onClick={()=>setIndex(n=>n-1)} className="min-h-[44px] px-3 border rounded-lg disabled:opacity-40">{ui("Oldingi")}</button><span>{ids.length?index+1:0} / {ids.length}</span><button disabled={index>=ids.length-1} onClick={()=>setIndex(n=>n+1)} className="min-h-[44px] px-3 border rounded-lg disabled:opacity-40">{ui("Keyingi")}</button></div>
      {error&&<p role="alert" className="text-red-300">{ui(error)}</p>}
      {!ids.length&&<p>{ui("Bu ko‘rsatkichka bog‘langan buyurtma yo‘q.")}</p>}
      {ids.length>0&&!order&&!error&&<p role="status">{ui("Buyurtma yuklanmoqda...")}</p>}
      {order&&<><dl className="grid grid-cols-2 gap-3 text-sm">{[['Buyurtma',order.order_number],['Xodim',order.employee],['Stol',order.table],['Yopilgan vaqt',order.closed_at?new Date(order.closed_at).toLocaleString('uz-UZ',{timeZone:'Asia/Tashkent'}):'Ochiq hisob']].map(([title,value])=><div key={title}><dt className="text-slate-400">{ui(title)}</dt><dd>{value||ui('Qayd etilmagan')}</dd></div>)}</dl>
        <div className="overflow-x-auto"><table className="w-full text-sm"><thead><tr><th className="text-left p-2">{ui("Taom")}</th><th>{ui("Soni")}</th><th>{ui("Summa")}</th></tr></thead><tbody>{order.items.map((item,i)=><tr key={i} className="border-t border-slate-700"><td className="p-2">{getDishName(item.name)||ui('Qayd etilmagan')}</td><td className="text-center">{item.quantity}{item.is_weighted&&item.weight?' × '+item.weight+' '+item.unit:''}</td><td className="text-right">{reportNumber(item.total_price)}</td></tr>)}</tbody></table></div><p className="text-lg font-bold text-right">{ui("Jami:")} {reportNumber(order.total)} {ui("so‘m")}</p>
      </>}
    </section>
  </div>,document.body);
}
