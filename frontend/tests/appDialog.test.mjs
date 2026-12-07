import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync, readdirSync, statSync } from 'node:fs';
import { join } from 'node:path';

const src = new URL('../src/', import.meta.url);
const read = path => readFileSync(new URL(path, src), 'utf8');
const files = dir => readdirSync(new URL(dir, src)).flatMap(name => {
  const path = join(dir, name).replaceAll('\\', '/');
  return statSync(new URL(path, src)).isDirectory() ? files(path + '/') : /\.jsx?$/.test(name) ? [path] : [];
});
const browserBox = /window\.(confirm|prompt|alert)\(|[^.\w](confirm|prompt|alert)\(/;

test('D5: no screen uses the browser alert / confirm / prompt box', () => {
  const found = files('').filter(path => !path.endsWith('AppDialog.jsx') && browserBox.test(read(path)));
  assert.deepEqual(found, []);
});

test('D5: the dialog host is mounted once and the risky confirms are awaited', () => {
  assert.match(read('main.jsx'), /<AppDialogHost \/>/);
  const pos = read('pages/waiter/pos/useWaiterPos.js');
  assert.match(pos, /await appConfirm\(/);
  assert.match(pos, /await appPrompt\(/);
  // A slow answer must not cancel the precheck of a table the waiter has since left.
  assert.match(pos, /activeOrderRef\.current\?\.id !== order\.id/);
  assert.match(read('pages/waiter/alipos/alipos.css'), /\.app-dialog-host \.ap-veil \{ z-index: 200; \}/);
  // An empty kitchen send gives inline feedback; it must never prompt to print again.
  assert.doesNotMatch(read('pages/waiter/pos/useKitchenSend.js'), /appConfirm/);
});

test('D5: requests wait for the host, keep their order and resolve with the answer', async () => {
  const { appAlert, appConfirm, appPrompt, connectDialogHost } = await import('../src/utils/appDialog.js');
  const early = appConfirm('Oldin', { danger: true });
  const shown = [];
  const disconnect = connectDialogHost((...entries) => shown.push(...entries));
  const typed = appPrompt('Miqdor', '1', { inputMode: 'decimal' });
  const note = appAlert('Xabar');
  assert.deepEqual(shown.map(entry => [entry.kind, entry.message]), [['confirm', 'Oldin'], ['prompt', 'Miqdor'], ['alert', 'Xabar']]);
  assert.equal(shown[0].danger, true);
  assert.equal(shown[1].defaultValue, '1');
  shown[0].resolve(false); shown[1].resolve('2,5'); shown[2].resolve(undefined);
  assert.deepEqual([await early, await typed, await note], [false, '2,5', undefined]);
  disconnect();
});
