import { useState } from 'react';
import { readTillDesign } from '../../../waiter/waiterDesign';
import { useAliposMode } from '../../../waiter/alipos/aliposMode';
import { DEFAULT_SETTINGS } from './reportModel';

/**
 * The AliPoster report screens (S8) follow the till switch (?till=alipos). The chosen report, dates and settings are
 * kept here, above the admin tabs, so moving to another section and back does not lose them.
 */
export function useReportsState(role) {
  const [enabled] = useState(() => readTillDesign() === 'alipos');
  const [mode, toggleMode] = useAliposMode();
  const [view, setView] = useState('final');
  const [dates, setDates] = useState(null); // «От / До» as chosen; null = each report's own default
  const [settings, setSettings] = useState(DEFAULT_SETTINGS);
  return {
    enabled, mode, toggleMode, view, setView, dates, setDates,
    settings, setSettings: patch => setSettings(previous => ({ ...previous, ...patch })),
    homeTab: role === 'cashier' ? 'payments' : 'overview',
  };
}
