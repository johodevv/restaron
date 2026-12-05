import React, { useState } from 'react';
import ShiftCashCountDialog from '../ShiftCashCountDialog';
import { DateRange, Remarks, ReportActions, appliedRange, useRead } from './reportParts';
import { number, reportQuery, shiftRows, when } from './reportModel';

const COLUMNS = [['Smena'], ['Ochilgan vaqti'], ['Yopilgan vaqti'], ['Kassir'], ['Savdo', true], ['Naqd', true], ['Kassaga kirim', true], ['Xarajatlar', true], ['Sanalgan naqd', true], ['Kassa farqi', true], ['Holat']];

/** «Финансы — Кассовые смены»: the open shift and the closed ones, with the cash count of a closed shift. */
export default function ShiftsReport({ title, restaurantId, reports, ui }) {
  const { dates: chosen, setDates } = reports;
  const { dates, range, error: rangeError } = appliedRange('shifts', chosen);
  const [revision, setRevision] = useState(0);
  const [counting, setCounting] = useState(null);
  const query = range ? reportQuery('shifts', restaurantId, range) : '';
  const report = useRead(query ? `/stats/reports/shifts?${query}&limit=200` : null, revision);
  const listed = useRead(`/stats/report-shifts?restaurant_id=${restaurantId}&limit=500`, revision);
  const open = useRead(`/stats/report-final?restaurant_id=${restaurantId}&mode=shift`, revision);
  const loading = report.loading || listed.loading;
  const rows = report.data && listed.data ? shiftRows(listed.data, report.data.rows, open.data) : null;
  const error = rangeError || report.error || listed.error || open.error;
  const more = report.data?.pagination && report.data.pagination.total > report.data.rows.length;

  return <div className="apr-body" data-testid="apr-report-shifts">
    <header className="apr-head">
      <h2>{title}</h2>
      <ReportActions ui={ui} disabled={!report.data || report.loading} fileName="JavaPos-smenalar"
        printEndpoint={query ? `/stats/reports/shifts/print?${query}` : ''} exportEndpoint={query ? `/stats/reports/shifts/export?${query}` : ''} />
    </header>
    <DateRange dates={dates} ui={ui} onApply={next => { setDates(next); setRevision(value => value + 1); }} />
    {error && <p role="alert" className="apr-error">{ui(error)}</p>}
    {loading && !rows && <p role="status" className="apr-hint">{ui('Hisobot yuklanmoqda...')}</p>}
    {report.data && <Remarks warnings={report.data.warnings} ui={ui} />}
    {more && <p className="apr-hint">{ui('Faqat birinchi {0} yozuv ko‘rsatildi. Davrni toraytiring.', report.data.rows.length)}</p>}
    {rows && <div className="apr-scroll"><table className="apr-table">
      <thead><tr>{COLUMNS.map(([name, numeric]) => <th key={name} className={numeric ? 'apr-num' : ''}>{ui(name)}</th>)}<th>{ui('Amallar')}</th></tr></thead>
      <tbody>{rows.map(row => <tr key={row.key} data-open={row.open || undefined}>
        <td><b>№{row.shift_number}</b></td><td>{when(row.opened_at)}</td><td>{when(row.closed_at)}</td><td>{row.cashier || '—'}</td>
        <td className="apr-num">{number(row.sales_amount)}</td><td className="apr-num">{number(row.cash_amount)}</td>
        <td className="apr-num">{row.open ? '—' : number(row.other_cash_in)}</td><td className="apr-num">{row.open ? '—' : number(row.other_cash_out)}</td>
        <td className="apr-num">{row.open ? '—' : number(row.counted_cash)}</td><td className="apr-num">{row.open ? '—' : number(row.cash_difference)}</td>
        <td><span className={`apr-pill ${row.open ? 'apr-pill--ok' : ''}`}>{ui(row.open ? 'Hali ochiq' : 'Smena yopilgan')}</span></td>
        <td>{!row.open && row.counted_cash == null && <button type="button" className="apr-link" onClick={() => setCounting(row)}>{ui('Kassani sanash')}</button>}</td>
      </tr>)}
      {!rows.length && <tr><td colSpan={COLUMNS.length + 1} className="apr-hint">{ui('Tanlangan davrda qayd etilgan ma’lumot yo‘q.')}</td></tr>}</tbody>
    </table></div>}
    <p className="apr-hint">{ui('Oraliq X-hisobotlar bu ro‘yxatda ko‘rsatilmaydi.')}</p>
    {counting && <ShiftCashCountDialog row={counting} onClose={() => setCounting(null)} onSaved={() => { setCounting(null); setRevision(value => value + 1); }} />}
  </div>;
}
