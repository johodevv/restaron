import { visibleReportWarnings } from '../reportWarnings';
import React, { useEffect, useMemo, useRef, useState } from 'react';
import { Printer, FileSpreadsheet, FileText } from 'lucide-react';
import api from '../../../../utils/api';
import { customPeriod } from '../periods';
import { downloadReport } from '../downloadReport';
import { defaultDates, quickReportDates, pickShift, shiftOption, shiftRange, reportPeriodMode } from './reportModel';
import { serverClock } from '../../../../utils/serverClock';

/** One request; a newer one cancels it, so a slow old answer never replaces the new one. */
export function useRead(endpoint, revision = 0) {
  const [state, setState] = useState({ key: null, data: null, error: '', loading: false });
  const latest = useRef(0);
  useEffect(() => {
    const id = ++latest.current;
    if (!endpoint) { setState({ key: endpoint, data: null, error: '', loading: false }); return undefined; }
    const controller = new AbortController();
    setState(previous => ({ key: endpoint, data: previous.key === endpoint ? previous.data : null, error: '', loading: true }));
    api.get(endpoint, { signal: controller.signal })
      .then(data => { if (id === latest.current) setState({ key: endpoint, data, error: '', loading: false }); })
      .catch(error => { if (id === latest.current) setState({ key: endpoint, data: null, error: error.message, loading: false }); });
    return () => { latest.current += 1; controller.abort(); };
  }, [endpoint, revision]);
  // The data of another request is never shown, not even for one frame.
  return state.key === endpoint ? state : { key: endpoint, data: null, error: '', loading: Boolean(endpoint) };
}

/** The applied period of a report; `error` when the chosen dates cannot be used. */
export function appliedRange(kind, dates) {
  const chosen = dates || defaultDates(kind);
  try { return { dates: chosen, range: customPeriod(chosen.from, chosen.to), error: '' }; }
  catch (error) { return { dates: chosen, range: null, error: error.message }; }
}

/** «От / До» and «Сгенерировать»: nothing is read until the button is pressed. */
export function DateRange({ dates, onApply, ui }) {
  const [draft, setDraft] = useState(dates);
  const [error, setError] = useState('');
  useEffect(() => { setDraft(dates); setError(''); }, [dates.from, dates.to]);
  const submit = event => {
    event.preventDefault();
    try { customPeriod(draft.from, draft.to); setError(''); onApply(draft); }
    catch (problem) { setError(problem.message); }
  };
  const field = (key, title) => <label className="apr-field"><span>{ui(title)}</span>
    <input type="datetime-local" required value={draft[key]} data-testid={`apr-${key}`}
      onChange={event => setDraft(previous => ({ ...previous, [key]: event.target.value }))} /></label>;
  return <form className="apr-dates" onSubmit={submit}>
    {field('from', 'Dan')}
    {field('to', 'Gacha')}
    <button type="submit" className="apr-btn apr-btn--pri" data-testid="apr-generate">{ui('Shakllantirish')}</button>
    {error && <p role="alert" className="apr-error">{ui(error)}</p>}
  </form>;
}

/**
 * «Smenalar bo‘yicha» / «Davr bo‘yicha» for a report: the shift list, the chosen shift and the period it gives.
 * `range` is null until the period can be read; the open shift's end is fixed per refresh, so it does not reload by itself.
 */
export function usePeriod(kind, reports, restaurantId, revision) {
  const { shift, dates: chosen } = reports;
  const period = reportPeriodMode(kind, reports.period);
  const selection = { mode: period, periodOnly: reportPeriodMode(kind, 'shift') === 'filter' };
  const shifts = useRead(`/stats/report-shifts?restaurant_id=${restaurantId}`, revision);
  const picked = period === 'shift' ? pickShift(shifts.data, shift) : null;
  const now = useMemo(() => serverClock.now(), [revision, shift, period, shifts.data]);
  const applied = appliedRange(kind, chosen);
  if (period !== 'shift') return { ...selection, shifts, picked, dates: applied.dates, range: applied.range, error: applied.error };
  const missing = shifts.data && !picked ? 'Smena topilmadi' : picked && !picked.opened_at ? 'Bu smenaning ochilgan vaqti qayd etilmagan' : '';
  return { ...selection, shifts, picked, dates: applied.dates, range: picked ? shiftRange(picked, now) : null, error: missing };
}

/** The AliPoster period row: the two switches, the shift list and «Yangilash»; «Davr bo‘yicha» adds the dates. */
export function PeriodPicker({ reports, period, ui, onRefresh }) {
  const { shifts, dates } = period;
  const mode = period.mode || reports.period;
  return <>
    <div className="apr-row">
      <div className="apr-switch" role="group" aria-label={ui('Hisobot davri')}>
        {(period.periodOnly ? [['filter', 'Davr bo‘yicha']] : [['shift', 'Smenalar bo‘yicha'], ['filter', 'Davr bo‘yicha']]).map(([key, name]) =>
          <button key={key} type="button" aria-pressed={mode === key} data-testid={`apr-mode-${key}`} onClick={() => reports.setPeriod(key)}>{ui(name)}</button>)}
      </div>
      {mode === 'shift' && <>
        <label className="apr-field"><span>{ui('Smena')}</span>
          <select value={reports.shift} data-testid="apr-shift" onChange={event => reports.setShift(event.target.value)}>
            {!shifts.data && <option value="">{ui('Yuklanmoqda...')}</option>}
            {shifts.data?.map(item => <option key={item.number} value={item.is_open ? '' : item.number}>{shiftOption(item, ui)}</option>)}
          </select></label>
        <button type="button" className="apr-btn" onClick={onRefresh} data-testid="apr-refresh">{ui('Yangilash')}</button>
      </>}
    </div>
    {mode === 'filter' && <>
      <div className="apr-row" role="group" aria-label={ui('Hisobot davri')}>
        {[['today', 'Bugun'], ['yesterday', 'Kecha'], ['7d', 'Oxirgi 7 kun'], ['this_month', 'Shu oy']].map(([key, name]) =>
          <button key={key} type="button" className="apr-btn" data-testid={`apr-date-${key}`}
            onClick={() => { reports.setDates(quickReportDates(key)); onRefresh(); }}>{ui(name)}</button>)}
      </div>
      <DateRange dates={dates} ui={ui} onApply={next => { reports.setDates(next); onRefresh(); }} />
    </>}
    {shifts.error && <p role="alert" className="apr-error">{ui(shifts.error)}</p>}
  </>;
}

/** «Печатать» sends the report to the receipt printer; «Excel» and «PDF» download the file. */
export function ReportActions({ printEndpoint, exportEndpoint, fileName, disabled, ui }) {
  const [busy, setBusy] = useState(false);
  const [note, setNote] = useState(null);
  const alive = useRef(true);
  useEffect(() => { alive.current = true; return () => { alive.current = false; }; }, []);
  useEffect(() => { setNote(null); }, [printEndpoint]);
  const run = async job => {
    setBusy(true); setNote(null);
    try { const done = await job(); if (alive.current && done) setNote(done); }
    catch (error) { if (alive.current) setNote({ bad: true, text: ui(error.message) }); }
    finally { if (alive.current) setBusy(false); }
  };
  const print = () => run(async () => {
    const result = await api.post(printEndpoint);
    return { text: ui('Hisobot printerga yuborildi: {0}', result.printer) };
  });
  const download = format => run(async () => {
    const url = `${exportEndpoint}${exportEndpoint.includes('?') ? '&' : '?'}format=${format}`;
    await downloadReport(url, `${fileName}.${format}`);
    return null;
  });
  return <div className="apr-actions">
    {exportEndpoint && <button type="button" className="apr-btn" disabled={busy || disabled} data-testid="apr-excel" onClick={() => download('xlsx')}>
      <FileSpreadsheet size={16} aria-hidden="true" />Excel</button>}
    {exportEndpoint && <button type="button" className="apr-btn" disabled={busy || disabled} onClick={() => download('pdf')}>
      <FileText size={16} aria-hidden="true" />PDF</button>}
    <button type="button" className="apr-btn" disabled={busy || disabled} data-testid="apr-print" onClick={print}>
      <Printer size={16} aria-hidden="true" />{ui('Hisobotni chop etish')}</button>
    {note && <p role={note.bad ? 'alert' : 'status'} className={note.bad ? 'apr-error' : 'apr-done'}>{note.text}</p>}
  </div>;
}

/** What the server says is missing or approximate (yellow) and how it counted (grey). */
export function Remarks({ warnings: rawWarnings = [], notes = [], ui }) {
  const warnings = visibleReportWarnings(rawWarnings);
  if (!warnings.length && !notes.length) return null;
  return <div className="apr-remarks">
    {warnings.length > 0 && <details className="apr-warn" open={warnings.length < 3}>
      <summary>{ui('Ma’lumot to‘liqligi haqida (')}{warnings.length})</summary>
      {warnings.map(text => <p key={text}>{ui(text)}</p>)}
    </details>}
    {notes.map(text => <p key={text} className="apr-hint">{ui(text)}</p>)}
  </div>;
}
