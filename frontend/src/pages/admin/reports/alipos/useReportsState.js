import { useState } from 'react';
import { readTillDesign } from '../../../waiter/waiterDesign';
import { useAliposMode } from '../../../waiter/alipos/aliposMode';
import { DEFAULT_SETTINGS } from './reportModel';

/**
 * The AliPoster report screens (S8) follow the till design (AliPos on every device, ?till=classic for the old one). The chosen report, dates and settings are
 * kept here, above the admin tabs, so moving to another section and back does not lose them.
 */
export function useReportsState(role) {
  const [enabled] = useState(() => readTillDesign() === 'alipos');
  const [mode, toggleMode] = useAliposMode();
  const [view, setView] = useState('final');
  const [dates, setDates] = useState(null); // «От / До» as chosen; null = each report's own default
  const [settings, setSettings] = useState(DEFAULT_SETTINGS);
  // «Smenalar bo‘yicha» or «Davr bo‘yicha», and the shift ('' = the open one): the same for every report.
  const [period, setPeriod] = useState('shift');
  const [shift, setShift] = useState('');
  return {
    enabled, mode, toggleMode, view, setView, dates, setDates, period, setPeriod, shift, setShift,
    settings, setSettings: patch => setSettings(previous => ({ ...previous, ...patch })),
    homeTab: role === 'cashier' ? 'payments' : 'overview',
  };
}
