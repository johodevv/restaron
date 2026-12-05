import React, { useMemo } from 'react';
import { useLanguage } from '../../../../context/LanguageContext';
import { AliposRoot, ModeButton } from '../../../waiter/alipos/AliposFrame';
import { PaymentsReportTab } from '../../PaymentsReportTab';
import ReportOverview from '../ReportOverview';
import { ReportPeriodBar } from '../ReportPeriodContext';
import FinalReport from './FinalReport';
import ShiftsReport from './ShiftsReport';
import TableReport from './TableReport';
import { REPORT_GROUPS, otherItems, otherKey, reportTitle } from './reportModel';
import { useRead } from './reportParts';
import './reports.css';

const KINDS = REPORT_GROUPS.flatMap(group => group.items.map(([key]) => key));
const isHome = tab => tab === 'overview' || tab === 'payments';

function useTitles() {
  const { lang, ui } = useLanguage();
  const { data } = useRead('/stats/report-catalog');
  return useMemo(() => ({ ui, title: kind => reportTitle(kind, data || [], lang, ui) }), [data, lang, ui]);
}

/** The AliPoster list of reports at the left of «Отчет». The classic screens stay at its end. */
export function AliposReportNav({ role, tab, onTab, reports }) {
  const { ui, title } = useTitles();
  const others = otherItems(role);
  const current = isHome(tab) ? reports.view : otherKey({ tab });
  const choose = key => {
    const other = others.find(item => otherKey(item) === key);
    if (other?.tab) { onTab(other.tab); return; }
    reports.setView(key);
    if (!isHome(tab)) onTab(reports.homeTab);
  };
  const button = (key, name) => <button key={key} type="button" aria-current={current === key ? 'page' : undefined} data-report={key} onClick={() => choose(key)}>{name}</button>;
  return <AliposRoot mode={reports.mode} className="apr apr-nav">
    <div className="apr-navhead"><strong>{ui('Hisobot')}</strong><ModeButton mode={reports.mode} onToggle={reports.toggleMode} label={ui} /></div>
    <select className="apr-navselect" aria-label={ui('Hisobot turi')} value={current} onChange={event => choose(event.target.value)}>
      {REPORT_GROUPS.map(group => <optgroup key={group.title} label={ui(group.title)}>{group.items.map(([key]) => <option key={key} value={key}>{title(key)}</option>)}</optgroup>)}
      <optgroup label={ui('Boshqalar')}>{others.map(item => <option key={otherKey(item)} value={otherKey(item)}>{ui(item.title)}</option>)}</optgroup>
    </select>
    <nav className="apr-navlist" aria-label={ui('Hisobot bo‘limlari')}>
      {REPORT_GROUPS.map(group => <div key={group.title}>{group.title !== 'Hisobot' && <p>{ui(group.title)}</p>}{group.items.map(([key]) => button(key, title(key)))}</div>)}
      <div><p>{ui('Boshqalar')}</p>{others.map(item => button(otherKey(item), ui(item.title)))}</div>
    </nav>
  </AliposRoot>;
}

/** The report itself, in place of the classic «Xulosa» and «To‘lovlar» tabs. */
export function AliposReportPage({ restaurantId, role, reports }) {
  const { ui, title } = useTitles();
  const { view } = reports;
  const canSave = role === 'admin';
  // The classic screens keep their own look and the shared period bar.
  if (view === 'classic-overview' && role !== 'cashier') return <><ReportPeriodBar overview /><ReportOverview restaurantId={restaurantId} canSave={canSave} /></>;
  if (view === 'classic-payments') return <><ReportPeriodBar /><PaymentsReportTab restaurantId={restaurantId} canViewArchive={canSave} /></>;
  const kind = KINDS.includes(view) ? view : 'final';
  const common = { restaurantId, reports, ui, title: title(kind) };
  return <AliposRoot mode={reports.mode} className="apr apr-page">
    {kind === 'final' ? <FinalReport {...common} />
      : kind === 'shifts' ? <ShiftsReport {...common} />
        : <TableReport key={kind} {...common} kind={kind} />}
  </AliposRoot>;
}
