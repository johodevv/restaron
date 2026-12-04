import React, { createContext, useContext, useState, useEffect, useRef, useCallback, useMemo } from 'react';
import { useAuth } from './AuthContext';
import { openSocketConnection } from '../utils/socketConnection';
import { openHttpEventConnection } from '../utils/httpEventConnection';
import { connectionMonitor } from '../utils/connectionStatus';

const WebSocketContext = createContext(null);
const NotificationContext = createContext(null);

export const WebSocketProvider = ({ children, restaurantId = 1, tableId = null, qrToken = null }) => {
  const { user, token } = useAuth();
  const [connected, setConnected] = useState(false);
  const [notifications, setNotifications] = useState([]);
  const [connectionError, setConnectionError] = useState(null);
  const [connectionPhase, setConnectionPhase] = useState('connecting');
  const connectionRef = useRef(null);
  const reconnect = useCallback(() => connectionRef.current?.retryNow(), []);
  const listenersRef = useRef(new Map());
  const audioCtxRef = useRef(null);

  // AudioContext: bitta umumiy instansiya (useRef), har chimeda yangisi yaratilmaydi
  const getAudioContext = useCallback(() => {
    if (!audioCtxRef.current) {
      const AudioContextClass = window.AudioContext || window.webkitAudioContext;
      if (AudioContextClass) {
        audioCtxRef.current = new AudioContextClass();
      }
    }
    return audioCtxRef.current;
  }, []);

  // Birinchi foydalanuvchi bosishida (pointerdown, bir marta) uni unlock qilish
  useEffect(() => {
    const unlockAudio = () => {
      const ctx = getAudioContext();
      if (ctx && ctx.state === 'suspended') {
        ctx.resume().catch(() => {});
      }
    };

    window.addEventListener('pointerdown', unlockAudio, { once: true });
    window.addEventListener('keydown', unlockAudio, { once: true });

    return () => {
      window.removeEventListener('pointerdown', unlockAudio);
      window.removeEventListener('keydown', unlockAudio);
    };
  }, [getAudioContext]);

  // Browser Audio Notification (Chime effect using Web Audio API)
  const playChime = useCallback(async (type = 'info') => {
    try {
      const ctx = getAudioContext();
      if (!ctx) return;

      // Chalishdan oldin resume()
      if (ctx.state === 'suspended') {
        await ctx.resume().catch(() => {});
      }

      const osc = ctx.createOscillator();
      const gain = ctx.createGain();

      osc.connect(gain);
      gain.connect(ctx.destination);

      if (type === 'urgent') {
        // High alert chime
        osc.frequency.setValueAtTime(587.33, ctx.currentTime); // D5
        osc.frequency.setValueAtTime(880, ctx.currentTime + 0.15); // A5
        gain.gain.setValueAtTime(0.3, ctx.currentTime);
        gain.gain.exponentialRampToValueAtTime(0.001, ctx.currentTime + 0.5);
        osc.start();
        osc.stop(ctx.currentTime + 0.5);
      } else if (type === 'success') {
        // Sweet bell chime
        osc.frequency.setValueAtTime(523.25, ctx.currentTime); // C5
        osc.frequency.setValueAtTime(659.25, ctx.currentTime + 0.1); // E5
        osc.frequency.setValueAtTime(783.99, ctx.currentTime + 0.2); // G5
        gain.gain.setValueAtTime(0.25, ctx.currentTime);
        gain.gain.exponentialRampToValueAtTime(0.001, ctx.currentTime + 0.6);
        osc.start();
        osc.stop(ctx.currentTime + 0.6);
      } else {
        // Soft ping
        osc.frequency.setValueAtTime(440, ctx.currentTime); // A4
        gain.gain.setValueAtTime(0.2, ctx.currentTime);
        gain.gain.exponentialRampToValueAtTime(0.001, ctx.currentTime + 0.3);
        osc.start();
        osc.stop(ctx.currentTime + 0.3);
      }
    } catch (e) {
      console.warn('Audio chime unsupported or blocked:', e);
    }
  }, [getAudioContext]);

  // Bildirishnoma qo'shish
  const addNotification = useCallback((notif) => {
    if (user?.role === 'waiter' && notif.type !== 'urgent' && notif.type !== 'warning' && notif.eventType !== 'order_ready') return;
    const id = Date.now() + Math.random();
    const newNotif = { id, timestamp: new Date(), ...notif };
    setNotifications((prev) => [newNotif, ...prev.slice(0, 19)]);

    // 6. call_waiter turi uchun avtomatik yo'qolish o'chirilgan (foydalanuvchi yopguncha tursin)
    const isCallWaiter = notif.eventType === 'call_waiter' || notif.type === 'call_waiter' || notif.isCallWaiter;
    if (!isCallWaiter && !notif.persistent) {
      setTimeout(() => {
        setNotifications((prev) => prev.filter((n) => n.id !== id));
      }, 6000);
    }
  }, [user?.role]);

  const removeNotification = useCallback((id) => {
    setNotifications((prev) => prev.filter((n) => n.id !== id));
  }, []);

  useEffect(() => {
    const targetRestId = user?.restaurant_id || restaurantId;
    setConnected(false);
    setConnectionPhase('connecting');
    setConnectionError(null);
    if (!targetRestId || (!token && (!tableId || !qrToken)) || (token && !user)) return;

    let wsUrl = '';
    const protocol = window.location.protocol === 'https:' ? 'wss:' : 'ws:';
    const host = window.location.host;

    let baseWs = import.meta.env.VITE_WS_URL;
    if (!baseWs) {
      const rawApi = import.meta.env.VITE_API_URL;
      if (rawApi && rawApi.startsWith('http')) {
        const wsProto = rawApi.startsWith('https') ? 'wss:' : 'ws:';
        const cleanHost = rawApi.replace(/^https?:\/\//, '').replace(/\/api\/v1\/?$/, '').replace(/\/+$/, '');
        baseWs = `${wsProto}//${cleanHost}/api/v1/ws`;
      } else {
        baseWs = `${protocol}//${host}/api/v1/ws`;
      }
    }
    const params = new URLSearchParams();
    if (token) params.append('token', token);
    if (tableId) params.append('table_id', tableId);
    if (!token && qrToken) params.append('qr_token', qrToken);

    wsUrl = `${baseWs.replace(/\/+$/, '')}/${targetRestId}?${params.toString()}`;

    let established = false, fallback, fallbackReady = false, socketReady = false, fallbackTimer, linkCheckTimer;
    const publishState = value => {
      setConnected(value);
      setConnectionPhase(value ? 'connected' : established ? 'reconnecting' : 'connecting');
      if (value) {
        clearTimeout(linkCheckTimer); linkCheckTimer = undefined;
        established = true; setConnectionError(null);
        connectionMonitor.noteContact();
        window.dispatchEvent(new Event('restaron:ws-open'));
      } else if (linkCheckTimer === undefined) {
        // A live channel that stays down is the first sign of an outage: ask why.
        linkCheckTimer = setTimeout(() => { linkCheckTimer = undefined; void connectionMonitor.requestCheck(); }, 3000);
      }
    };
    const alive = () => connectionMonitor.noteContact();
    const denied = code => {
      setConnected(false); setConnectionPhase('denied');
      if (code === 4401) window.dispatchEvent(new Event('restaron:unauthorized'));
      else setConnectionError('Bu restoran uchun ulanishga ruxsat yo‘q. Qayta kiring.');
    };
    const handleMessage = data => {
        if (data.type === 'session_revoked' && data.user_id === user?.id) {
          window.dispatchEvent(new Event('restaron:unauthorized'));
          return;
        }
            // Audio & Toast triggers
            if (data.type === 'new_order' && !(user?.role === 'waiter' && data.waiter_id === user.id)) {
              playChime('urgent');
              addNotification({
                type: 'urgent',
                title: '🔔 Yangi buyurtma — Stol #{0}', titleArgs: [data.table_number],
                message: "{0} keldi. Jami: {1} so'm", messageArgs: [data.order_number, (data.total || 0).toLocaleString()],
              });
            } else if (data.type === 'kitchen_item_cancelled' && ['admin', 'developer'].includes(user?.role)) {
              playChime('urgent');
              addNotification({ type: 'warning', title: 'Oshxonadagi taom bekor qilindi',
                message: '{0}: {1} × {2}. Stol: {3}.', messageArgs: [data.waiter_name, data.dish_name, data.cancelled_qty, data.table ?? '—'] });
            } else if (data.type === 'call_waiter') {
              playChime('urgent');
              // 5. navigator.vibrate mavjud bo'lsa call_waiter chaqiruvida [200, 100, 200]
              if (typeof navigator !== 'undefined' && typeof navigator.vibrate === 'function') {
                try {
                  navigator.vibrate([200, 100, 200]);
                } catch (vErr) {}
              }
              // 6. call_waiter uchun avtomatik yo'qolish o'chirilgan
              addNotification({
                eventType: 'call_waiter',
                callId: data.id,
                type: 'urgent',
                title: '🙋 Ofitsiant chaqirildi — Stol #{0}', titleArgs: [data.table_number],
                message: data.note || "Mijoz ofitsiant yordamini kutmoqda",
                customMessage: Boolean(data.note),
              });
            } else if (data.type === 'call_completed') {
              const resolvedIds = new Set(data.resolved_call_ids || [data.call_id]);
              setNotifications((prev) => prev.filter((n) =>
                n.eventType !== 'call_waiter' || !resolvedIds.has(n.callId)));
            } else if (data.type === 'order_ready') {
              playChime('success');
              addNotification({
                eventType: 'order_ready',
                type: 'success',
                title: '🍳 Ovqat tayyor — Stol #{0}', titleArgs: [data.table_number],
                message: "{0} tayyor bo'ldi. Stolga olib boring!", messageArgs: [data.order_number],
              });
            } else if (data.type === 'order_delivered') {
              playChime('success');
              addNotification({
                type: 'info',
                title: '✅ Yetkazib berildi — Stol #{0}', titleArgs: [data.table_number],
                message: data.message || '{0} mijozga topshirildi', messageArgs: data.message ? [] : [data.order_number],
              });
            }

            // Callbacks for subscribers
            const listeners = listenersRef.current.get(data.type) || [];
            listeners.forEach((cb) => cb(data));

            const anyListeners = listenersRef.current.get('*') || [];
            anyListeners.forEach((cb) => cb(data));
    };
    const startFallback = () => {
      if (fallback || !token || !user || socketReady) return;
      const endpoint = new URL(wsUrl);
      endpoint.protocol = endpoint.protocol === 'wss:' ? 'https:' : 'http:';
      endpoint.pathname = endpoint.pathname.replace(/\/ws\/[^/]+$/, `/ws/events/${targetRestId}`);
      endpoint.search = '';
      fallback = openHttpEventConnection({url:endpoint.href, token, onMessage:handleMessage, onDenied:denied, onAlive:alive,
        onState: value => { fallbackReady = value; if (!socketReady) publishState(value); }});
    };
    const connection = openSocketConnection({
      url: wsUrl,
      onRetry: () => { if (!fallbackReady) setConnectionPhase('reconnecting'); startFallback(); },
      onState: value => {
        socketReady = value;
        if(value){clearTimeout(fallbackTimer);fallback?.dispose();fallback=undefined;fallbackReady=false;publishState(true);}
        else if(!fallbackReady)publishState(false);
      },
      onDenied: denied,
      onMessage: handleMessage,
      onAlive: alive,
    });
    // A stalled Upgrade must not hold up staff until every WebSocket retry fails.
    if (!socketReady) fallbackTimer = setTimeout(startFallback, 4000);
    const controls = { retryNow() { if (navigator.onLine === false) return; connection.retryNow(); fallback?.retryNow(); } };
    connectionRef.current = controls;
    // The server is back (the monitor saw it): reconnect now instead of waiting out the backoff.
    let linkWasDown = connectionMonitor.getState().status === 'down';
    const stopWatchingLink = connectionMonitor.subscribe(link => {
      const down = link.status === 'down';
      if (linkWasDown && !down && !socketReady && !fallbackReady) controls.retryNow();
      linkWasDown = down;
    });
    const resume = () => { if (navigator.onLine === false) return; connection.resume(); fallback?.resume(); };
    const offline = () => { connection.pause(); fallback?.pause(); socketReady = false; fallbackReady = false; publishState(false); };
    const onVisible = () => { if (document.visibilityState === 'visible') resume(); };
    document.addEventListener('visibilitychange', onVisible);
    window.addEventListener('online', resume);
    window.addEventListener('offline', offline);
    window.addEventListener('pageshow', resume);
    if (navigator.onLine === false) offline();
    return () => {
      document.removeEventListener('visibilitychange', onVisible);
      window.removeEventListener('online', resume);
      window.removeEventListener('offline', offline);
      window.removeEventListener('pageshow', resume);
      stopWatchingLink();
      connection.dispose();
      clearTimeout(fallbackTimer);
      clearTimeout(linkCheckTimer);
      fallback?.dispose();
      if (connectionRef.current === controls) connectionRef.current = null;
    };
  }, [token, user?.id, user?.role, user?.restaurant_id, restaurantId, tableId, qrToken, playChime, addNotification]);

  const addEventListener = useCallback((type, callback) => {
    if (!listenersRef.current.has(type)) {
      listenersRef.current.set(type, new Set());
    }
    listenersRef.current.get(type).add(callback);

    return () => {
      const set = listenersRef.current.get(type);
      if (set) set.delete(callback);
    };
  }, []);

  const connection = useMemo(() => ({
    connected, connectionError, connectionPhase, reconnect, addNotification, addEventListener, playChime,
  }), [connected, connectionError, connectionPhase, reconnect, addNotification, addEventListener, playChime]);
  const toasts = useMemo(() => ({ notifications, removeNotification }), [notifications, removeNotification]);
  return (
    <WebSocketContext.Provider value={connection}>
      <NotificationContext.Provider value={toasts}>{children}</NotificationContext.Provider>
    </WebSocketContext.Provider>
  );
};

export const useWebSocket = () => useContext(WebSocketContext);
export const useNotifications = () => useContext(NotificationContext);
export default WebSocketContext;
