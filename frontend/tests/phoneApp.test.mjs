import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { applyBrand, isStaffSide, GUEST_HEAD, STAFF_BRAND, STAFF_HEAD } from '../src/utils/brand.js';

const read = (path) => readFileSync(new URL(`../${path}`, import.meta.url));
const manifest = JSON.parse(read('public/manifest.webmanifest').toString('utf-8'));
const html = read('index.html').toString('utf-8');

// A PNG keeps its width and height in the first (IHDR) block.
const pngSize = (name) => {
  const data = read(`public/${name}`);
  assert.equal(data.subarray(1, 4).toString('ascii'), 'PNG', name);
  return `${data.readUInt32BE(16)}x${data.readUInt32BE(20)}`;
};

// Just enough of a document head for applyBrand.
const fakeDocument = () => {
  const items = [];
  const element = (tag, attributes = {}) => ({
    tag, attributes,
    setAttribute(name, value) { this.attributes[name] = value; },
    remove() { items.splice(items.indexOf(this), 1); },
  });
  items.push(element('link', { rel: 'icon' }), element('link', { rel: 'apple-touch-icon' }),
    element('meta', { name: 'apple-mobile-web-app-title' }));
  const find = (selector) => {
    const [, tag, key, value] = selector.match(/^(\w+)\[([\w-]+)="([^"]+)"\]$/);
    return items.find((item) => item.tag === tag && item.attributes[key] === value) || null;
  };
  return {
    title: '', createElement: (tag) => element(tag), find,
    head: { querySelector: find, appendChild: (item) => items.push(item) },
  };
};

test('the phone app is JavaPos and opens full screen on the staff address', () => {
  assert.equal(manifest.name, STAFF_BRAND.name);
  assert.equal(manifest.short_name, STAFF_BRAND.name);
  assert.equal(manifest.display, 'standalone');
  assert.equal(manifest.start_url, '/login');
  assert.equal(manifest.scope, '/');
});

test('every manifest icon exists in the declared size', () => {
  for (const icon of manifest.icons) assert.equal(pngSize(icon.src.slice(1)), icon.sizes, icon.src);
  const any = manifest.icons.filter((icon) => icon.purpose === 'any').map((icon) => icon.sizes);
  assert.deepEqual(any, ['192x192', '512x512']);
  assert.ok(manifest.icons.some((icon) => icon.purpose === 'maskable'));
});

test('the page starts as the guests\' Dunyo Choyxonasi page, without the staff phone app', () => {
  assert.ok(html.includes(`href="${GUEST_HEAD.icon}"`));
  assert.ok(html.includes(`<link rel="apple-touch-icon" href="${GUEST_HEAD.touchIcon}" />`));
  assert.ok(!html.includes('rel="manifest"'));
  assert.ok(!html.includes('JavaPos</title>'));
  for (const path of [GUEST_HEAD.touchIcon, STAFF_HEAD.touchIcon]) assert.equal(pngSize(path.slice(1)), '180x180');
  for (const path of [STAFF_HEAD.icon, STAFF_BRAND.mark]) assert.ok(pngSize(path.slice(1)));
});

test('staff get JavaPos in the page head; guests get Dunyo back', () => {
  const doc = fakeDocument();
  const manifestLink = () => doc.find('link[rel="manifest"]');
  const icon = () => doc.find('link[rel="icon"]').attributes.href;

  applyBrand(doc, true, 'Menyu');
  applyBrand(doc, true, 'Menyu');
  assert.equal(doc.title, 'JavaPos');
  assert.equal(icon(), STAFF_HEAD.icon);
  assert.equal(manifestLink().attributes.href, '/manifest.webmanifest');
  assert.equal(doc.find('meta[name="apple-mobile-web-app-title"]').attributes.content, 'JavaPos');

  applyBrand(doc, false, 'Menyu');
  assert.equal(doc.title, 'Menyu');
  assert.equal(icon(), GUEST_HEAD.icon);
  assert.equal(manifestLink(), null);
});

test('who counts as staff', () => {
  assert.equal(isStaffSide({ user: { role: 'waiter' }, view: 'menu' }), true);
  assert.equal(isStaffSide({ user: null, view: 'login' }), true);
  assert.equal(isStaffSide({ user: null, view: 'menu', authLoading: true, hasSession: true }), true);
  assert.equal(isStaffSide({ user: null, view: 'menu', authLoading: true, hasSession: false }), false);
  assert.equal(isStaffSide({ user: null, view: 'menu', authLoading: false, hasSession: true }), false);
});
