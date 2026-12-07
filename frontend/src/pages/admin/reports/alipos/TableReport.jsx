import { useLanguage } from '../../../../context/LanguageContext';
import React, { useEffect, useState } from 'react';
import ReportOrdersDialog from '../ReportOrdersDialog';
import { useReportPeriod } from '../ReportPeriodContext';
import ReportSettings from './ReportSettings';
import { PeriodPicker, Remarks, ReportActions, usePeriod, useRead } from './reportParts';
import { SETTING_KINDS, cellText, footerItems, number, reportColumns, reportQuery, word } from './reportModel';

const PAGE = 100;
const NUMERIC = ['num', 'percent', 'ordertotal'];

/** Every AliPoster table report: period, settings, «Excel», «Печатать», the table and the totals under it. */
export default function TableReport({ kind, title, restaurantId, reports, ui }) {
  const { settings, setSettings, mode } = reports;
  const [offset, setOffset] = useState(0);
  const [localRevision, setRevision] = useState(0);
  const { revision: liveRevision } = useReportPeriod();
  const revision = `${liveRevision}:${localRevision}`;
  const period = usePeriod(kind, reports, restaurantId, revision);
  const { range, error: rangeError } = period;
  const query = range ? reportQuery(kind, restaurantId, range, settings) : '';
  const [detail, setDetail] = useState(null);
  useEffect(() => { setOffset(0); }, [query]);
  const { data, error, loading } = useRead(query ? `/stats/reports/${kind}?${query}&offset=${offset}&limit=${PAGE}` : null, revision);
  // The menu is read only for the reports with a «Категория» choice; the server filters by these (uz) names.
  const menu = useRead(SETTING_KINDS.category.includes(kind) ? `/menu/full/${restaurantId}` : null);
  const categories = (menu.data || []).map(category => category.name);
  const columns = reportColumns(kind, data?.intervals);
  const rows = data?.rows || [];
  const total = data?.pagination?.total || 0;
  const orders = rows.some(row => row.order_ids?.length);
  const footer = footerItems(kind, data?.totals);

  return <div className="apr-body" data-testid={`apr-report-${kind}`}>
    <header className="apr-head">
      <h2>{title}</h2>
      <ReportActions ui={ui} disabled={!data || loading} fileName={`JavaPos-${kind}`}
        printEndpoint={query ? `/stats/reports/${kind}/print?${query}` : ''} exportEndpoint={query ? `/stats/reports/${kind}/export?${query}` : ''} />
    </header>
    <PeriodPicker reports={reports} period={period} ui={ui} onRefresh={() => setRevision(value => value + 1)} />
    <ReportSettings kind={kind} settings={settings} onChange={setSettings} categories={categories} mode={mode} ui={ui} />
    {(rangeError || error) && <p role="alert" className="apr-error">{ui(rangeError || error)}</p>}
    {loading && !data && <p role="status" className="apr-hint">{ui('Hisobot yuklanmoqda...')}</p>}
    {data && <>
      <Remarks warnings={data.warnings} ui={ui} />
      {kind === 'weekday-dishes' && <p className="apr-hint">{ui('Davrdagi kunlar: {0}', data.days_count)}</p>}
      {!rows.length ? <p className="apr-empty">{ui(data.data_status === 'not_used' ? 'Hozir ishlatilmaydi' : 'Tanlangan davrda qayd etilgan ma’lumot yo‘q.')}</p>
        : <div className="apr-scroll"><table className="apr-table">
          <thead><tr>{columns.map(([key, name, type, raw]) => <th key={key} className={NUMERIC.includes(type) ? 'apr-num' : ''}>{raw ? name : ui(name)}</th>)}
            {orders && <th>{ui('Amallar')}</th>}</tr></thead>
          <tbody>{rows.map((row, index) => <tr key={row.id ?? row.weekday ?? index} data-status={row.status}>
            {columns.map(([key, , type]) => <td key={key} className={NUMERIC.includes(type) ? 'apr-num' : ''}><Cell type={type} row={row} field={key} ui={ui} location={['table', 'zone'].includes(key) || (['tables', 'zones'].includes(kind) && key === 'name')} category={key === 'category' || (kind === 'categories' && key === 'name')} dish={key === 'dish_name' || (['dishes', 'abc-xyz', 'weekday-dishes'].includes(kind) && key === 'name')} /></td>)}
            {orders && <td>{row.order_ids?.length > 0 && <button type="button" className="apr-link" onClick={() => setDetail(row.order_ids)}>
              {ui('Cheklar')} ({row.order_ids.length})</button>}</td>}
          </tr>)}</tbody>
          {kind === 'weekday-dishes' && data.intervals?.length > 0 && <tfoot><tr>
            <td colSpan={2}>{ui('Jami')}</td>
            {data.intervals.map(label => <td key={label} className="apr-num">{number(data.totals?.[label])}</td>)}
            <td /><td className="apr-num">{number(data.totals?.average_per_day)}</td><td className="apr-num">{number(data.totals?.item_sales_amount)}</td>
            {orders && <td />}
          </tr></tfoot>}
        </table></div>}
      {total > PAGE && <div className="apr-pager">
        <button type="button" className="apr-btn" disabled={offset === 0 || loading} onClick={() => setOffset(value => Math.max(0, value - PAGE))}>{ui('Oldingi')}</button>
        <span>{offset + 1} — {offset + rows.length} / {total}</span>
        <button type="button" className="apr-btn" disabled={offset + PAGE >= total || loading} onClick={() => setOffset(value => value + PAGE)}>{ui('Keyingi')}</button>
      </div>}
      {footer.length > 0 && <dl className="apr-totals" data-testid="apr-totals">{footer.map(([name, value]) =>
        <div key={name}><dt>{ui(name)}</dt><dd>{number(value)}</dd></div>)}</dl>}
    </>}
    {detail && <ReportOrdersDialog ids={detail} onClose={() => setDetail(null)} />}
  </div>;
}

function Cell({ type, row, field, ui, dish, category, location }) {
  const { getDishName, getCategoryName, getLocationName } = useLanguage();
  if (location) return getLocationName(row[field]) || '—';
  if (category) return getCategoryName(row[field]) || '—';
  if (dish) return getDishName(row[field]) || '—';
  if (type === 'ordertotal') {
    return row.status === 'cancelled' ? <s className="apr-struck">{number(row.cancelled_amount)}</s> : <b>{number(row.sales_amount)}</b>;
  }
  if (type === 'status') {
    const cancelled = row.status === 'cancelled';
    return <span className="apr-pills-cell">
      <span className={`apr-pill ${cancelled ? 'apr-pill--bad' : 'apr-pill--ok'}`}>{ui(cancelled ? 'Bekor qilingan' : 'To‘langan')}</span>
      {Number(row.debt_amount) > 0 && <span className="apr-pill apr-pill--warn">{ui('Qarzga')}</span>}
      {cancelled && (row.reason || row.cancelled_by) && <em>{[row.reason && word(row.reason, ui), row.cancelled_by].filter(Boolean).join(' · ')}</em>}
    </span>;
  }
  if (type === 'group') return <span className={`apr-group apr-group--${String(row.group || '?')[0]}`}>{row.group || '—'}</span>;
  return cellText(type, row, field, ui);
}
