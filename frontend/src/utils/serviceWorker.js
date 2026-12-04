/**
 * Registers /sw.js (public/sw.js). It only steps in when a page itself cannot be opened
 * and shows our explanation (public/offline.html) instead of Cloudflare's 1033/502 page.
 *
 * - Production build on HTTPS (or localhost) only: a LAN address like http://192.168.x.x
 *   is not a secure context, so browsers do not allow service workers there anyway.
 * - Build with VITE_SERVICE_WORKER=off to remove it from every device on its next visit.
 */
export function registerServiceWorker({
  env = import.meta.env || {}, nav = globalThis.navigator, win = globalThis.window,
} = {}) {
  const container = nav?.serviceWorker;
  if (!container || !win?.isSecureContext) return Promise.resolve(null);
  if (env.VITE_SERVICE_WORKER === 'off') {
    return Promise.resolve(container.getRegistrations?.() || [])
      .then(list => Promise.all(list.map(registration => registration.unregister())))
      .then(() => null, () => null);
  }
  if (!env.PROD) return Promise.resolve(null);
  const register = () => container.register('/sw.js', { scope: '/' }).catch(() => null);
  // Register after the app has loaded, so the first visit is not slowed down.
  if (win.document?.readyState === 'complete') return register();
  return new Promise(resolve => win.addEventListener('load', () => resolve(register()), { once: true }));
}
