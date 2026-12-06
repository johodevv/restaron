/**
 * In-app replacements for window.confirm / prompt / alert (D5). The browser's own boxes look foreign, block the
 * page and are cancelled silently by some embedded browsers, so «Отменить пречек» could not be confirmed there.
 * Each call returns a Promise: confirm → true/false, prompt → text or null, alert → undefined.
 * Pure module (no JSX or CSS), so any screen can import it; components/AppDialog.jsx draws the requests.
 */
let show = null;
const waiting = [];

function request(item) {
  return new Promise(resolve => {
    const entry = { ...item, resolve };
    if (show) show(entry);
    else waiting.push(entry);
  });
}

export const appConfirm = (message, { title, okLabel, danger = false } = {}) =>
  request({ kind: 'confirm', message, title, okLabel, danger });
export const appPrompt = (message, defaultValue = '', { title, okLabel, inputMode } = {}) =>
  request({ kind: 'prompt', message, defaultValue, title, okLabel, inputMode });
export const appAlert = (message, { title } = {}) => request({ kind: 'alert', message, title });

/** Called by the mounted host; requests made before it mounted are handed over at once. Returns the disconnect. */
export function connectDialogHost(add) {
  show = add;
  const early = waiting.splice(0);
  if (early.length) add(...early);
  return () => { if (show === add) show = null; };
}
