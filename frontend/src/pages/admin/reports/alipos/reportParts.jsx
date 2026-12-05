import React, { useEffect, useRef, useState } from 'react';
import { Printer, FileSpreadsheet, FileText } from 'lucide-react';
import api from '../../../../utils/api';
import { customPeriod } from '../periods';
import { downloadReport } from '../downloadReport';
import { defaultDates } from './reportModel';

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
export function Remarks({ warnings = [], notes = [], ui }) {
  if (!warnings.length && !notes.length) return null;
  return <div className="apr-remarks">
    {warnings.length > 0 && <details className="apr-warn" open={warnings.length < 3}>
      <summary>{ui('Ma’lumot to‘liqligi haqida (')}{warnings.length})</summary>
      {warnings.map(text => <p key={text}>{ui(text)}</p>)}
    </details>}
    {notes.map(text => <p key={text} className="apr-hint">{ui(text)}</p>)}
  </div>;
}
