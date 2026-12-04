import test from 'node:test';
import assert from 'node:assert/strict';
import { createRequire } from 'node:module';
import { fileURLToPath } from 'node:url';
import { runInNewContext } from 'node:vm';
import { buildSync } from 'esbuild';
import api from '../src/utils/api.js';

const require = createRequire(import.meta.url);
function load(path) {
  const code = buildSync({
    entryPoints: [fileURLToPath(new URL(path, import.meta.url))],
    bundle: true, packages: 'external', platform: 'node', format: 'cjs', write: false,
  }).outputFiles[0].text;
  const module = { exports: {} };
  runInNewContext(code, { module, exports: module.exports, require, process, console });
  return module.exports;
}
const { CONNECTION_MESSAGES, contactTime } = load('../src/components/ConnectionBanner.jsx');
const { posLabel } = load('../src/utils/posLabels.js');

test('every connection message staff can see is translated to Russian and English', () => {
  const texts = Object.values(CONNECTION_MESSAGES).flat()
    .concat(['Administratorga xabar bering.', 'Aloqa tiklandi', 'Oxirgi aloqa: {0}', 'Tekshirilmoqda...', 'Qayta urinish', 'Aloqa yo‘q', 'Aloqa bor']);
  for (const text of texts) {
    for (const lang of ['ru', 'en']) assert.notEqual(posLabel(text, lang), text, `${lang}: ${text}`);
  }
});

test('API errors for a missing server are translated, with the unknown-result warning too', async t => {
  const original = Object.fromEntries(['fetch', 'localStorage', 'sessionStorage', 'window'].map(key => [key, globalThis[key]]));
  t.after(() => Object.assign(globalThis, original));
  globalThis.localStorage = { getItem: () => null };
  globalThis.sessionStorage = { getItem: () => null, setItem() {} };
  globalThis.window = { location: { protocol: 'https:' }, dispatchEvent() {} };
  for (const status of [530, 502, 524]) {
    globalThis.fetch = async () => new Response('<html>cf</html>', { status, headers: { 'Content-Type': 'text/html', 'cf-ray': 'x' } });
    for (const call of [() => api.get('/tables/'), () => api.post('/orders/1/send-to-kitchen', {})]) {
      const error = await call().catch(e => e);
      for (const lang of ['ru', 'en']) assert.notEqual(posLabel(error.message, lang), error.message, `${status} ${lang}: ${error.message}`);
    }
  }
});

test('last contact shows the time today and the date before that', () => {
  const now = new Date(2026, 11, 4, 15, 0).getTime();
  assert.equal(contactTime(new Date(2026, 11, 4, 9, 5).getTime(), now), '09:05');
  assert.equal(contactTime(new Date(2026, 11, 3, 23, 59).getTime(), now), '03.12 23:59');
  assert.equal(contactTime(null, now), null);
});
