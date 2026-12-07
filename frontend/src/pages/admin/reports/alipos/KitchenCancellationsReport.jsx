import React, { useCallback, useState } from 'react';
import { useUiLabel } from '../../../../context/LanguageContext';
import { AliposRoot } from '../../../waiter/alipos/AliposFrame';
import KitchenCancellationsTab from '../../KitchenCancellationsTab';
import { useReportPeriod } from '../ReportPeriodContext';
import { PeriodPicker, usePeriod } from './reportParts';
import { shiftOption } from './reportModel';

/** The same shift and period selection as the final, dishes and payments reports. */
export default function KitchenCancellationsReport({ restaurantId, reports }) {
  const ui = useUiLabel();
  const shared = useReportPeriod();
  const [localRevision, setLocalRevision] = useState(0);
  const refresh = useCallback(() => setLocalRevision(value => value + 1), []);
  const revision = `${shared.revision}:${localRevision}`;
  const period = usePeriod('cancellations', reports, restaurantId, revision);
  return <AliposRoot mode={reports.mode} className="apr apr-page">
    <div className="apr-body">
      <PeriodPicker reports={reports} period={period} ui={ui} onRefresh={refresh} />
      {!period.range && period.shifts.loading && <p role="status" className="apr-hint">{ui('Yuklanmoqda...')}</p>}
      {period.error && <p role="alert" className="apr-error">{ui(period.error)}</p>}
      {reports.period === 'shift' && period.picked && <p className="apr-shiftcard" data-testid="apr-shiftcard">{shiftOption(period.picked, ui)}</p>}
      <KitchenCancellationsTab restaurantId={restaurantId} reportPeriod={{ shared: true, range: period.range, revision }} onRefresh={refresh} />
    </div>
  </AliposRoot>;
}
