import { useUiLabel } from '../../context/LanguageContext';
import {useReportPeriod} from './reports/ReportPeriodContext';
import React, { useState, useEffect, useRef } from 'react';
import api from '../../utils/api';
import { reportDateRange } from '../../utils/reportDates';
import {
  Receipt,
  Printer,
  Search,
  Calendar,
  Clock,
  Archive,
  RefreshCw,
  CreditCard,
  Coins,
  Smartphone,
  Wallet,
  ShieldCheck,
  FileText
} from 'lucide-react';
import ThermalReceiptModal from '../../components/ThermalReceiptModal';
import { appAlert } from '../../utils/appDialog';

export const ReceiptsArchiveTab = ({ restaurantId }) => {
  const ui = useUiLabel();
  const {revision} = useReportPeriod();
  const [receipts, setReceipts] = useState([]);
  const [loading, setLoading] = useState(true);
  const [search, setSearch] = useState('');
  const [receiptType, setReceiptType] = useState('');
  const [paymentMethod, setPaymentMethod] = useState('');
  const [dateMode, setDateMode] = useState('all');
  const [{ start: fromDay, end: toDay }, setRange] = useState(() => reportDateRange('all'));
  const [submittedSearch, setSubmittedSearch] = useState('');
  const [page, setPage] = useState(0);
  const [error, setError] = useState('');
  const requestRef = useRef(0);

  const selectDates = (mode, range) => {
    setPage(0);
    setDateMode(mode);
    setRange(range);
  };

  useEffect(() => {
    if (dateMode !== 'today') return;
    const update = () => {
      const today = reportDateRange('today');
      if (fromDay !== today.start) {
        setRange(today);
        setPage(0);
      }
    };
    const timer = setInterval(update, 15000);
    window.addEventListener('focus', update);
    document.addEventListener('visibilitychange', update);
    return () => {
      clearInterval(timer);
      window.removeEventListener('focus', update);
      document.removeEventListener('visibilitychange', update);
    };
  }, [dateMode, fromDay]);

  // Thermal Receipt Modal
  const [thermalModalOpen, setThermalModalOpen] = useState(false);
  const [thermalRawText, setThermalRawText] = useState('');
  const [thermalPrintDocument, setThermalPrintDocument] = useState(null);
  const [thermalReceiptId, setThermalReceiptId] = useState(null);
  const [thermalTitle, setThermalTitle] = useState('Arxiv Cheki');
  const [reprintingId, setReprintingId] = useState(null);

  const fetchReceipts = async () => {
    const request = ++requestRef.current;
    if (fromDay && toDay && fromDay > toDay) {
      setError('Boshlanish sanasi tugash sanasidan katta bo‘lmasin.'); setReceipts([]); setLoading(false); return;
    }
    setLoading(true);
    setError('');
    try {
      const params = new URLSearchParams({ restaurant_id: restaurantId, limit: '100', offset: String(page * 100) });
      if (submittedSearch) params.append('search', submittedSearch);
      if (fromDay) params.append('from_day', fromDay);
      if (toDay) params.append('to_day', toDay);
      if (receiptType) params.append('receipt_type', receiptType);
      if (paymentMethod) params.append('payment_method', paymentMethod);

      const data = await api.get(`/receipts/?${params.toString()}`);
      if (request === requestRef.current) setReceipts(data || []);
    } catch (err) {
      console.error('Error fetching receipts archive:', err);
      if (request === requestRef.current) { setError(err.message || 'Cheklar yuklanmadi.'); setReceipts([]); }
    } finally {
      if (request === requestRef.current) setLoading(false);
    }
  };

  useEffect(() => {
    fetchReceipts();
    return () => { requestRef.current += 1; };
  }, [restaurantId, receiptType, paymentMethod, fromDay, toDay, submittedSearch, page, revision]);

  const handleSearchSubmit = (e) => {
    e.preventDefault();
    setPage(0); setSubmittedSearch(search.trim());
    if (page === 0 && submittedSearch === search.trim()) fetchReceipts();
  };

  // Reprint Receipt from Archive
  const handleReprint = async (r) => {
    setReprintingId(r.id);
    try {
      const res = await api.get(`/receipts/${r.id}`);
      if (!res.raw_text) throw new Error('Bu chekda saqlangan matn yo‘q.');
      setThermalRawText(res.raw_text);
      setThermalReceiptId(res.id);
      setThermalPrintDocument(res.print_document || null);
      setThermalTitle(ui("Chek #{0} (Arxivdan)", r.receipt_number));
      setThermalModalOpen(true);
    } catch (err) {
      appAlert((ui(err.message) || ui('Chek matnini yuklashda xatolik')));
    } finally {
      setReprintingId(null);
    }
  };

  return (
    <div className="space-y-6 animate-fade-in">
      {/* Header */}
      <div className="p-6 rounded-3xl glass-card border border-theme-border bg-theme-surface/85 shadow-xl flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div>
          <div className="flex items-center gap-2 text-theme-primary text-xs font-bold uppercase tracking-wider mb-1">
            <Archive className="w-4 h-4" />
            <span>{ui("3 Yillik Tarixiy Xotira")}</span>
          </div>
          <h2 className="text-xl sm:text-2xl font-black text-white">
            {ui("Cheklar Arxivi (Xprinter Re-print)")}
          </h2>
          <p className="text-xs text-theme-muted mt-1">
            {ui("Chiqarilgan har bir kassa cheki va oshxona begunogi 3 yilgacha arxivda saqlanadi va istalgan paytda qayta chop etiladi.")}
          </p>
        </div>

        <button
          onClick={fetchReceipts}
          className="self-start sm:self-auto p-2.5 rounded-xl bg-white/5 hover:bg-white/10 border border-white/10 text-white text-xs flex items-center gap-2 font-semibold transition-all"
        >
          <RefreshCw className={`w-4 h-4 ${loading ? 'animate-spin' : ''}`} />
          <span>{ui("Yangilash")}</span>
        </button>
      </div>

      {/* Security & Retention Info Banner */}
      <div className="p-4 rounded-2xl bg-emerald-500/10 border border-emerald-500/30 flex items-center gap-3 text-xs text-emerald-300">
        <ShieldCheck className="w-5 h-5 shrink-0 text-emerald-400" />
        <div>
          <span className="font-bold">{ui("O'zgarmas Xavfsiz Saqlov:")}</span> {ui("Har bir chekning to'liq termo-shakl matni, to'lov turlari va ofitsiant imzosi arxivlangan. Ichki tekshiruv uchun saqlangan nusxalar.")}
        </div>
      </div>

      {/* Umumiy hisobot — ro'yxatdagi TO'LANGAN cheklar bo'yicha */}
      {(() => {
        // Oshxona begunoklari pul emas — ularni hisobga qo'shmaymiz.
        const paid = receipts.filter(
          (r) => r.receipt_type === 'final_bill' && (r.total_amount || 0) > 0
        );
        const jami = paid.reduce((s, r) => s + (r.total_amount || 0), 0);
        const byMethod = (m) =>
          paid.filter((r) => r.payment_method === m).reduce((s, r) => s + (r.total_amount || 0), 0);
        const naqd = byMethod('cash');
        const karta = byMethod('card');
        const click = byMethod('click');
        const nasiya = byMethod('debt');

        const Karta = ({ nom, qiymat, rang, soni }) => (
          <div className={`p-3.5 rounded-2xl border bg-black/30 ${rang}`}>
            <div className="text-[11px] font-bold text-theme-muted uppercase tracking-wider">
              {ui(nom)}
            </div>
            <div className="text-lg font-black text-white font-mono mt-1">
              {Math.round(qiymat).toLocaleString()} <span className="text-xs font-bold">{ui("so'm")}</span>
            </div>
            {soni !== undefined && (
              <div className="text-[10px] text-theme-muted mt-0.5">{soni} {ui("ta chek")}</div>
            )}
          </div>
        );

        return (
          <div className="p-4 rounded-2xl bg-theme-surface/70 border border-theme-border/70 space-y-3">
            <div className="flex items-center justify-between flex-wrap gap-2">
              <h3 className="text-sm font-black text-white">
                {ui("📊 Umumiy hisobot — to'langan cheklar")}
              </h3>
              <span className="text-[11px] text-theme-muted">
                {ui("Quyidagi ro'yxatdagi")} {paid.length} {ui("ta chek bo'yicha")}
                {(receiptType || paymentMethod || submittedSearch || fromDay || toDay) ? ui(' (filtr qo\'llangan)') : ''}
              </span>
            </div>
            <div className="grid grid-cols-2 lg:grid-cols-5 gap-2.5">
              <Karta nom="Jami tushum" qiymat={jami} soni={paid.length}
                     rang="border-emerald-500/40" />
              <Karta nom="💵 Naqd" qiymat={naqd} rang="border-theme-border" />
              <Karta nom="💳 Karta" qiymat={karta} rang="border-theme-border" />
              <Karta nom="📲 Click" qiymat={click} rang="border-theme-border" />
              <Karta nom="📝 Nasiya" qiymat={nasiya} rang="border-amber-500/40" />
            </div>
          </div>
        );
      })()}

      {/* Filter and Search Bar */}
      <div className="p-4 rounded-2xl bg-black/40 border border-theme-border/70 flex flex-wrap items-center justify-between gap-3">
        <div className="flex flex-wrap items-center gap-2">
          <><label className="text-xs text-theme-muted">{ui("Sanadan (Toshkent)")}
            <input type="date" aria-label={ui("Boshlanish sanasi")} value={fromDay} onChange={e => selectDates('custom', { start: e.target.value, end: toDay })} className="block min-h-[44px] rounded-xl px-3 bg-theme-surface border border-theme-border text-white" />
          </label>
          <label className="text-xs text-theme-muted">{ui("Sanagacha (shu kun ham)")}
            <input type="date" aria-label={ui("Tugash sanasi")} value={toDay} onChange={e => selectDates('custom', { start: fromDay, end: e.target.value })} className="block min-h-[44px] rounded-xl px-3 bg-theme-surface border border-theme-border text-white" />
          </label>
          <button type="button" aria-pressed={dateMode === 'today'} onClick={() => selectDates('today', reportDateRange('today'))} className="min-h-[44px] px-3 text-xs aria-pressed:text-theme-primary">{ui("Bugun")}</button>
          <button type="button" aria-pressed={dateMode === 'yesterday'} onClick={() => selectDates('yesterday', reportDateRange('yesterday'))} className="min-h-[44px] px-3 text-xs aria-pressed:text-theme-primary">{ui("Kecha")}</button>
          <button type="button" aria-pressed={dateMode === 'all'} onClick={() => selectDates('all', { start: '', end: '' })} className="min-h-[44px] px-3 text-xs aria-pressed:text-theme-primary">{ui("Barcha kunlar")}</button>
          </>
          {/* Receipt Type Filter */}
          <select
            value={receiptType}
            onChange={(e) => { setReceiptType(e.target.value); setPage(0); }}
            className="px-3 py-1.5 rounded-xl bg-theme-surface border border-theme-border text-white text-xs focus:outline-none focus:border-theme-primary"
          >
            <option value="">{ui("Barcha Chek Turlari")}</option>
            <option value="final_bill">{ui("Hisob Cheklari (Final Bill)")}</option>
            <option value="pre_check">{ui("Oraliq Cheklar (Pre-check)")}</option>
            <option value="kitchen">{ui("Oshxona Begunoklari (Kitchen)")}</option>
          </select>

          {/* Payment Method Filter */}
          <select
            value={paymentMethod}
            onChange={(e) => { setPaymentMethod(e.target.value); setPage(0); }}
            className="px-3 py-1.5 rounded-xl bg-theme-surface border border-theme-border text-white text-xs focus:outline-none focus:border-theme-primary"
          >
            <option value="">{ui("Barcha To'lovlar")}</option>
            <option value="cash">{ui("Naqd pul")}</option>
            <option value="card">Uzcard / Humo</option>
            <option value="click">{ui("Click / Payme")}</option>
            <option value="debt">{ui("Nasiya / Qarz")}</option>
          </select>
        </div>

        {/* Search */}
        <form onSubmit={handleSearchSubmit} className="flex items-center gap-2">
          <div className="relative">
            <Search className="w-3.5 h-3.5 absolute left-3 top-2.5 text-zinc-400" />
            <input
              type="text"
              placeholder={ui("Chek, ofitsiant yoki Xona 2…")}
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              className="pl-8 pr-3 py-1.5 rounded-xl bg-theme-surface border border-theme-border text-white text-xs focus:outline-none focus:border-theme-primary w-48 sm:w-64"
            />
          </div>
          <button
            type="submit"
            className="px-3 py-1.5 rounded-xl bg-white/10 hover:bg-white/20 text-white text-xs font-semibold transition-colors"
          >
            {ui("Izlash")}
          </button>
          {(search || submittedSearch || receiptType || paymentMethod || dateMode !== 'all') && <button type="button"
            onClick={() => { setSearch(''); setSubmittedSearch(''); setReceiptType(''); setPaymentMethod(''); selectDates('all', reportDateRange('all')); }}
            className="underline text-xs">{ui("Filtrlarni tozalash")}</button>}
        </form>
      </div>

      {error && <p role="alert" className="p-3 rounded-xl bg-red-950 text-red-200">{ui(error)}</p>}
      {/* Receipts Table */}
      <div className="rounded-3xl glass-card border border-theme-border overflow-hidden shadow-2xl">
        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead className="bg-black/50 text-theme-muted uppercase tracking-wider text-[11px] border-b border-theme-border">
              <tr>
                <th className="py-3 px-3.5 font-bold">{ui("Chek Raqami")}</th>
                <th className="py-3 px-3 font-bold">{ui("Sana va Vaqt")}</th>
                <th className="py-3 px-3 font-bold">{ui("Stol / Xona")}</th>
                <th className="py-3 px-3 font-bold">{ui("Ofitsiant")}</th>
                <th className="py-3 px-3 font-bold">{ui("To'lov Turi")}</th>
                <th className="py-3 px-3 font-bold text-right">{ui("Xizmat Haqi")}</th>
                <th className="py-3 px-3.5 font-bold text-right text-white">{ui("Jami Summa")}</th>
                <th className="py-3 px-3.5 font-bold text-center">Xprinter</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-theme-border/40 font-mono">
              {loading ? (
                <tr>
                  <td colSpan={8} className="py-12 text-center text-theme-muted font-sans text-xs">
                    <RefreshCw className="w-6 h-6 mx-auto animate-spin mb-2 text-theme-primary" />
                    <span>{ui("Arxiv cheklari yuklanmoqda...")}</span>
                  </td>
                </tr>
              ) : receipts.length === 0 ? (
                <tr>
                  <td colSpan={8} className="py-12 text-center text-theme-muted font-sans text-xs">
                    {ui("Ushbu parametrlar bo'yicha arxiv cheklari topilmadi")}
                  </td>
                </tr>
              ) : (
                receipts.map((r) => {
                  const pMethod = r.payment_method;
                  return (
                    <tr key={r.id} className="hover:bg-white/5 transition-colors text-zinc-300">
                      <td className="py-3 px-3.5 text-theme-primary font-bold">
                        #{r.receipt_number}
                      </td>
                      <td className="py-3 px-3 text-zinc-400 text-[11px] whitespace-nowrap">
                        {r.created_at ? new Date(r.created_at).toLocaleString('uz-UZ', { timeZone: 'Asia/Tashkent' }) : '—'}
                      </td>
                      <td className="py-3 px-3 font-bold text-white font-sans whitespace-nowrap">
                        {r.table_name || '—'}
                      </td>
                      <td className="py-3 px-3 font-sans text-zinc-300 whitespace-nowrap">
                        {r.waiter_name || '—'}
                      </td>
                      <td className="py-3 px-3 font-sans text-xs">
                        <span className="inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-full text-[10px] font-bold bg-white/5 border border-white/10 text-zinc-300">
                          {pMethod === 'cash' && <Coins className="w-3 h-3 text-emerald-400" />}
                          {pMethod === 'card' && <CreditCard className="w-3 h-3 text-blue-400" />}
                          {pMethod === 'click' && <Smartphone className="w-3 h-3 text-cyan-400" />}
                          {pMethod === 'debt' && <Wallet className="w-3 h-3 text-amber-400" />}
                          <span>{pMethod === 'cash' ? ui('Naqd') : pMethod === 'card' ? ui('Karta') : pMethod === 'click' ? 'Click' : pMethod === 'debt' ? ui('Nasiya') : pMethod || '—'}</span>
                        </span>
                      </td>
                      <td className="py-3 px-3 text-right text-zinc-400">
                        {r.service_fee_amount > 0 ? `${r.service_fee_amount.toLocaleString()}${r.service_fee_percent ? ` (${r.service_fee_percent}%)` : ''}` : '0%'}
                      </td>
                      <td className="py-3 px-3.5 text-right font-black text-white text-sm">
                        {r.total_amount?.toLocaleString()} {ui("so'm")}
                      </td>
                      <td className="py-3 px-3.5 text-center font-sans">
                        <button
                          onClick={() => handleReprint(r)}
                          disabled={reprintingId === r.id}
                          className="px-3 py-1.5 rounded-xl bg-theme-primary/15 hover:bg-theme-primary/25 border border-theme-primary/40 text-theme-primary hover:text-white text-xs font-bold flex items-center justify-center gap-1.5 transition-all shadow-sm active:scale-95 disabled:opacity-50 mx-auto"
                        >
                          <Printer className={`w-3.5 h-3.5 ${reprintingId === r.id ? 'animate-pulse' : ''}`} />
                          <span>{reprintingId === r.id ? ui('Yuklanmoqda...') : ui('Ko‘rish / chop etish')}</span>
                        </button>
                      </td>
                    </tr>
                  );
                })
              )}
            </tbody>
          </table>
        </div>
      </div>

      <div className="flex items-center justify-between gap-3 text-sm">
        <button type="button" disabled={loading || page === 0} onClick={() => setPage(p => p - 1)} className="min-h-[44px] px-4 rounded-xl bg-theme-surface border border-theme-border disabled:opacity-40">{ui("Oldingi")}</button>
        <span>{page + 1}{ui("-sahifa ·")} {receipts.length} {ui("ta chek")}</span>
        <button type="button" disabled={loading || receipts.length < 100} onClick={() => setPage(p => p + 1)} className="min-h-[44px] px-4 rounded-xl bg-theme-surface border border-theme-border disabled:opacity-40">{ui("Keyingi")}</button>
      </div>
      {/* Realistic Thermal Receipt Modal for Xprinter */}
      <ThermalReceiptModal
        isOpen={thermalModalOpen}
        onClose={() => setThermalModalOpen(false)}
        title={thermalTitle}
        rawText={thermalRawText}
        printDocument={thermalPrintDocument}
        receiptId={thermalReceiptId}
        restaurantId={restaurantId}
        paperWidth={80}
      />
    </div>
  );
};

export default ReceiptsArchiveTab;
