import React,{createContext,useContext,useCallback,useEffect,useMemo,useState} from 'react';
import {useWebSocket} from '../../../context/WebSocketContext';
import { useUiLabel } from '../../../context/LanguageContext';
import { RefreshCw } from 'lucide-react';
import PeriodFilter from './PeriodFilter';
import {periodRange} from './periods';

const Context=createContext(null);
export function ReportPeriodProvider({children, active}) {
  const [range,setRange]=useState(()=>periodRange('today'));
  const [preset,setPreset]=useState('today');
  const [revision,setRevision]=useState(0);
  const [compare,setCompare]=useState(false);
  const [reportKind,setReportKind]=useState('summary');
  const { addEventListener, connected } = useWebSocket();
  const refresh = useCallback(() => {
    if (preset !== 'custom') setRange(periodRange(preset));
    setRevision(n => n + 1);
  }, [preset]);
  useEffect(() => {
    if (!active) return;
    let timer;
    const update = () => {
      if (document.hidden || timer) return;
      // Period endpoints have second precision. Include the entire payment second.
      timer = setTimeout(() => { timer = null; refresh(); }, 1100);
    };
    update();
    const unsubscribers = ['order_paid', 'shift_closed'].map(type => addEventListener(type, update));
    window.addEventListener('restaron:ws-open', update);
    document.addEventListener('visibilitychange', update);
    const poll = !connected && setInterval(update, 15000);
    return () => {
      unsubscribers.forEach(unsubscribe => unsubscribe()); clearTimeout(timer); clearInterval(poll);
      window.removeEventListener('restaron:ws-open', update);
      document.removeEventListener('visibilitychange', update);
    };
  }, [active, addEventListener, connected, refresh]);
  const value=useMemo(()=>({range,preset,revision,compare,setCompare,reportKind,setReportKind,shared:true,
    setPeriod:(next,key='custom')=>{setRange(next);setPreset(key);},
    refresh
  }),[range,preset,revision,compare,reportKind,refresh]);
  return <Context.Provider value={value}>{children}</Context.Provider>;
}
export function useReportPeriod() {
  const context=useContext(Context);
  const [range,setRange]=useState(()=>periodRange('24h'));
  const [preset,setPreset]=useState('24h');
  const [revision,setRevision]=useState(0);
  return context||{range,preset,revision,shared:false,setPeriod:(next,key='custom')=>{setRange(next);setPreset(key);},refresh:()=>setRevision(n=>n+1)};
}
export function ReportPeriodBar({ overview }) {
  const ui = useUiLabel();
  const period=useReportPeriod();
  if(overview) return <div className="mb-3" data-testid="shared-report-period">
    <PeriodFilter range={period.range} preset={period.preset} onChange={period.setPeriod} simple>
      <div className="flex items-center gap-2 text-sm text-theme-muted">
        <label className="flex min-h-[44px] items-center gap-2"><input type="checkbox" checked={period.compare}
          onChange={event=>period.setCompare(event.target.checked)}/>{ui("Oldingi davr bilan taqqoslash")}</label>
        <button type="button" title={ui("Hisobotlarni yangilash")} aria-label={ui("Hisobotlarni yangilash")} onClick={period.refresh} className="p-3"><RefreshCw size={18}/></button>
      </div>
    </PeriodFilter>
  </div>;
  return <div className="mb-4 space-y-2" data-testid="shared-report-period">
    <PeriodFilter range={period.range} preset={period.preset} onChange={period.setPeriod} compact />
    <div className="flex flex-wrap items-center gap-3 text-sm">
      <button type="button" onClick={period.refresh} className="min-h-[44px] px-3 rounded-lg border border-theme-border">{ui("Hisobotlarni yangilash")}</button>

    </div>
  </div>;
}
