import { useUiLabel } from '../../context/LanguageContext';
import {useReportPeriod} from './reports/ReportPeriodContext';
import React, { useState, useEffect } from 'react';
import { createPortal } from 'react-dom';
import { useDialogFocus } from '../../hooks/useDialogFocus';
import { useNavigationOverlay } from '../../hooks/useNavigationOverlay';
import api from '../../utils/api';
import {
  Wallet,
  DollarSign,
  Phone,
  Calendar,
  Send,
  Plus,
  CheckCircle2,
  AlertCircle,
  Clock,
  Search,
  RefreshCw,
  X,
  CreditCard,
  User,
  Trash2,
  MessageSquare
} from 'lucide-react';
import { appAlert, appConfirm } from '../../utils/appDialog';

function PaymentHistory({ id }) {
  const ui = useUiLabel();
  const [rows, setRows] = useState(null);
  const [error, setError] = useState('');
  useEffect(() => {
    let active = true;
    api.get('/debts/' + id + '/payments').then(data => { if (active) setRows(data); })
      .catch(e => { if (active) setError(e.message); });
    return () => { active = false; };
  }, [id]);
  if (error) return <p role="alert">{ui(error)}</p>;
  if (!rows) return <p>{ui("Yuklanmoqda…")}</p>;
  if (!rows.length) return <p>{ui("Alohida qayd etilgan to‘lovlar yo‘q.")}</p>;
  return <ul>{rows.map((row, index) => <li key={index}>
    {new Date(row.created_at).toLocaleString('uz-UZ', {timeZone:'Asia/Tashkent'})} · {row.amount.toLocaleString()} {ui("so‘m")}
  </li>)}</ul>;
}

export const DebtsTab = ({ restaurantId }) => {
  const ui = useUiLabel();
  const {revision} = useReportPeriod();
  const [debts, setDebts] = useState([]);
  const [stats, setStats] = useState(null);
  const [loading, setLoading] = useState(true);
  const [page, setPage] = useState(0);
  const [hasMore, setHasMore] = useState(false);
  const [search, setSearch] = useState('');
  const [statusFilter, setStatusFilter] = useState(''); // '' | 'unpaid' | 'partially_paid' | 'paid'

  // Modals
  const [showAddModal, setShowAddModal] = useState(false);
  const [showPayModal, setShowPayModal] = useState(false);
  const [expandedId, setExpandedId] = useState(null);
  const [selectedDebt, setSelectedDebt] = useState(null);

  const addRef = useDialogFocus(showAddModal, () => setShowAddModal(false));
  const payRef = useDialogFocus(showPayModal, () => setShowPayModal(false));
  useNavigationOverlay('add-debt', showAddModal, setShowAddModal);
  useNavigationOverlay('pay-debt', showPayModal, setShowPayModal);

  // New Debt Form State
  const [newName, setNewName] = useState('');
  const [newPhone, setNewPhone] = useState('+998 ');
  const [newAmount, setNewAmount] = useState('');
  const [newDueDate, setNewDueDate] = useState('');
  const [newNote, setNewNote] = useState('');
  const [savingDebt, setSavingDebt] = useState(false);

  // Pay Debt Form State
  const [payAmount, setPayAmount] = useState('');
  const [payNote, setPayNote] = useState('');
  const [payingDebt, setPayingDebt] = useState(false);

  // SMS Sending state
  const [sendingSmsId, setSendingSmsId] = useState(null);
  const [smsFeedback, setSmsFeedback] = useState(null);

  const fetchDebts = async () => {
    setLoading(true);
    try {
      const params = new URLSearchParams({ restaurant_id: restaurantId });
      params.set('limit', '51');
      params.set('offset', String(page * 50));
      if (statusFilter) params.append('status_filter', statusFilter);
      if (search.trim()) params.append('search', search.trim());

      const [debtsData, statsData] = await Promise.all([
        api.get(`/debts/?${params.toString()}`),
        api.get(`/debts/stats?restaurant_id=${restaurantId}`),
      ]);

      setDebts((debtsData || []).slice(0, 50));
      setHasMore((debtsData || []).length > 50);
      setStats(statsData || null);
    } catch (err) {
      console.error('Error fetching debts:', err);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    fetchDebts();
  }, [restaurantId, statusFilter, page, revision]);

  const handleSearchSubmit = (e) => {
    e.preventDefault();
    if (page) setPage(0); else fetchDebts();
  };

  // Create Debt
  const handleCreateDebt = async (e) => {
    e.preventDefault();
    if (savingDebt) return;
    if (!newName.trim() || !newAmount) {
      appAlert(ui("Mijoz ismi va summa kiritilishi shart"));
      return;
    }
    setSavingDebt(true);
    try {
      await api.post('/debts/', {
        restaurant_id: restaurantId,
        customer_name: newName.trim(),
        customer_phone: newPhone.trim(),
        amount: parseFloat(newAmount),
        due_date: newDueDate ? new Date(newDueDate).toISOString() : null,
        note: newNote.trim() || undefined,
      });
      setShowAddModal(false);
      setNewName('');
      setNewPhone('+998 ');
      setNewAmount('');
      setNewDueDate('');
      setNewNote('');
      fetchDebts();
    } catch (err) {
      appAlert((ui(err.message) || ui("Qarz kiritishda xatolik")));
    } finally {
      setSavingDebt(false);
    }
  };

  // Pay Debt
  const handleOpenPayModal = (debt) => {
    setSelectedDebt(debt);
    setPayAmount(debt.remaining_amount);
    setPayNote('');
    setShowPayModal(true);
  };

  const handlePayDebt = async (e) => {
    e.preventDefault();
    if (!payAmount || parseFloat(payAmount) <= 0) {
      appAlert(ui("To'lov summasini kiriting"));
      return;
    }
    setPayingDebt(true);
    try {
      await api.patch(`/debts/${selectedDebt.id}/pay`, {
        payment_amount: parseFloat(payAmount),
        note: payNote.trim() || undefined,
      });
      setShowPayModal(false);
      setSelectedDebt(null);
      fetchDebts();
    } catch (err) {
      appAlert((ui(err.message) || ui("To'lovni qabul qilishda xatolik")));
    } finally {
      setPayingDebt(false);
    }
  };

  // Send SMS Reminder
  const handleSendSms = async (debt) => {
    if (!debt.customer_phone || debt.customer_phone.length < 9) {
      appAlert(ui("Mijoz telefon raqami noto'g'ri kiritilgan"));
      return;
    }

    if (!await appConfirm(ui("{0} raqamiga ({1}) qarz haqida SMS eslatma yuborilsinmi?", debt.customer_name, debt.customer_phone))) {
      return;
    }

    setSendingSmsId(debt.id);
    setSmsFeedback(null);
    try {
      const res = await api.post(`/debts/${debt.id}/send-sms`, {});
      setSmsFeedback({
        debtId: debt.id,
        success: true,
        message: ui("SMS yuborildi: \"{0}\"", res.message_sent),
      });
      fetchDebts();
      setTimeout(() => setSmsFeedback(null), 5000);
    } catch (err) {
      appAlert((ui(err.message) || ui("SMS yuborishda xatolik yuz berdi")));
    } finally {
      setSendingSmsId(null);
    }
  };

  // Delete Debt
  const handleDeleteDebt = async (debtId, customerName) => {
    if (!await appConfirm(ui("\"{0}\"ning ushbu qarz qaydini o'chirishni xohlaysizmi?", customerName))) {
      return;
    }
    try {
      await api.delete(`/debts/${debtId}`);
      fetchDebts();
    } catch (err) {
      appAlert((ui(err.message) || ui("O'chirishda xatolik")));
    }
  };

  return (
    <div className="space-y-6 animate-fade-in">
      {/* Header */}
      <div className="p-6 rounded-3xl glass-card border border-theme-border bg-theme-surface/85 shadow-xl flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div>
          <h2 className="text-2xl font-bold">{ui("Qarzlar")}</h2>
        </div>

        <div className="flex items-center gap-2.5">
          <button
            onClick={() => setShowAddModal(true)}
            className="px-4 py-2.5 rounded-xl bg-theme-primary hover:bg-theme-primary-hover text-white text-xs font-bold shadow-glow flex items-center gap-2 transition-all active:scale-95"
          >
            <Plus className="w-4 h-4" />
            <span>{ui("Yangi Nasiya Kiritish")}</span>
          </button>

          <button
            onClick={fetchDebts}
            className="p-2.5 rounded-xl bg-white/5 hover:bg-white/10 border border-white/10 text-white text-xs transition-all"
            title={ui("Yangilash")}
          >
            <RefreshCw className={`w-4 h-4 ${loading ? 'animate-spin' : ''}`} />
          </button>
        </div>
      </div>

      <p className="p-4 rounded-xl bg-theme-surface">{ui("Qolgan jami qarz")} <strong>{stats ? stats.total_remaining_amount?.toLocaleString() + ui(" so‘m") : "—"}</strong></p>

      {/* SMS feedback banner if recently sent */}
      {smsFeedback && (
        <div className="p-3.5 rounded-2xl bg-cyan-500/15 border border-cyan-500/40 text-cyan-300 text-xs font-semibold flex items-center gap-2.5 animate-fade-in">
          <Send className="w-4 h-4 text-cyan-400" />
          <span>{smsFeedback.message}</span>
        </div>
      )}

      {/* Filters & Search */}
      <div className="p-4 rounded-2xl bg-black/40 border border-theme-border/70 flex flex-wrap items-center justify-between gap-3">
        {/* Status Tabs */}
        <div className="flex items-center gap-1.5 overflow-x-auto">
          {[
            { key: '', label: 'Barchasi' },
            { key: 'unpaid', label: "To'lanmagan" },
            { key: 'partially_paid', label: 'Qisman to\'langan' },
            { key: 'paid', label: 'Yopilgan' },
          ].map((item) => (
            <button
              key={item.key}
              onClick={() => { setPage(0); setStatusFilter(item.key); }}
              className={`px-3 py-1.5 rounded-xl text-xs font-bold transition-all whitespace-nowrap ${
                statusFilter === item.key
                  ? 'bg-amber-500 text-black shadow-md'
                  : 'bg-theme-surface text-theme-muted hover:text-white border border-theme-border'
              }`}
            >
              {ui(item.label)}
            </button>
          ))}
        </div>

        {/* Search */}
        <form onSubmit={handleSearchSubmit} className="flex items-center gap-2">
          <div className="relative">
            <Search className="w-3.5 h-3.5 absolute left-3 top-2.5 text-zinc-400" />
            <input
              type="text"
              placeholder={ui("Ism yoki telefon qidirish...")}
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              className="pl-8 pr-3 py-1.5 rounded-xl bg-theme-surface border border-theme-border text-white text-xs focus:outline-none focus:border-amber-400 w-48 sm:w-64"
            />
          </div>
          <button
            type="submit"
            className="px-3 py-1.5 rounded-xl bg-white/10 hover:bg-white/20 text-white text-xs font-semibold transition-colors"
          >
            {ui("Qidirish")}
          </button>
        </form>
      </div>

      {/* Debts Table */}
      <div className="rounded-3xl glass-card border border-theme-border overflow-hidden shadow-2xl">
        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead className="bg-black/50 text-theme-muted uppercase tracking-wider text-[11px] border-b border-theme-border">
              <tr>
                <th className="py-3 px-3.5 font-bold">{ui("Mijoz")}</th>
                <th className="py-3 px-3 font-bold">{ui("Telefon")}</th>
                <th className="py-3 px-3 font-bold text-right">{ui("Qarz Summasi")}</th>
                <th className="py-3 px-3 font-bold text-right text-emerald-400">{ui("To'langan")}</th>
                <th className="py-3 px-3 font-bold text-right text-rose-400">{ui("Qoldiq")}</th>
                <th className="py-3 px-3 font-bold">{ui("Muddati")}</th>
                <th className="py-3 px-3 font-bold text-center">{ui("Holat")}</th>
                <th className="py-3 px-3 font-bold text-center">{ui("SMS Holati")}</th>
                <th className="py-3 px-3.5 font-bold text-center">{ui("Amallar")}</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-theme-border/40 font-mono">
              {loading ? (
                <tr>
                  <td colSpan={9} className="py-12 text-center text-theme-muted font-sans text-xs">
                    <RefreshCw className="w-6 h-6 mx-auto animate-spin mb-2 text-theme-primary" />
                    <span>{ui("Qarzlar yuklanmoqda...")}</span>
                  </td>
                </tr>
              ) : debts.length === 0 ? (
                <tr>
                  <td colSpan={9} className="py-12 text-center text-theme-muted font-sans text-xs">
                    {ui("Nasiya qarzlar ro'yxati bo'sh")}
                  </td>
                </tr>
              ) : (
                debts.map((d) => {
                  const isPaid = d.status === 'paid';
                  const isOverdue = d.due_date && new Date(d.due_date) < new Date() && !isPaid;

                  return (
                    <React.Fragment key={d.id}><tr className="hover:bg-white/5 transition-colors text-zinc-300">
                      <td className="py-3 px-3.5 font-sans font-bold text-white text-xs">
                        <div className="flex items-center gap-2">
                          <div className="w-7 h-7 rounded-lg bg-amber-500/20 text-amber-300 flex items-center justify-center font-bold text-xs">
                            {d.customer_name?.charAt(0) || 'M'}
                          </div>
                          <div>
                            <button type="button" aria-expanded={expandedId === d.id} className="underline" onClick={() => setExpandedId(expandedId === d.id ? null : d.id)}>{d.customer_name}</button>
                            {d.note && (
                              <div className="text-[10px] text-zinc-400 font-normal truncate max-w-[150px]">
                                {d.note}
                              </div>
                            )}
                          </div>
                        </div>
                      </td>
                      <td className="py-3 px-3 text-zinc-300 text-xs">
                        {d.customer_phone || '—'}
                      </td>
                      <td className="py-3 px-3 text-right font-bold text-white">
                        {d.amount.toLocaleString()}
                      </td>
                      <td className="py-3 px-3 text-right text-emerald-300">
                        {d.paid_amount.toLocaleString()}
                      </td>
                      <td className="py-3 px-3 text-right font-black text-rose-400 text-sm">
                        {d.remaining_amount.toLocaleString()}
                      </td>
                      <td className="py-3 px-3 text-xs font-sans">
                        {d.due_date ? (
                          <span className={isOverdue ? 'text-rose-400 font-bold flex items-center gap-1' : 'text-zinc-400'}>
                            {isOverdue && <AlertCircle className="w-3.5 h-3.5" />}
                            {new Date(d.due_date).toLocaleDateString()}
                          </span>
                        ) : (
                          <span className="text-zinc-500">—</span>
                        )}
                      </td>
                      <td className="py-3 px-3 text-center font-sans">
                        <span
                          className={`inline-block px-2.5 py-0.5 rounded-full text-[10px] font-extrabold uppercase ${
                            isPaid
                              ? 'bg-emerald-500/20 text-emerald-300 border border-emerald-500/40'
                              : d.status === 'partially_paid'
                              ? 'bg-blue-500/20 text-blue-300 border border-blue-500/40'
                              : 'bg-rose-500/20 text-rose-300 border border-rose-500/40'
                          }`}
                        >
                          {isPaid ? ui("To'langan") : d.status === 'partially_paid' ? ui('Qisman') : ui('Faol')}
                        </span>
                      </td>
                      <td className="py-3 px-3 text-center text-xs font-sans text-zinc-400">
                        {d.sms_count > 0 ? (
                          <span className="text-cyan-300 font-mono font-bold">
                            {d.sms_count} {ui("marta")}
                          </span>
                        ) : (
                          <span className="text-zinc-500">{ui("Yuborilmagan")}</span>
                        )}
                      </td>
                      <td className="py-3 px-3.5 text-center font-sans">
                        <div className="flex items-center justify-center gap-1.5">
                          {/* Send SMS Button */}
                          {!isPaid && (
                            <button
                              onClick={() => handleSendSms(d)}
                              disabled={sendingSmsId === d.id}
                              className="px-2.5 py-1.5 rounded-lg bg-cyan-500/15 hover:bg-cyan-500/25 border border-cyan-500/40 text-cyan-300 text-[11px] font-bold flex items-center gap-1 transition-all disabled:opacity-50"
                              title={ui("Qarzdorga SMS eslatma yuborish")}
                            >
                              <Send className={`w-3 h-3 ${sendingSmsId === d.id ? 'animate-pulse' : ''}`} />
                              <span>{sendingSmsId === d.id ? '...' : 'SMS'}</span>
                            </button>
                          )}

                          {/* Record Payment Button */}
                          {!isPaid && (
                            <button
                              onClick={() => handleOpenPayModal(d)}
                              className="px-2.5 py-1.5 rounded-lg bg-emerald-500/15 hover:bg-emerald-500/25 border border-emerald-500/40 text-emerald-300 text-[11px] font-bold flex items-center gap-1 transition-all"
                              title={ui("To'lov qabul qilish")}
                            >
                              <CreditCard className="w-3 h-3" />
                              <span>{ui("To'lash")}</span>
                            </button>
                          )}

                          {/* Delete Button */}
                          <button
                            onClick={() => handleDeleteDebt(d.id, d.customer_name)}
                            className="p-1.5 rounded-lg bg-white/5 hover:bg-red-500/20 text-zinc-400 hover:text-red-400 transition-colors"
                            title={ui("O'chirish")}
                          >
                            <Trash2 className="w-3.5 h-3.5" />
                          </button>
                        </div>
                      </td>
                    </tr>
                    {expandedId === d.id && <tr><td colSpan={9} className="p-4">
                      <strong>{ui("To‘lovlar tarixi")}</strong><PaymentHistory id={d.id}/>
                    </td></tr>}</React.Fragment>
                  );
                })
              )}
            </tbody>
          </table>
        </div>
      </div>

      <div className="flex items-center justify-between gap-3 text-xs">
        <button disabled={loading || page === 0} onClick={() => setPage(p => p - 1)}
          className="px-3 py-2 rounded-xl bg-white/10 disabled:opacity-40">{ui("Oldingi")}</button>
        <span>{page + 1}{ui("-sahifa ·")} {debts.length} {ui("ta yozuv")}</span>
        <button disabled={loading || !hasMore} onClick={() => setPage(p => p + 1)}
          className="px-3 py-2 rounded-xl bg-white/10 disabled:opacity-40">{ui("Keyingi")}</button>
      </div>

      {/* ─── MODAL: CREATE DEBT ─────────────────────────────────────────── */}
      {showAddModal && createPortal(
        <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-black/80 backdrop-blur-md animate-fade-in">
          <div role="dialog" aria-modal="true" aria-label={ui("Yangi nasiya")} ref={addRef} className="scrollable-dialog relative w-full max-w-md rounded-3xl glass-card border border-theme-border bg-theme-surface p-6 sm:p-8 space-y-5 shadow-2xl">
            <button aria-label={ui("Yopish")} data-dialog-autofocus
              onClick={() => setShowAddModal(false)}
              className="absolute top-4 right-4 p-2 rounded-full bg-white/10 hover:bg-white/20 text-white transition-colors"
            >
              <X className="w-4 h-4" />
            </button>

            <h3 className="text-lg font-bold text-white flex items-center gap-2">
              <Wallet className="w-5 h-5 text-amber-400" />
              <span>{ui("Yangi Nasiya (Qarz) Kiritish")}</span>
            </h3>

            <form onSubmit={handleCreateDebt} className="space-y-4">
              <div>
                <label className="block text-xs font-semibold text-theme-muted mb-1">
                  {ui("Mijoz Ismi-Familiyasi: *")}
                </label>
                <input
                  type="text"
                  required
                  placeholder={ui("Masalan: Sardor Rahimov")}
                  value={newName}
                  onChange={(e) => setNewName(e.target.value)}
                  className="w-full px-3.5 py-2.5 rounded-xl bg-black/30 border border-theme-border text-xs text-white focus:outline-none focus:border-amber-400"
                />
              </div>

              <div>
                <label className="block text-xs font-semibold text-theme-muted mb-1">
                  {ui("Telefon Raqami (SMS uchun):")}
                </label>
                <input
                  type="tel"
                  placeholder="+998 90 123 45 67"
                  value={newPhone}
                  onChange={(e) => setNewPhone(e.target.value)}
                  className="w-full px-3.5 py-2.5 rounded-xl bg-black/30 border border-theme-border text-xs text-white font-mono focus:outline-none focus:border-amber-400"
                />
              </div>

              <div>
                <label className="block text-xs font-semibold text-theme-muted mb-1">
                  {ui("Qarz Summasi (so'm): *")}
                </label>
                <input
                  type="number"
                  required
                  min="1000"
                  step="500"
                  placeholder={ui("Masalan: 250000")}
                  value={newAmount}
                  onChange={(e) => setNewAmount(e.target.value)}
                  className="w-full px-3.5 py-2.5 rounded-xl bg-black/30 border border-theme-border text-sm text-white font-mono font-bold focus:outline-none focus:border-amber-400"
                />
              </div>

              <div>
                <label className="block text-xs font-semibold text-theme-muted mb-1">
                  {ui("Qaytarish Muddati (ixtiyoriy):")}
                </label>
                <input
                  type="date"
                  value={newDueDate}
                  onChange={(e) => setNewDueDate(e.target.value)}
                  className="w-full px-3.5 py-2.5 rounded-xl bg-black/30 border border-theme-border text-xs text-white font-mono focus:outline-none focus:border-amber-400"
                />
              </div>

              <div>
                <label className="block text-xs font-semibold text-theme-muted mb-1">
                  {ui("Izoh / Sababi:")}
                </label>
                <input
                  type="text"
                  placeholder={ui("Masalan: Banket hisobidan qolgan qoldiq")}
                  value={newNote}
                  onChange={(e) => setNewNote(e.target.value)}
                  className="w-full px-3.5 py-2.5 rounded-xl bg-black/30 border border-theme-border text-xs text-white focus:outline-none focus:border-amber-400"
                />
              </div>

              <div className="pt-2 flex items-center justify-end gap-2 border-t border-theme-border/60">
                <button
                  type="button"
                  onClick={() => setShowAddModal(false)}
                  className="px-4 py-2.5 rounded-xl bg-white/5 hover:bg-white/10 text-theme-muted hover:text-white text-xs font-semibold"
                >
                  {ui("Bekor qilish")}
                </button>
                <button
                  type="submit"
                  disabled={savingDebt}
                  className="px-5 py-2.5 rounded-xl bg-amber-500 hover:bg-amber-600 text-black text-xs font-bold shadow-lg disabled:opacity-50"
                >
                  {savingDebt ? ui('Saqlanmoqda...') : ui('Nasiyani Saqlash')}
                </button>
              </div>
            </form>
          </div>
        </div>
      , document.body)}

      {/* ─── MODAL: PAY DEBT ────────────────────────────────────────────── */}
      {showPayModal && selectedDebt && createPortal(
        <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-black/80 backdrop-blur-md animate-fade-in">
          <div role="dialog" aria-modal="true" aria-label={ui("Qarzni to‘lash")} ref={payRef} className="scrollable-dialog relative w-full max-w-sm rounded-3xl glass-card border border-theme-border bg-theme-surface p-6 sm:p-7 space-y-5 shadow-2xl">
            <button aria-label={ui("Yopish")} data-dialog-autofocus
              onClick={() => setShowPayModal(false)}
              className="absolute top-4 right-4 p-2 rounded-full bg-white/10 hover:bg-white/20 text-white transition-colors"
            >
              <X className="w-4 h-4" />
            </button>

            <h3 className="text-lg font-bold text-white flex items-center gap-2">
              <CreditCard className="w-5 h-5 text-emerald-400" />
              <span>{ui("Qarz To'lovini Qabul Qilish")}</span>
            </h3>

            <div className="p-3.5 rounded-2xl bg-black/30 border border-theme-border text-xs space-y-1">
              <div className="text-theme-muted">{ui("Mijoz:")} <span className="text-white font-bold">{selectedDebt.customer_name}</span></div>
              <div className="text-theme-muted">{ui("Umumiy qarz:")} <span className="text-white font-mono">{selectedDebt.amount?.toLocaleString()} {ui("so'm")}</span></div>
              <div className="text-theme-muted">{ui("Qoldiq qarz:")} <span className="text-rose-400 font-mono font-bold">{selectedDebt.remaining_amount?.toLocaleString()} {ui("so'm")}</span></div>
            </div>

            <form onSubmit={handlePayDebt} className="space-y-4">
              <div>
                <label className="block text-xs font-semibold text-theme-muted mb-1">
                  {ui("Kiritilayotgan To'lov Summasi: *")}
                </label>
                <input
                  type="number"
                  required
                  min="1000"
                  max={selectedDebt.remaining_amount}
                  step="500"
                  value={payAmount}
                  onChange={(e) => setPayAmount(e.target.value)}
                  className="w-full px-3.5 py-2.5 rounded-xl bg-black/30 border border-theme-border text-base text-emerald-300 font-mono font-black focus:outline-none focus:border-emerald-400"
                />
              </div>

              <div>
                <label className="block text-xs font-semibold text-theme-muted mb-1">
                  {ui("To'lov izohi (ixtiyoriy):")}
                </label>
                <input
                  type="text"
                  placeholder={ui("Masalan: Naqd pulda to'landi")}
                  value={payNote}
                  onChange={(e) => setPayNote(e.target.value)}
                  className="w-full px-3.5 py-2.5 rounded-xl bg-black/30 border border-theme-border text-xs text-white focus:outline-none focus:border-emerald-400"
                />
              </div>

              <div className="pt-2 flex items-center justify-end gap-2 border-t border-theme-border/60">
                <button
                  type="button"
                  onClick={() => setShowPayModal(false)}
                  className="px-4 py-2.5 rounded-xl bg-white/5 hover:bg-white/10 text-theme-muted hover:text-white text-xs font-semibold"
                >
                  {ui("Bekor qilish")}
                </button>
                <button
                  type="submit"
                  disabled={payingDebt}
                  className="px-5 py-2.5 rounded-xl bg-emerald-500 hover:bg-emerald-600 text-black text-xs font-bold shadow-lg disabled:opacity-50"
                >
                  {payingDebt ? ui('Qabul qilinmoqda...') : ui('To\'lovni Tasdiqlash')}
                </button>
              </div>
            </form>
          </div>
        </div>
      , document.body)}
    </div>
  );
};

export default DebtsTab;
