import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { applyTheme, normalizeStaffColor, STAFF_COLORS } from '../src/utils/brand.js';

const read = (path) => readFileSync(new URL(`../${path}`, import.meta.url), 'utf8').replace(/\r\n/g, '\n');
const css = read('src/index.css');
// The declarations of the first rule that starts with exactly this selector.
const rule = (selector) => {
  const at = css.indexOf(`\n${selector} {`);
  assert.ok(at >= 0, selector);
  return css.slice(at, css.indexOf('}', at));
};

const fakeRoot = () => {
  const attributes = {};
  return { attributes, setAttribute: (n, v) => { attributes[n] = v; }, removeAttribute: (n) => { delete attributes[n]; } };
};

test('staff screens take the chosen colour and guests keep their own theme', () => {
  const root = fakeRoot();
  applyTheme(root, { staff: true, color: 'blue', guestTheme: 'elegant-dark' });
  assert.deepEqual(root.attributes, { 'data-theme': 'javapos', 'data-accent': 'blue' });
  applyTheme(root, { staff: false, color: 'blue', guestTheme: 'fresh-green' });
  assert.deepEqual(root.attributes, { 'data-theme': 'fresh-green' });
});

test('three colours are offered and violet is the default', () => {
  assert.deepEqual(STAFF_COLORS.map((c) => c.slug), ['violet', 'green', 'blue']);
  for (const value of [null, '', 'gold']) assert.equal(normalizeStaffColor(value), 'violet');
});

test('every colour defines the same staff palette', () => {
  const names = (text) => [...new Set(text.match(/--jp-[a-z0-9-]+(?=:)/g))].sort();
  const base = names(css.slice(css.indexOf(':root,\n[data-theme="javapos"] {'), css.indexOf('[data-theme="javapos"][data-accent="green"]')));
  for (const slug of ['green', 'blue']) {
    const own = names(rule(`[data-theme="javapos"][data-accent="${slug}"]`));
    // These follow another variable of the same colour on their own.
    const derived = ['--jp-fill', '--jp-fill-strong', '--jp-slate-600', '--jp-slate-700'];
    assert.deepEqual(own, base.filter((name) => !derived.includes(name)), slug);
  }
});

test('every palette variable used by staff styles exists', () => {
  const defined = new Set(css.match(/--jp-[a-z0-9-]+(?=:)/g));
  for (const file of ['src/index.css', 'src/pages/admin/TablesTab.css']) {
    for (const [, name] of read(file).matchAll(/var\((--jp-[a-z0-9-]+)\)/g)) assert.ok(defined.has(name), `${file} ${name}`);
  }
});

test('the payment window keeps its familiar colours', () => {
  const own = rule('[data-theme="javapos"] .dunyo-checkout');
  assert.match(own, /--jp-fill: #059669/);
  assert.match(own, /--jp-surface: #233645/);
  assert.match(own, /--jp-slate-700: #334155/);
  assert.match(css, /\.dunyo-checkout \{ max-width: 1180px;[^}]*background: #233645/);
});
