/**
 * Connection health shared by the whole app (AliPos: «Подключено» / «Нет связи»).
 *
 * It answers one question for staff: WHY the server cannot be reached right now.
 *   device_offline     this phone/PC has no internet (or its Wi-Fi has none)
 *   server_offline     Cloudflare cannot reach the server PC (530 = error 1033, 521–523):
 *                      the PC is off, has no internet, or its tunnel program stopped
 *   server_app_down    the server PC is online, but RestAron is not answering (502, 520)
 *   server_slow        the server answers too slowly (504, 524)
 *   lan_unreachable    a local address (192.168.x.x) does not answer: server PC off,
 *                      or this device is on another Wi-Fi
 *   server_unreachable the internet works, the server did not answer (anything else)
 *
 * The API client and the live channel report contact and failures here. While the
 * server is unreachable, a cheap `/health/live` check repeats until it answers. The
 * monitor stays inert until start(), so importing it (tests, tools) sends nothing.
 */

export const CONNECTION_REASONS = Object.freeze([
  'device_offline', 'server_offline', 'server_app_down', 'server_slow', 'lan_unreachable', 'server_unreachable',
]);
const REASON_SET = new Set(CONNECTION_REASONS);

const OFFLINE_STATUSES = new Set([521, 522, 523, 525, 526, 530]);
const APP_DOWN_STATUSES = new Set([502, 520]);
const SLOW_STATUSES = new Set([504, 524]);

export const LAST_CONTACT_KEY = 'restaron_last_contact';
export const HEALTH_PATH = '/health/live';
// Answered by the Cloudflare edge itself, even when the server PC is off.
export const EDGE_PATH = '/cdn-cgi/trace';
const FAST_POLL_MS = 5000;
const SLOW_POLL_MS = 15000;
const FAST_POLL_WINDOW_MS = 60000;
const CHECK_TIMEOUT_MS = 8000;
const EDGE_TIMEOUT_MS = 5000;
const PERSIST_EVERY_MS = 15000;

/** The connection problem an HTTP status shows, or null when the server itself answered. */
export function reasonForStatus(status, contentType = '') {
  // RestAron's own errors are JSON with a reason; only a proxy in front of it answers otherwise.
  if (/json/i.test(contentType || '')) return null;
  if (OFFLINE_STATUSES.has(status)) return 'server_offline';
  if (APP_DOWN_STATUSES.has(status) || status === 503) return 'server_app_down';
  if (SLOW_STATUSES.has(status)) return 'server_slow';
  return null;
}

/** True for addresses that only work inside the restaurant network (no Cloudflare in front). */
export function isLocalHost(hostname = '') {
  const host = String(hostname || '').toLowerCase().replace(/^\[|\]$/g, '');
  if (!host) return false;
  return host === 'localhost' || host.endsWith('.localhost') || host.endsWith('.local') || host === '::1' ||
    /^127\./.test(host) || /^10\./.test(host) || /^192\.168\./.test(host) || /^169\.254\./.test(host) ||
    /^172\.(1[6-9]|2\d|3[01])\./.test(host) || /^f[cd][0-9a-f]{2}:/.test(host) || /^fe80:/.test(host);
}

function defaultApiBase() {
  try { return import.meta.env?.VITE_API_URL || ''; } catch { return ''; }
}

async function timedFetch(fetcher, url, ms, later, cancelLater) {
  const controller = typeof AbortController === 'function' ? new AbortController() : null;
  const timer = later(() => controller?.abort(), ms);
  try {
    return await fetcher(url, { cache: 'no-store', credentials: 'omit', signal: controller?.signal });
  } finally {
    cancelLater(timer);
  }
}

export function createConnectionMonitor(options = {}) {
  const now = options.now || (() => Date.now());
  const later = options.later || ((fn, ms) => setTimeout(fn, ms));
  const cancelLater = options.cancelLater || (id => clearTimeout(id));
  const fetcher = (...args) => (options.fetcher || globalThis.fetch)(...args);
  const storage = () => (options.storage !== undefined ? options.storage : globalThis.localStorage);
  const online = () => (options.online ? options.online() : globalThis.navigator?.onLine);
  const apiBase = () => (options.apiBase !== undefined ? options.apiBase : defaultApiBase());

  const url = path => {
    const base = apiBase();
    if (/^https?:\/\//i.test(base)) {
      try { return new URL(path, base).href; } catch { /* fall through to same origin */ }
    }
    return path;
  };
  const host = () => {
    const base = apiBase();
    if (/^https?:\/\//i.test(base)) {
      try { return new URL(base).hostname; } catch { /* fall through */ }
    }
    return globalThis.location?.hostname || '';
  };

  const readLastContact = () => {
    try {
      const value = Number(storage()?.getItem?.(LAST_CONTACT_KEY));
      return Number.isFinite(value) && value > 0 ? value : null;
    } catch { return null; }
  };

  let lastContact = readLastContact();
  let lastPersisted = 0;
  let state = Object.freeze({ status: 'ok', reason: null, since: null, lastContactAt: lastContact, checking: false, restoredAt: null });
  const listeners = new Set();
  let started = false, timer = null, inFlight = null, detach = null;

  const set = patch => {
    state = Object.freeze({ ...state, ...patch });
    for (const listener of [...listeners]) {
      try { listener(state); } catch { /* one broken subscriber must not stop the others */ }
    }
  };
  const persist = (at, force = false) => {
    if (!force && at - lastPersisted < PERSIST_EVERY_MS) return;
    lastPersisted = at;
    try { storage()?.setItem?.(LAST_CONTACT_KEY, String(at)); } catch { /* storage may be full or blocked */ }
  };
  const pollDelay = () => (now() - (state.since ?? now()) < FAST_POLL_WINDOW_MS ? FAST_POLL_MS : SLOW_POLL_MS);
  const cancelTimer = () => { if (timer !== null) { cancelLater(timer); timer = null; } };
  const schedule = ms => {
    cancelTimer();
    if (!started || state.status !== 'down') return;
    timer = later(() => { timer = null; void check(); }, ms);
  };

  function noteContact(at = now()) {
    // A reply sent before the device went offline must not hide an offline device.
    if (online() === false) return;
    lastContact = at;
    if (state.status === 'down') {
      persist(at, true);
      cancelTimer();
      set({ status: 'ok', reason: null, since: null, lastContactAt: at, restoredAt: at });
      return;
    }
    persist(at);
  }

  function noteFailure(reason, at = now()) {
    if (!REASON_SET.has(reason)) return;
    if (state.status !== 'down' || state.reason !== reason) {
      set({ status: 'down', reason, since: state.status === 'down' ? state.since : at, lastContactAt: lastContact, restoredAt: null });
    }
    if (timer === null && !inFlight) schedule(pollDelay());
  }

  async function networkReason() {
    if (online() === false) return 'device_offline';
    if (isLocalHost(host())) return 'lan_unreachable';
    try {
      await timedFetch(fetcher, url(EDGE_PATH), EDGE_TIMEOUT_MS, later, cancelLater);
      return 'server_unreachable';  // any reply: the internet works, the server did not answer
    } catch {
      return 'device_offline';
    }
  }

  function check() {
    if (!started) return Promise.resolve(state);
    if (inFlight) return inFlight;
    cancelTimer();
    set({ checking: true });
    inFlight = (async () => {
      try {
        const response = await timedFetch(fetcher, url(HEALTH_PATH), CHECK_TIMEOUT_MS, later, cancelLater);
        const reason = response.ok ? null : reasonForStatus(response.status, response.headers?.get?.('content-type'));
        if (reason) noteFailure(reason);
        else noteContact();
      } catch {
        noteFailure(await networkReason());
      } finally {
        inFlight = null;
        set({ checking: false });
        if (state.status === 'down') schedule(pollDelay());
      }
      return state;
    })();
    return inFlight;
  }

  function start() {
    if (started) return;
    started = true;
    const win = globalThis.window, doc = globalThis.document;
    const onOnline = () => { void check(); };
    const onOffline = () => noteFailure('device_offline');
    const onVisible = () => { if (doc?.visibilityState === 'visible' && state.status === 'down') void check(); };
    win?.addEventListener?.('online', onOnline);
    win?.addEventListener?.('offline', onOffline);
    doc?.addEventListener?.('visibilitychange', onVisible);
    detach = () => {
      win?.removeEventListener?.('online', onOnline);
      win?.removeEventListener?.('offline', onOffline);
      doc?.removeEventListener?.('visibilitychange', onVisible);
    };
    if (online() === false) noteFailure('device_offline');
    else if (state.status === 'down') schedule(0);
  }

  function stop() {
    started = false;
    cancelTimer();
    detach?.();
    detach = null;
  }

  return {
    getState: () => state,
    subscribe(listener) {
      listeners.add(listener);
      return () => listeners.delete(listener);
    },
    noteContact,
    noteFailure,
    /** Ask now (after a failed request or a dropped live channel); no-op until started. */
    requestCheck: () => check(),
    start,
    stop,
  };
}

export const connectionMonitor = createConnectionMonitor();
