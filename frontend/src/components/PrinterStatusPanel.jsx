import React, { useRef, useState } from 'react';
import { Loader2, Printer, RefreshCw, Wifi } from 'lucide-react';
import { api } from '../utils/api';
import { useUiLabel } from '../context/LanguageContext';
import { usePrinterStatus } from '../hooks/usePrinterStatus';
import { TRANSPORT_NAMES, checkedTime, describeState } from '../utils/printerStatus';
import PrinterConnectionWarning from './PrinterConnectionWarning';

const DOTS = { good: 'bg-emerald-400', warn: 'bg-amber-400', bad: 'bg-red-500', idle: 'bg-slate-500' };

/** AliPos «Принтеры»: every configured printer with its state, «Проверить связь» and «Тестовая печать». */
export default function PrinterStatusPanel() {
  const ui = useUiLabel();
  const { rows, loaded, error, refresh, update } = usePrinterStatus(true, { keepFresh: true });
  const [busy, setBusy] = useState({});
  const [notes, setNotes] = useState({});
  const busyRef = useRef(new Set());

  const run = async (row, action) => {
    if (busyRef.current.has(row.slot)) return; // no double clicks
    busyRef.current.add(row.slot);
    setBusy(current => ({ ...current, [row.slot]: action }));
    setNotes(current => ({ ...current, [row.slot]: null }));
    let note = null;
    try {
      if (action === 'check') {
        update(row.printer, await api.post('/receipts/printers/check', { printer: row.printer }));
      } else {
        await api.post('/receipts/printers/test-print', { printer: row.printer });
        note = { text: 'Sinov cheki navbatga qo‘yildi', bad: false };
      }
    } catch (err) {
      note = { bad: true, text: err.status === 409 ? 'Printer band, birozdan keyin qayta bosing' : err.message };
    } finally {
      busyRef.current.delete(row.slot);
      setBusy(current => ({ ...current, [row.slot]: null }));
      setNotes(current => ({ ...current, [row.slot]: note }));
    }
  };

  return (
    <section aria-labelledby="printer-status-title" className="rounded-2xl bg-black/30 border border-theme-border/60 overflow-hidden">
      <div className="flex items-center justify-between gap-3 px-3.5 py-3 border-b border-theme-border/60">
        <div className="min-w-0">
          <h3 id="printer-status-title" className="text-sm font-bold text-white">{ui('Printerlar holati')}</h3>
          <p className="text-[11px] text-theme-muted">{ui('Saqlangan sozlamalar bo‘yicha. Server printerlarni har 15 soniyada tekshiradi.')}</p>
        </div>
        <button type="button" onClick={refresh} aria-label={ui('Ro‘yxatni yangilash')} title={ui('Ro‘yxatni yangilash')}
          className="w-11 h-11 shrink-0 flex items-center justify-center rounded-xl border border-theme-border text-slate-200 hover:bg-white/10">
          <RefreshCw size={18} />
        </button>
      </div>

      {error && <p role="alert" className="px-3.5 py-2 text-xs text-red-300">{ui('Printer holati yuklanmadi:')} {ui(error.message)}</p>}
      {!loaded && <p role="status" className="px-3.5 py-4 text-xs text-theme-muted">{ui('Yuklanmoqda...')}</p>}

      <ul className="divide-y divide-theme-border/50">
        {rows.map(row => {
          const { text, tone } = describeState(row.state);
          const action = busy[row.slot];
          const note = notes[row.slot];
          return (
            <li key={row.slot} data-testid={`printer-row-${row.slot}`} className="px-3.5 py-3 grid gap-2 md:grid-cols-[minmax(0,1.3fr)_minmax(0,1.5fr)_auto] md:items-center">
              <div className="min-w-0">
                <div className="text-sm font-bold text-white">{ui(row.label)}</div>
                <div className="text-xs font-mono text-theme-muted break-all">{row.printer || ui('Sozlanmagan')}</div>
                {TRANSPORT_NAMES[row.transport] && <div className="text-[11px] font-bold text-sky-300">{TRANSPORT_NAMES[row.transport]}</div>}
                <PrinterConnectionWarning slot={row.slot} value={row.printer} />
              </div>
              <div className="min-w-0">
                <div className="flex items-center gap-2 text-sm text-white">
                  <span aria-hidden="true" className={`w-2.5 h-2.5 rounded-full shrink-0 ${DOTS[row.printer ? tone : 'idle']}`} />
                  <span>{row.printer ? ui(text) : '—'}</span>
                </div>
                {row.printer && <div className="text-[11px] text-theme-muted">
                  {row.model && <span>{row.model} · </span>}{ui('Tekshirildi: {0}', checkedTime(row.checked_at))}
                </div>}
                {note && <div role={note.bad ? 'alert' : 'status'} className={`text-xs mt-1 ${note.bad ? 'text-red-300' : 'text-emerald-300'}`}>{ui(note.text)}</div>}
              </div>
              <div className="flex flex-wrap gap-2">
                <button type="button" disabled={!row.printer || Boolean(action)} onClick={() => run(row, 'check')}
                  className="min-h-[44px] px-3 rounded-xl border border-sky-500/40 bg-sky-500/10 text-sky-200 text-xs font-bold flex items-center gap-1.5 disabled:opacity-40">
                  {action === 'check' ? <Loader2 size={15} className="animate-spin" /> : <Wifi size={15} />}{ui('Aloqani tekshirish')}
                </button>
                <button type="button" disabled={!row.printer || Boolean(action)} onClick={() => run(row, 'print')}
                  className="min-h-[44px] px-3 rounded-xl border border-theme-border text-slate-200 text-xs font-bold flex items-center gap-1.5 disabled:opacity-40">
                  {action === 'print' ? <Loader2 size={15} className="animate-spin" /> : <Printer size={15} />}{ui('Sinov chop etish')}
                </button>
              </div>
            </li>
          );
        })}
      </ul>
    </section>
  );
}
