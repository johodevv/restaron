import React from 'react';
import { AliposRoot } from '../pages/waiter/alipos/AliposFrame';
import { useAliposMode } from '../pages/waiter/alipos/aliposMode';
import Sheet from '../pages/waiter/alipos/Sheet';
import { useNavigationOverlay } from '../hooks/useNavigationOverlay';

export default function UnsentOrderExit({ pos }) {
  const [mode] = useAliposMode();
  const { leaveRequest, closeLeaveRequest, leaveWithoutSending, sendBeforeLeaving, sendingToKitchen, mutationStatus, label } = pos;
  useNavigationOverlay('unsent-order-exit', Boolean(leaveRequest), open => { if (!open && !sendingToKitchen) closeLeaveRequest(); });
  if (!leaveRequest) return null;
  const busy = sendingToKitchen || mutationStatus.pending > 0;
  return <AliposRoot mode={mode} className="app-dialog-host">
    <Sheet center title={label('Taomlar oshxonaga yuborilmagan')} onClose={() => { if (!busy) closeLeaveRequest(); }} data-testid="unsent-order-exit">
      <p>{label('Oshxonaga yuborilmagan taomlar bor. Oshxonaga yuborilsinmi?')}</p>
      <div className="ap-two">
        <button type="button" className="ap-btn ap-btn--soft" disabled={busy} data-testid="unsent-leave" onClick={leaveWithoutSending}>{label('Yubormasdan chiqish')}</button>
        <button type="button" className="ap-btn ap-btn--pri" disabled={busy} data-testid="unsent-send" onClick={sendBeforeLeaving}>{label(sendingToKitchen ? 'Tasdiqlanmoqda...' : 'Oshxonaga yuborish')}</button>
      </div>
    </Sheet>
  </AliposRoot>;
}
