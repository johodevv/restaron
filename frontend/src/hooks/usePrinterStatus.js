import { useCallback, useEffect, useRef, useState } from 'react';
import { api } from '../utils/api';
import { useWebSocket } from '../context/WebSocketContext';
import { applyPrinterStatus } from '../utils/printerStatus';

const POLL_MS = 15000;

/**
 * Last known printer states (admin, cashier and developer only; pass enabled=false for others).
 * Changes arrive over the websocket; the list is re-read every 15 s while the socket is down,
 * or always with `keepFresh` (so the shown check time does not go stale).
 */
export function usePrinterStatus(enabled, { keepFresh = false } = {}) {
  const { addEventListener, connected } = useWebSocket() || {};
  const [rows, setRows] = useState([]);
  const [loaded, setLoaded] = useState(false);
  const [error, setError] = useState(null);
  const requestRef = useRef(0);

  const refresh = useCallback(async () => {
    const request = ++requestRef.current;
    try {
      const data = await api.get('/receipts/printers/status');
      if (request !== requestRef.current) return;
      setRows(data?.printers || []);
      setError(null);
    } catch (err) {
      if (request === requestRef.current) setError(err);
    } finally {
      if (request === requestRef.current) setLoaded(true);
    }
  }, []);

  useEffect(() => {
    if (!enabled) return undefined;
    refresh();
    const timer = keepFresh || !connected ? setInterval(refresh, POLL_MS) : null;
    return () => { clearInterval(timer); requestRef.current += 1; };
  }, [enabled, connected, keepFresh, refresh]);

  const update = useCallback((printer, status) => {
    requestRef.current += 1; // an older list read must not overwrite this newer answer
    setRows(current => applyPrinterStatus(current, printer, status));
    setLoaded(true);
  }, []);

  useEffect(() => {
    if (!enabled || !addEventListener) return undefined;
    return addEventListener('printer_status', message => update(message.printer, message.status));
  }, [enabled, addEventListener, update]);

  return { rows: enabled ? rows : [], loaded, error, refresh, update };
}
