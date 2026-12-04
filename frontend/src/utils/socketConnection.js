// One owner per connection. Old sockets and timers cannot replace a newer login.
export function openSocketConnection({ url, onState, onMessage, onDenied, onRetry = () => {}, onAlive = () => {}, Socket = WebSocket,
  now = Date.now, later = setTimeout, cancelLater = clearTimeout,
  repeat = setInterval, cancelRepeat = clearInterval, random = Math.random }) {
  let socket, retry, heartbeat, deadline, disposed = false, paused = false, denied = false, attempts = 0, lastSeen = 0, connectingSince = 0;
  let lastManualRetry = -Infinity, probe;
  const clearProbe = () => { cancelLater(probe); probe = undefined; };
  const clearTimers = () => { cancelLater(retry); cancelLater(deadline); cancelRepeat(heartbeat); clearProbe(); };
  const retire = () => {
    if (!socket) return;
    socket.onopen = socket.onclose = socket.onmessage = socket.onerror = null;
    try { socket.close(); } catch {}
    socket = null;
  };
  const schedule = () => {
    if (disposed || paused || denied) return;
    cancelLater(retry);
    const delay = Math.min(1000 * 2 ** attempts++, 15000) + Math.floor(random() * 500);
    retry = later(connect, delay);
    onRetry();
  };
  const reconnect = () => { clearTimers(); retire(); onState(false); schedule(); };
  // Mobile radios may disappear before readyState/onclose catch up. Never let
  // a throwing keepalive leave a dead socket outside the reconnect lifecycle.
  const send = (current, type) => {
    if (disposed || socket !== current) return;
    try {
      if (current.readyState !== Socket.OPEN) { reconnect(); return; }
      current.send(JSON.stringify({ type }));
    } catch { reconnect(); }
  };
  const checkAlive = current => {
    // Resume events often arrive together. Never postpone an existing deadline.
    if (probe !== undefined) return;
    probe = later(() => {
      probe = undefined;
      if (!disposed && socket === current) reconnect();
    }, 5000);
    send(current, 'ping');
  };
  const connect = () => {
    if (disposed || paused || denied) return;
    clearTimers(); retire();
    try {
      connectingSince = now();
      const current = socket = new Socket(url);
      const active = () => !disposed && socket === current;
      deadline = later(() => { if (active()) reconnect(); }, 12000);
      current.onopen = () => {
        if (!active()) return;
        cancelLater(deadline); attempts = 0; lastSeen = now(); onState(true);
        heartbeat = repeat(() => {
          if (!active()) return;
          if (now() - lastSeen > 60000) { reconnect(); return; }
          // Server pings already keep the channel alive. Probe only if it went quiet.
          if (now() - lastSeen > 30000) checkAlive(current);
        }, 25000);
      };
      current.onmessage = event => {
        if (!active()) return;
        let data;
        try { data = JSON.parse(event.data); } catch { return; }
        if (!data || typeof data !== 'object') return;
        lastSeen = now(); clearProbe(); onAlive();
        if (data.type === 'ping') {
          send(current, 'pong');
          return;
        }
        if (data.type !== 'pong') onMessage(data);
      };
      current.onclose = event => {
        if (!active()) return;
        clearTimers(); retire(); onState(false);
        if ([4401, 4403].includes(event.code)) { denied = true; onDenied(event.code); return; }
        schedule();
      };
      current.onerror = () => { if (active()) reconnect(); };
    } catch { onState(false); schedule(); }
  };
  connect();
  return {
    pause() {
      if (disposed || denied || paused) return;
      paused = true; clearTimers(); retire(); onState(false);
    },
    retryNow() {
      // An explicit click must bypass the automatic backoff/handshake wait.
      // Throttle rapid clicks without changing phone lifecycle resume behavior.
      if (disposed || denied || (!paused && now() - lastManualRetry < 1000)) return;
      paused = false;
      lastManualRetry = now();
      attempts = 0;
      onState(false);
      connect();
    },
    resume() {
      if (disposed || denied) return;
      if (paused) { paused = false; attempts = 0; onState(false); connect(); return; }
      // visibilitychange, pageshow and online can arrive together. Preserve a
      // live handshake instead of repeatedly resetting its deadline.
      if (socket?.readyState === 0 && now() - connectingSince < 12000) return;
      if (!socket || socket.readyState !== Socket.OPEN || now() - lastSeen > 45000) {
        attempts = 0; onState(false); connect();
      } else checkAlive(socket);
    },
    dispose() { disposed = true; clearTimers(); retire(); },
  };
}
