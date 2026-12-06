import { useUiLabel } from '../../../context/LanguageContext';
import React, { useEffect, useRef, useState } from 'react';
import api from '../../../utils/api';
import { appPrompt } from '../../../utils/appDialog';

const kinds = {opening:'Boshlang‘ich qoldiq',receipt:'Xarid kirimi',waste:'Chiqindi',count:'Qoldiqni sanash'};
const emptyLine = () => ({item_id:'',quantity:'',unit:'kg',unit_cost:''});
const inputClass = 'p-2 rounded bg-theme-surface border border-theme-border text-white';

export default function InventoryWorkspace({restaurantId}) {
  const ui = useUiLabel();
  const [items,setItems] = useState([]);
  const [connected,setConnected] = useState(null);
  const [documents,setDocuments] = useState([]);
  const [recipes,setRecipes] = useState([]);
  const [menu,setMenu] = useState([]);
  const [name,setName] = useState('');
  const [unit,setUnit] = useState('kg');
  const [kind,setKind] = useState('opening');
  const [lines,setLines] = useState([emptyLine()]);
  const [note,setNote] = useState('');
  const [supplier,setSupplier] = useState('');
  const [dish,setDish] = useState('');
  const [yieldQuantity,setYieldQuantity] = useState('1');
  const [recipeLines,setRecipeLines] = useState([emptyLine()]);
  const [error,setError] = useState('');
  const [busy,setBusy] = useState(false);
  const [documentPage,setDocumentPage] = useState(0);
  const operation = useRef(null);
  const refresh = async () => {
    const query=`restaurant_id=${restaurantId}`;
    const values=await Promise.all([
      api.get(`/stats/inventory/items?${query}`),
      api.get(`/stats/inventory/documents?${query}&offset=${documentPage*50}`),
      api.get(`/stats/inventory/recipes?${query}`),api.get(`/stats/inventory/menu-items?${query}`),api.get('/stats/inventory/status'),
    ]);
    setItems(values[0]);setDocuments(values[1]);setRecipes(values[2]);setMenu(values[3]);setConnected(values[4].checkout_consumption_connected);
  };
  useEffect(()=>{
    let active=true;
    const query=`restaurant_id=${restaurantId}`;
    Promise.all([api.get(`/stats/inventory/items?${query}`),api.get(`/stats/inventory/documents?${query}&offset=${documentPage*50}`),
      api.get(`/stats/inventory/recipes?${query}`),api.get(`/stats/inventory/menu-items?${query}`),api.get('/stats/inventory/status')])
      .then(values=>{if(active){setItems(values[0]);setDocuments(values[1]);setRecipes(values[2]);setMenu(values[3]);setConnected(values[4].checkout_consumption_connected);}})
      .catch(err=>{if(active)setError(err.message);});
    return ()=>{active=false;};
  },[restaurantId,documentPage]);
  const act = async fn => {setBusy(true);setError('');try {await fn();await refresh();}catch(err){setError(err.message);}finally{setBusy(false);}};
  const serializeLines = (values,withCost) => values.map(line=>({item_id:Number(line.item_id),quantity:line.quantity,
    unit:line.unit,...(withCost?{unit_cost:line.unit_cost}:{})}));
  const postDocument = async body => {
    const fingerprint=JSON.stringify(body);
    if(operation.current?.fingerprint!==fingerprint) operation.current={fingerprint,key:crypto.randomUUID()};
    const result=await api.post('/stats/inventory/documents',{...body,event_key:operation.current.key});
    operation.current=null;
    return result;
  };
  const lineEditor = (values,setValues,withCost) => <div className="space-y-2">{values.map((line,index)=>{
    const change=(key,value)=>setValues(values.map((r,i)=>i===index?{...r,[key]:value}:r));
    return <div className="flex flex-wrap gap-2" key={index}>
      <label>{ui("Ingredient")}<select required aria-label={`${ui("Ingredient ")}${index+1}`} value={line.item_id} onChange={event=>change('item_id',event.target.value)} className={`block ${inputClass}`}><option value="">{ui("Tanlang")}</option>{items.map(item=><option key={item.id} value={item.id}>{item.name} ({item.unit})</option>)}</select></label>
      <label>{ui("Miqdor")}<input required type="number" min="0" step="0.000001" value={line.quantity} onChange={event=>change('quantity',event.target.value)} className={`block w-32 ${inputClass}`} /></label>
      <label>{ui("Birlik")}<select value={line.unit} onChange={event=>change('unit',event.target.value)} className={`block ${inputClass}`}>{['kg','g','l','ml','dona'].map(value=><option key={value}>{value}</option>)}</select></label>
      {withCost && <label>{ui("1 tanlangan birlik narxi")}<input required type="number" min="0" step="0.000001" value={line.unit_cost} onChange={event=>change('unit_cost',event.target.value)} className={`block w-40 ${inputClass}`} /></label>}
      {values.length>1 && <button type="button" onClick={()=>setValues(values.filter((_,i)=>i!==index))}>{ui("Satrni olib tashlash")}</button>}
    </div>;
  })}<button type="button" onClick={()=>setValues([...values,emptyLine()])}>{ui("+ Ingredient qo‘shish")}</button></div>;
  return <div className="space-y-6">
    <h2 className="text-xl font-bold">{ui("Ombor va retseptlar")}</h2>
    <p className="text-sm text-theme-muted">{ui("Tannarx o‘rtacha xarid narxida. Boshlang‘ich qoldiqni, jumladan nol qoldiqni ham admin qayd etadi. Xarid narxi tanlangan birlik uchun kiritiladi.")}</p>
    {connected===false && <p role="status" className="p-3 rounded bg-amber-900/25 text-amber-200">{ui("Hisob yopilgandagi avtomatik sarf hali faol emas. Ulanish yakunlanguncha ombor hujjatlari qo‘lda yuritiladi.")}</p>}
    {error && <p role="alert" className="p-3 text-red-300">{ui(error)}</p>}
    <fieldset disabled={busy} className="space-y-5 disabled:opacity-50">
      <form onSubmit={event=>{event.preventDefault();act(async()=>{await api.post('/stats/inventory/items',{restaurant_id:restaurantId,name,unit});setName('');});}} className="flex flex-wrap gap-2 items-end">
        <label>{ui("Mahsulot nomi")}<input required maxLength={200} value={name} onChange={event=>setName(event.target.value)} className={`block ${inputClass}`} /></label>
        <label>{ui("Asosiy birlik")}<select value={unit} onChange={event=>setUnit(event.target.value)} className={`block ${inputClass}`}>{['kg','l','dona'].map(value=><option key={value}>{value}</option>)}</select></label>
        <button className="p-2 border rounded">{ui("Mahsulot yaratish")}</button>
      </form>
      <div className="overflow-x-auto"><table className="w-full text-sm"><thead><tr>{['Mahsulot','Birlik','Qoldiq','Qoldiq qiymati','O‘rtacha tannarx','Boshlang‘ich qoldiq'].map(value=><th className="text-left p-2" key={value}>{value}</th>)}</tr></thead><tbody>{items.map(item=><tr key={item.id}><td className="p-2">{item.name}</td><td>{item.unit}</td><td>{item.quantity}</td><td>{item.stock_value}</td><td>{item.average_cost??ui('Narx yo‘q')}</td><td>{item.opening_recorded?ui('Kiritilgan'):ui('Kiritilmagan')}</td></tr>)}</tbody></table></div>
      <form onSubmit={event=>{event.preventDefault();act(async()=>{
        await postDocument({restaurant_id:restaurantId,kind,note,supplier:supplier||null,lines:serializeLines(lines,['opening','receipt'].includes(kind))});
        setLines([emptyLine()]);setNote('');setSupplier('');
      });}} className="p-4 border rounded space-y-3">
        <h3 className="font-bold">{ui("Ombor hujjati")}</h3>
        <label>{ui("Amal")}<select value={kind} onChange={event=>setKind(event.target.value)} className={`ml-2 ${inputClass}`}>{Object.entries(kinds).map(([key,label])=><option key={key} value={key}>{ui(label)}</option>)}</select></label>
        {kind==='count' && <p>{ui("Sanashda javondagi haqiqiy yakuniy miqdorni kiriting. Farq o‘rtacha tannarxda qayd etiladi.")}</p>}
        {lineEditor(lines,setLines,['opening','receipt'].includes(kind))}
        {kind==='receipt' && <label>{ui("Yetkazib beruvchi")}<input value={supplier} maxLength={200} onChange={event=>setSupplier(event.target.value)} className={`block ${inputClass}`} /></label>}
        <label>{ui("Sabab yoki izoh")}<input required maxLength={1000} value={note} onChange={event=>setNote(event.target.value)} className={`block w-full ${inputClass}`} /></label>
        <button className="p-2 border rounded">{ui("Hujjatni tasdiqlash")}</button>
      </form>
      <form onSubmit={event=>{event.preventDefault();act(async()=>{await api.post('/stats/inventory/recipes',{restaurant_id:restaurantId,menu_item_id:Number(dish),yield_quantity:yieldQuantity,lines:serializeLines(recipeLines,false)});});}} className="p-4 border rounded space-y-3">
        <h3 className="font-bold">{ui("Yangi retsept versiyasi")}</h3>
        <label>{ui("Taom")}<select required value={dish} onChange={event=>setDish(event.target.value)} className={`ml-2 ${inputClass}`}><option value="">{ui("Tanlang")}</option>{menu.map(item=><option key={item.id} value={item.id}>{item.name} ({item.unit})</option>)}</select></label>
        <label className="block">{ui("Retsept nechta asosiy taom birligiga")}<input required type="number" min="0.000001" step="0.000001" value={yieldQuantity} onChange={event=>setYieldQuantity(event.target.value)} className={`ml-2 w-28 ${inputClass}`} /></label>
        {lineEditor(recipeLines,setRecipeLines,false)}
        <button className="p-2 border rounded">{ui("Retsept versiyasini saqlash")}</button>
        <p className="text-sm text-theme-muted">{ui("Yangi savdo yangi versiyani oladi. Oldingi sarf va tannarx o‘zgarmaydi.")}</p>
      </form>
      <details><summary>{ui("Saqlangan retseptlar (")}{recipes.length})</summary>{recipes.map(recipe=><div key={recipe.id} className="p-3 border-b"><strong>{recipe.name} {ui("· versiya #")}{recipe.id}</strong><p>{recipe.yield_quantity} {recipe.output_unit} {ui("uchun:")}</p>{recipe.lines.map(line=><p key={line.item_id}>{line.name}: {line.quantity} {line.unit}</p>)}</div>)}</details>
      <section className="space-y-2"><h3 className="font-bold">{ui("Ombor hujjatlari")}</h3>{documents.map(doc=><details key={doc.id} className="p-3 border rounded"><summary>#{doc.id} · {kinds[doc.kind]||({consumption:'Hisob yopilishidagi sarf',reversal:'Qaytarish'}[doc.kind])} · {doc.user_name}</summary><p>{doc.note}</p>{doc.lines.map((line,index)=><p key={index}>{line.name}: {line.quantity} {line.unit} · {line.value} {ui("so‘m")}</p>)}{doc.kind!=='reversal' && <button onClick={async ()=>{const reason=await appPrompt(ui('Omborga qaytarish sababi (savdo puli o‘zgarmaydi):'));if(reason)act(()=>postDocument({restaurant_id:restaurantId,kind:'reversal',reverses_id:doc.id,note:reason,lines:[]}));}} className="mt-2 p-2 border rounded">{ui("Hujjatni qaytarish")}</button>}</details>)}</section>
      <div className="flex gap-3"><button disabled={documentPage===0} onClick={()=>setDocumentPage(value=>value-1)}>{ui("Oldingi hujjatlar")}</button><span>{documentPage+1}{ui("-sahifa")}</span><button disabled={documents.length<50} onClick={()=>setDocumentPage(value=>value+1)}>{ui("Keyingi hujjatlar")}</button></div>
    </fieldset>
  </div>;
}
