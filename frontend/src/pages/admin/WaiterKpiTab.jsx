import { useUiLabel } from '../../context/LanguageContext';
import React, { useState, useEffect, useRef } from 'react';
import api from '../../utils/api';
import {useReportPeriod} from './reports/ReportPeriodContext';
import PeriodFilter from './reports/PeriodFilter';
import ReportWorkspace from './reports/ReportWorkspace';
import StaffStatusFilter, { staffStatuses } from '../../components/StaffStatusFilter';
import { Award, DollarSign, RefreshCw } from 'lucide-react';

export const WaiterKpiTab = ({ restaurantId }) => {
  const ui = useUiLabel();
  const [waiterList, setWaiterList] = useState([]);
  const [staffStatus, setStaffStatus] = useState('active');
  const [loading, setLoading] = useState(true);
  const [reportError, setReportError] = useState(null);
  const reportRequest = useRef(0);
  const period=useReportPeriod();

  const fetchKpi = async () => {
    const request = ++reportRequest.current;
    setLoading(true);
    setReportError(null);
    try {
      const data = await api.get(
        `/stats/waiter-kpi-detail?${new URLSearchParams({restaurant_id:restaurantId,from_at:period.range.from,to_at:period.range.to,staff_status:staffStatus})}`
      );
      if (request === reportRequest.current) setWaiterList(data || []);
    } catch (err) {
      if (request === reportRequest.current) {
        setWaiterList([]);
        setReportError(err.message || 'Hisobotni yuklab bo‘lmadi');
      }
    } finally {
      if (request === reportRequest.current) setLoading(false);
    }
  };

  useEffect(() => {
    fetchKpi();
    return () => { reportRequest.current++; };
  }, [restaurantId, period.range.from, period.range.to, period.revision, staffStatus]);

  // Aggregate totals
  const totalSalesAll = waiterList.reduce((acc, w) => acc + (w.total_sales || 0), 0);
  const totalOrdersAll = waiterList.reduce((acc, w) => acc + (w.orders_count || 0), 0);

  // Sorted by sales desc
  const sortedWaiters = [...waiterList].sort((a, b) => (b.total_sales || 0) - (a.total_sales || 0));

  return (
    <div className="space-y-6 animate-fade-in">
      {reportError && <div role="alert" className="p-4 rounded-xl bg-red-500/10 text-red-300">{ui(reportError)}</div>}
      {/* Header */}
      <div className="p-6 rounded-3xl glass-card border border-theme-border bg-theme-surface/85 shadow-xl flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div>
          <h2 className="text-xl sm:text-2xl font-black text-white">{ui("Ofitsiantlar savdosi")}</h2>
          <p className="text-xs text-theme-muted mt-1">{ui("Tanlangan davrda yopilgan buyurtmalar bo‘yicha.")}</p>
        </div>

        <button
          onClick={fetchKpi}
          className="self-start sm:self-auto p-2.5 rounded-xl bg-white/5 hover:bg-white/10 border border-white/10 text-white text-xs flex items-center gap-2 font-semibold transition-all"
        >
          <RefreshCw className={`w-4 h-4 ${loading ? 'animate-spin' : ''}`} />
          <span>{ui("Yangilash")}</span>
        </button>
      </div>

      {!period.shared&&<PeriodFilter range={period.range} onChange={period.setPeriod}/>}
      <StaffStatusFilter value={staffStatus} onChange={setStaffStatus} />
      {/* Metric Cards */}
      {!reportError && <>
      <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
        <div className="p-5 rounded-3xl glass-card border border-theme-border bg-theme-surface flex items-center gap-4">
          <div className="w-12 h-12 rounded-2xl bg-emerald-500/20 text-emerald-400 flex items-center justify-center shrink-0">
            <DollarSign className="w-6 h-6" />
          </div>
          <div>
            <div className="text-xs text-theme-muted font-bold uppercase">{ui("Jami ofitsiantlar savdosi")}</div>
            <div className="text-xl font-black text-white font-mono mt-0.5">
              {totalSalesAll.toLocaleString()} {ui("so'm")}
            </div>
            <div className="text-[11px] text-emerald-400 font-semibold mt-0.5">
              {totalOrdersAll} {ui("ta yopilgan buyurtma")}
            </div>
          </div>
        </div>

        <div className="p-5 rounded-3xl glass-card border border-theme-border bg-theme-surface flex items-center gap-4">
          <div className="w-12 h-12 rounded-2xl bg-amber-500/20 text-amber-400 flex items-center justify-center shrink-0">
            <Award className="w-6 h-6" />
          </div>
          <div>
            <div className="text-xs text-theme-muted font-bold uppercase">{ui("Tanlangan davr yetakchisi")}</div>
            <div className="text-lg font-black text-amber-300 mt-0.5 truncate max-w-[200px]">
              {sortedWaiters[0]?.total_sales > 0 ? (sortedWaiters[0].full_name || sortedWaiters[0].username) : '—'}
            </div>
            <div className="text-[11px] text-zinc-400 mt-0.5 font-mono">
              {sortedWaiters[0]?.total_sales > 0 ? ui("{0} so'm savdo", sortedWaiters[0].total_sales?.toLocaleString()) : ui('Hozircha ma\'lumot yo\'q')}
            </div>
          </div>
        </div>
      </div>

      {/* Waiters KPI Grid Cards */}
      <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 items-start gap-4">
        {loading && !waiterList.length ? (
          <div className="col-span-full py-12 text-center text-theme-muted">
            <RefreshCw className="w-6 h-6 mx-auto animate-spin mb-2 text-theme-primary" />
            <span>{ui("KPI ko'rsatkichlari hisoblanmoqda...")}</span>
          </div>
        ) : sortedWaiters.length === 0 ? (
          <div className="col-span-full py-12 text-center text-theme-muted">
            {ui("Ushbu davrda ofitsiantlar buyurtmasi mavjud emas")}
          </div>
        ) : (
          sortedWaiters.map(w => {
            const avgCheck = w.orders_count > 0 ? Math.round(w.total_sales / w.orders_count) : 0;
            return (
              <details key={w.waiter_id} className="p-4 rounded-2xl glass-card border border-theme-border bg-theme-surface">
                <summary className="cursor-pointer font-semibold">
                  {w.full_name || w.username}
                  <span className="block mt-1 text-emerald-400">
                    {ui("Savdo ·")} <strong className="tabular-nums">{w.total_sales.toLocaleString('uz-UZ')} {ui("so‘m")}</strong>
                  </span>
                  <span className="block text-xs text-theme-muted mt-1">
                    {w.orders_count} {ui("buyurtma ·")} {w.cancellation_events ?? 0} {ui("bekor qilish")}
                  </span>
                </summary>
                <div className="mt-3 pt-3 border-t border-theme-border text-sm">
                  <p className="text-theme-muted">@{w.username} · {ui(staffStatuses[w.employment_status])}</p>
                  <p>{ui("O‘rtacha chek ·")} {avgCheck.toLocaleString('uz-UZ')} {ui("so‘m")}</p>
                </div>
              </details>
            );
          })
        )}
      </div>
      </>}
      <details className="p-3 rounded-xl border border-theme-border"><summary className="min-h-[44px] cursor-pointer font-semibold">{ui("Tarixiy xodimlar savdosi va tegishli cheklar")}</summary><p className="text-sm text-theme-muted mb-3">{ui("Savdoda qayd etilgan ism saqlanadi. Bu jadval o‘chirilgan akkauntlar hamda boshqa rollardagi xodimlar savdosini ham qamrab oladi.")}</p><ReportWorkspace fixedKind="employees" restaurantId={restaurantId} canSave={false}/></details>
    </div>
  );
};

export default WaiterKpiTab;
