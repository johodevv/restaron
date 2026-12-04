/* RestAron service worker: our own message instead of Cloudflare's blank error pages.
 *
 * It does ONE thing. When a page itself cannot be opened (server PC off or without
 * internet -> Cloudflare 1033/530; RestAron stopped -> 502; this device has no internet
 * -> no answer at all), it shows /offline.html with the reason. That page re-checks the
 * server and opens the app as soon as it answers.
 *
 * API calls, live updates, files and images are never touched or cached: only page
 * loads (navigations) pass through here, and a page that loads is returned unchanged.
 *
 * To remove it from every device: build with VITE_SERVICE_WORKER=off (the app then
 * unregisters it), or ship this file with only `self.registration.unregister()`.
 */
'use strict';

const VERSION = '1';
const CACHE = 'restaron-offline-' + VERSION;
const PAGE = '/offline.html';
const OFFLINE = new Set([521, 522, 523, 525, 526, 530]);
const APP_DOWN = new Set([502, 503, 520]);
const SLOW = new Set([504, 524]);
const REFRESH_EVERY_MS = 60 * 60 * 1000;
// Paths that are not app pages: opened directly they go to the network untouched.
const NOT_PAGES = /^\/(api|uploads|assets|health|docs|redoc)(\/|$)|^\/openapi\.json$/;
let savedAt = 0;

// Used only if the saved page is missing (storage cleared): same message, minimal.
const FALLBACK = '<!doctype html><html lang="uz" data-reason="" data-status=""><head><meta charset="utf-8">' +
  '<meta name="viewport" content="width=device-width, initial-scale=1"><title>Dunyo Choyxonasi</title></head>' +
  '<body style="margin:0;min-height:100vh;display:flex;align-items:center;justify-content:center;' +
  'background:#0f1115;color:#f1f5f9;font:16px/1.5 system-ui,sans-serif;text-align:center;padding:24px">' +
  "<div><h1 style=\"font-size:20px\">Server bilan aloqa yo'q</h1><p>Нет связи с сервером</p>" +
  '<button onclick="location.reload()" style="min-height:48px;padding:0 24px;border:0;border-radius:12px;' +
  'background:#059669;color:#fff;font:inherit;font-weight:700">Qayta urinish / Повторить</button></div>' +
  '<script>setTimeout(function(){location.reload()},15000)</script></body></html>';

function reasonFor(response) {
  // RestAron's own answers are JSON; Cloudflare and the tunnel answer with HTML pages.
  if (/json/i.test(response.headers.get('content-type') || '')) return null;
  if (OFFLINE.has(response.status)) return 'server_offline';
  if (APP_DOWN.has(response.status)) return 'server_app_down';
  if (SLOW.has(response.status)) return 'server_slow';
  return null;
}

async function savePage() {
  const cache = await caches.open(CACHE);
  await cache.add(new Request(PAGE, { cache: 'reload', credentials: 'omit' }));
  savedAt = Date.now();
}

async function errorPage(reason, status) {
  let html = FALLBACK;
  try {
    const saved = await (await caches.open(CACHE)).match(PAGE);
    if (saved) html = await saved.text();
  } catch (error) { /* keep the fallback */ }
  html = html.replace('data-reason=""', 'data-reason="' + reason + '"')
    .replace('data-status=""', 'data-status="' + (status || '') + '"');
  return new Response(html, {
    status: 200,
    headers: { 'Content-Type': 'text/html; charset=utf-8', 'Cache-Control': 'no-store' },
  });
}

self.addEventListener('install', event => {
  event.waitUntil(savePage().then(() => self.skipWaiting()));
});

self.addEventListener('activate', event => {
  event.waitUntil((async () => {
    for (const key of await caches.keys()) {
      if (key.startsWith('restaron-offline-') && key !== CACHE) await caches.delete(key);
    }
    if (self.registration.navigationPreload) {
      try { await self.registration.navigationPreload.enable(); } catch (error) { /* optional speed-up */ }
    }
    await self.clients.claim();
  })());
});

self.addEventListener('fetch', event => {
  const request = event.request;
  if (request.mode !== 'navigate' || request.method !== 'GET') return;
  const url = new URL(request.url);
  if (url.origin !== self.location.origin) return;
  if (url.pathname === PAGE || NOT_PAGES.test(url.pathname)) {
    // Not an app page: answer exactly as the network does (reusing the preloaded reply).
    event.respondWith((async () => (await event.preloadResponse) || fetch(request))());
    return;
  }
  event.respondWith((async () => {
    let response;
    try {
      response = (await event.preloadResponse) || await fetch(request);
    } catch (error) {
      return errorPage('network', 0);
    }
    const reason = reasonFor(response);
    if (reason) return errorPage(reason, response.status);
    if (response.ok && Date.now() - savedAt > REFRESH_EVERY_MS) {
      try { event.waitUntil(savePage().catch(() => {})); } catch (error) { /* page already answered */ }
    }
    return response;
  })());
});
