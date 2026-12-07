// Only navigation belongs in browser history. Never store orders, tokens or prices.
export function createPanelHistory(browser, initial, restore, canRestore = () => true, normalize = value => value) {
  const namespace = `panel-${Date.now()}-${Math.random()}`;
  const key = value => JSON.stringify(value);
  let frames = [initial], index = 0, pending = null, desired = initial, deferred = null, disposed = false;
  const state = i => ({ ...browser.history.state, restaronPanel: { namespace, index: i } });
  // One same-document boundary lets Back at the staff root stay in the panel.
  browser.history.replaceState(state(-1), '');
  browser.history.pushState(state(0), '');

  function moveTo(target, from) {
    pending = target;
    browser.history.go(target - from);
  }

  function update(snapshot) {
    desired = snapshot;
    if (disposed || pending !== null) return;
    if (deferred) {
      const attempt = deferred;
      if (key(snapshot) !== key(attempt.from)) deferred = null;
      else if (canRestore()) {
        deferred = null;
        if (restore(attempt.to) !== false) update(attempt.to);
        return;
      }
    }
    if (key(snapshot) === key(frames[index])) return;
    let previous = -1;
    for (let i = index - 1; i >= 0; i -= 1) {
      if (key(frames[i]) === key(snapshot)) { previous = i; break; }
    }
    if (previous >= 0) moveTo(previous, index);
    else {
      frames = frames.slice(0, index + 1);
      frames.push(snapshot); index += 1;
      browser.history.pushState(state(index), '');
    }
  }

  function onPop(event) {
    if (disposed) return;
    const target = event.state?.restaronPanel;
    if (target?.namespace !== namespace || target.index < -1 || (target.index >= 0 && !frames[target.index])) return;
    const position = target.index;
    if (pending !== null) {
      if (position !== pending) { moveTo(pending, position); return; }
      index = position; pending = null;
      update(desired);
      return;
    }
    // The boundary is navigation protection, never an order/pay/send action.
    if (position === -1 && index === 0) { moveTo(0, -1); return; }
    const next = normalize(frames[Math.max(0, position)]);
    // A child can unregister its overlay just after its parent changes screen.
    // Ignore that invisible intermediate entry in the same Back gesture.
    if (position > 0 && position < index && key(next) === key(normalize(desired))) {
      browser.history.go(-1);
      return;
    }
    if (!canRestore()) {
      deferred = { from: desired, to: next };
      moveTo(index, position);
      return;
    }
    deferred = null;
    // A leave confirmation can reject restoration. Rebound to the current
    // frame instead of silently consuming it under the still-open order.
    if (restore(next) === false) { moveTo(index, position); return; }
    desired = next;
    index = Math.max(0, position);
    if (position === -1) moveTo(0, -1);
  }
  browser.addEventListener('popstate', onPop);
  return { update, dispose() { disposed = true; browser.removeEventListener('popstate', onPop); } };
}
