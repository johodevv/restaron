import { useSyncExternalStore } from 'react';
import { connectionMonitor } from '../utils/connectionStatus';

/**
 * Live connection state for any screen (banner, AliPos-style wifi icon in a header):
 * { status: 'ok' | 'down', reason, since, lastContactAt, checking, restoredAt }.
 * Reasons and their meaning are listed in utils/connectionStatus.js.
 */
export function useConnectionStatus() {
  return useSyncExternalStore(connectionMonitor.subscribe, connectionMonitor.getState, connectionMonitor.getState);
}

/** Check the server now (the banner's «Qayta urinish»). */
export const checkConnectionNow = () => connectionMonitor.requestCheck();
