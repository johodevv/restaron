// Collapse bursts and allow only one refresh in flight. A change during a
// request schedules one follow-up so that its newest state is not missed.
export function createRefreshScheduler(load, { delay = 200, setTimer = setTimeout, clearTimer = clearTimeout } = {}) {
  let timer = null, running = false, dirty = false, disposed = false;
  async function run() {
    timer = null;
    if (disposed) return;
    dirty = false;
    running = true;
    try { await load(); }
    catch (error) { console.warn('Refresh failed:', error); }
    finally { running = false; if (dirty && !disposed) schedule(); }
  }
  function schedule() {
    if (disposed) return;
    dirty = true;
    // Keep the first deadline: continuous traffic must not starve refreshes.
    if (running || timer !== null) return;
    timer = setTimer(run, delay);
  }
  return { schedule, dispose() { disposed = true; if (timer !== null) clearTimer(timer); },
    get disposed() { return disposed; } };
}

export const KITCHEN_EVENTS = new Set(['new_order', 'order_updated', 'order_paid', 'order_cancelled',
  'kitchen_ticket', 'order_status_updated', 'order_ready', 'order_delivered', 'table_status_updated']);
