// Order timestamps belong to the server's clock. Device clocks can differ by
// hours, so advance a server sample with monotonic time, not the phone's clock.
export function createServerClock({ tick = () => performance.now(), wall = () => Date.now() } = {}) {
  let sample = null;
  const listeners = new Set();
  const now = () => sample ? sample.time + tick() - sample.received : wall();
  return {
    now,
    sync(headers, sent, received = tick()) {
      const value = headers.get('x-restaron-time');
      const time = value ? Number(value) : NaN;
      if (!Number.isFinite(time) || time <= 0 || received < sent ||
          Number(headers.get('age')) > 0 || (sample && sent < sample.sent)) return;
      const previous = now();
      const first = !sample;
      sample = { time: time + (received - sent) / 2, received, sent };
      if (first || Math.abs(now() - previous) >= 1000) listeners.forEach(listener => listener());
    },
    subscribe(listener) {
      listeners.add(listener);
      return () => listeners.delete(listener);
    },
  };
}

export const serverClock = createServerClock();
