import React, { useEffect, useState } from 'react';
import { CheckCircle2, RefreshCw, ServerOff, WifiOff } from 'lucide-react';
import { useConnectionStatus, checkConnectionNow } from '../hooks/useConnectionStatus';
import { useWebSocket } from '../context/WebSocketContext';
import { useAuth } from '../context/AuthContext';
import { useUiLabel } from '../context/LanguageContext';

// A single failed request that recovers at once shows nothing.
const SHOW_AFTER_MS = 1500;
const LIVE_NOTICE_AFTER_MS = 2000;
const RESTORED_FOR_MS = 3000;

/** [what happened, what to do] per reason from utils/connectionStatus.js (uz; translations in interfaceLabels.json). */
export const CONNECTION_MESSAGES = {
  device_offline: ["Bu qurilmada internet yo'q.", 'Wi-Fi yoki mobil internetni tekshiring.'],
  server_offline: ["Server kompyuteri bilan aloqa yo'q: kompyuter o'chiq yoki unda internet yo'q.",
    'Server kompyuterini yoqing va internetini tekshiring.'],
  server_app_down: ['Server kompyuteri yoniq, lekin RestAron dasturi javob bermayapti.',
    "Server kompyuterida RestAron'ni qayta ishga tushiring."],
  server_slow: ['Server juda sekin javob beryapti.', 'Biroz kuting. Takrorlansa, server kompyuterini tekshiring.'],
  lan_unreachable: ["Server kompyuteri javob bermayapti: u o'chiq yoki bu qurilma boshqa Wi-Fi tarmog'ida.",
    "Server kompyuterini va Wi-Fi tarmog'ini tekshiring."],
  server_unreachable: ["Serverga ulanib bo'lmadi.", 'Internet ishlayapti, server javob bermadi. Qayta urinilmoqda.'],
};
const ASK_ADMIN = 'Administratorga xabar bering.';
const MANAGERS = new Set(['admin', 'cashier', 'developer']);

const pad = value => String(value).padStart(2, '0');
export function contactTime(timestamp, now = Date.now()) {
  if (!timestamp) return null;
  const at = new Date(timestamp), today = new Date(now);
  const time = `${pad(at.getHours())}:${pad(at.getMinutes())}`;
  return at.toDateString() === today.toDateString() ? time : `${pad(at.getDate())}.${pad(at.getMonth() + 1)} ${time}`;
}

function useElapsed(since, ms) {
  const [ready, setReady] = useState(false);
  useEffect(() => {
    setReady(false);
    if (!since) return undefined;
    const wait = Math.max(0, since + ms - Date.now());
    const timer = setTimeout(() => setReady(true), wait);
    return () => clearTimeout(timer);
  }, [since, ms]);
  return ready;
}

/**
 * The AliPos-style «Нет связи» bar for staff screens and the login page: why the server
 * cannot be reached, what to do, when it last answered. The reasons and the retry come
 * from the connection monitor.
 */
export default function ConnectionBanner() {
  const ui = useUiLabel();
  const state = useConnectionStatus();
  const live = useWebSocket() || {};
  const { user } = useAuth() || {};
  const [liveSince, setLiveSince] = useState(null);

  useEffect(() => {
    setLiveSince(user && live.connected === false ? Date.now() : null);
  }, [user, live.connected]);

  const down = state.status === 'down';
  const liveDown = Boolean(user) && live.connected === false;
  const allGood = !down && !liveDown;
  const showDown = useElapsed(down ? state.since : null, SHOW_AFTER_MS);
  // Keeps showing while the outage bar is still waiting its turn, so the bar never blinks off.
  const showLive = useElapsed(liveDown ? liveSince : null, LIVE_NOTICE_AFTER_MS);
  // «Aloqa tiklandi» only after staff saw the outage bar, and only once the server
  // and the live channel both work again.
  const [announced, setAnnounced] = useState(false);
  const [restoredAt, setRestoredAt] = useState(null);
  useEffect(() => { if (down && showDown) { setAnnounced(true); setRestoredAt(null); } }, [down, showDown]);
  useEffect(() => { if (announced && allGood) setRestoredAt(Date.now()); }, [announced, allGood]);
  const restoredDone = useElapsed(restoredAt, RESTORED_FOR_MS);
  useEffect(() => { if (restoredDone) { setAnnounced(false); setRestoredAt(null); } }, [restoredDone]);
  const showRestored = allGood && Boolean(restoredAt) && !restoredDone;

  const retry = () => {
    void checkConnectionNow();
    live.reconnect?.();
  };

  if (down && showDown) {
    const [what, todo] = CONNECTION_MESSAGES[state.reason] || CONNECTION_MESSAGES.server_unreachable;
    const serverSide = state.reason !== 'device_offline';
    const hint = serverSide && !MANAGERS.has(user?.role) && user ? ASK_ADMIN : todo;
    const Icon = state.reason === 'device_offline' ? WifiOff : ServerOff;
    const last = contactTime(state.lastContactAt);
    return (
      <div role="status" aria-live="polite" data-testid="connection-banner" data-reason={state.reason}
        className={`shrink-0 z-50 flex items-center gap-2.5 sm:gap-3 px-3 sm:px-4 py-2 shadow-lg text-xs sm:text-sm ${
          serverSide ? 'bg-red-600 text-white' : 'bg-amber-500 text-slate-950'}`}>
        <span aria-hidden="true" className={`w-9 h-9 sm:w-10 sm:h-10 rounded-full flex items-center justify-center shrink-0 ${
          serverSide ? 'bg-white text-red-600' : 'bg-slate-950 text-amber-400'}`}>
          <Icon className="w-5 h-5" />
        </span>
        <div className="min-w-0 flex-1 leading-snug">
          <p className="text-base font-black">{ui('Aloqa yo‘q')}</p>
          <p className="font-bold">{ui(what)}</p>
          <p className="opacity-90">
            {ui(hint)}
            {last && <span className="whitespace-nowrap"> · {ui('Oxirgi aloqa: {0}', last)}</span>}
          </p>
        </div>
        <button type="button" onClick={retry} disabled={state.checking} title={ui('Qayta urinish')}
          className={`min-w-[44px] min-h-[44px] justify-center px-3 sm:px-4 rounded-xl font-black shrink-0 flex items-center gap-1.5 disabled:opacity-70 ${
            serverSide ? 'bg-white text-red-700' : 'bg-slate-950 text-amber-300'}`}>
          <RefreshCw className={`w-4 h-4 ${state.checking ? 'animate-spin' : ''}`} aria-hidden="true" />
          <span className="sr-only sm:not-sr-only">{ui(state.checking ? 'Tekshirilmoqda...' : 'Qayta urinish')}</span>
        </button>
      </div>
    );
  }

  if (liveDown && (showLive || live.connectionError)) {
    return (
      <div role="status" aria-live="polite" data-testid="connection-banner" data-reason="live_channel"
        className="shrink-0 z-50 bg-amber-500/95 text-slate-950 font-bold px-4 py-2 text-center text-xs sm:text-sm flex items-center justify-center gap-2 shadow-md">
        <RefreshCw className="w-4 h-4 animate-spin shrink-0" aria-hidden="true" />
        <span>{live.connectionError || ui(live.connectionPhase === 'connecting' ? 'Jonli aloqa o‘rnatilmoqda...' : "Aloqa yo'q, qayta ulanmoqda...")}</span>
        {!live.connectionError && (
          <button type="button" onClick={retry} className="min-h-[36px] px-2 rounded-lg border border-black/30 shrink-0">{ui('Qayta urinish')}</button>
        )}
      </div>
    );
  }

  if (showRestored) {
    return (
      <div role="status" aria-live="polite" data-testid="connection-banner" data-reason="restored"
        className="shrink-0 z-50 bg-emerald-600 text-white font-bold px-4 py-2 text-center text-xs sm:text-sm flex items-center justify-center gap-2 shadow-md">
        <CheckCircle2 className="w-4 h-4 shrink-0" aria-hidden="true" />
        <span>{ui('Aloqa tiklandi')}</span>
      </div>
    );
  }
  return null;
}
