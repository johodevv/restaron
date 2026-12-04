import React from 'react';
import { useUiLabel } from '../context/LanguageContext';
import { connectionWarning } from '../utils/printerStatus';

/** Shown when a printer slot is wired the other way round (till: USB, kitchens: LAN). Saving is not blocked. */
export default function PrinterConnectionWarning({ slot, value }) {
  const ui = useUiLabel();
  const warning = connectionWarning(slot, value);
  if (!warning) return null;
  return <p role="alert" className="mt-1 text-[11px] leading-snug text-amber-300">{ui(warning)}</p>;
}
