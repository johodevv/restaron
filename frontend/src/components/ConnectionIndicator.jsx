import React from 'react';
import { Wifi, WifiOff } from 'lucide-react';
import { useConnectionStatus, checkConnectionNow } from '../hooks/useConnectionStatus';
import { useUiLabel } from '../context/LanguageContext';

/** AliPos-style wifi sign in the waiter header: green while the server answers, red when it does not. */
export default function ConnectionIndicator({ className = '' }) {
  const ui = useUiLabel();
  const state = useConnectionStatus();
  const down = state.status === 'down';
  const Icon = down ? WifiOff : Wifi;
  const text = ui(down ? 'Aloqa yo‘q' : 'Aloqa bor');
  return (
    <button type="button" onClick={() => { void checkConnectionNow(); }} aria-label={text} title={text}
      data-testid="connection-indicator" data-status={down ? 'down' : 'ok'}
      className={`min-w-[44px] min-h-[44px] shrink-0 rounded-xl border flex items-center justify-center ${
        down ? 'bg-red-600 border-red-400 text-white' : 'bg-slate-900 border-slate-700 text-emerald-400'} ${className}`}>
      <Icon size={20} className={state.checking ? 'animate-pulse' : ''} aria-hidden="true" />
    </button>
  );
}
