import React from 'react';
import { AlertTriangle } from 'lucide-react';
import { useAuth } from '../context/AuthContext';
import { useUiLabel } from '../context/LanguageContext';
import { usePrinterStatus } from '../hooks/usePrinterStatus';
import { blockingPrinters, describeState } from '../utils/printerStatus';

/** A red line on the till when a printer cannot print. Waiters never see it (the API refuses them). */
export default function PrinterAlertLine() {
  const ui = useUiLabel();
  const { canCheckout } = useAuth();
  const { rows } = usePrinterStatus(canCheckout);
  const blocked = blockingPrinters(rows);
  if (!blocked.length) return null;
  return (
    <div role="alert" className="shrink-0 px-3 py-1.5 bg-red-950 border-b border-red-800 text-red-100 text-xs font-semibold">
      {blocked.map(row => (
        <p key={row.printer} className="flex items-center gap-2">
          <AlertTriangle size={14} className="shrink-0 text-red-300" />
          <span>{ui('{0} printeri: {1} — cheklar navbatda kutyapti', ui(row.label), ui(describeState(row.state).text))}</span>
        </p>
      ))}
    </div>
  );
}
