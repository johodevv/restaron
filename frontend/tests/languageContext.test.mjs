import test from 'node:test';
import assert from 'node:assert/strict';
import { createRequire } from 'node:module';
import { fileURLToPath } from 'node:url';
import { runInNewContext } from 'node:vm';
import { buildSync } from 'esbuild';
import React from 'react';
import { renderToStaticMarkup } from 'react-dom/server';
import { languagePreferenceKey, readLanguagePreference } from '../src/utils/languagePreference.js';
import { tableDisplayName } from '../src/utils/tableDirectory.js';

const require = createRequire(import.meta.url);
const bundle = buildSync({
  entryPoints: [fileURLToPath(new URL('../src/context/LanguageContext.jsx', import.meta.url))],
  bundle: true, packages: 'external', platform: 'node', format: 'cjs', write: false,
}).outputFiles[0].text;

test('saved language controls labels and translated menu fields while retaining guest input', () => {
  for (const [lang, expected] of [
    ['uz', 'Saqlash|Stol #VIP-A|Somsa'],
    ['oz', 'Сақлаш|Стол #VIP-A|Сомса'],
    ['ru', 'Сохранить|Стол №VIP-A|Самса из тандыра'],
    ['en', 'Save|Table #VIP-A|Tandoor samsa'],
  ]) {
    const module = { exports: {} };
    runInNewContext(bundle, { module, exports: module.exports, require, localStorage: { getItem: () => lang } });
    const { LanguageProvider, useLanguage } = module.exports;
    function Example() {
      const { ui, getLocalizedName } = useLanguage();
      const name = getLocalizedName({ name: 'Somsa', name_ru: 'Самса из тандыра', name_en: 'Tandoor samsa' });
      return React.createElement('span', null, [ui('Saqlash'), ui('Stol #{0}', 'VIP-A'), name].join('|'));
    }
    assert.equal(renderToStaticMarkup(React.createElement(LanguageProvider, null, React.createElement(Example))), '<span>' + expected + '</span>');
  }
});

test('all translated templates retain each placeholder', () => {
  const placeholders = text => (text.match(/\{\d+\}/g) || []).sort();
  for (const [source, ru, en] of require('../src/utils/interfaceLabels.json')) {
    for (const translation of [ru, en]) {
      assert.ok(translation.trim(), source);
      assert.deepEqual(placeholders(translation), placeholders(source), source);
    }
  }
});

test('staff opens in Russian; each account keeps its own explicit choice on the device', () => {
  const values = new Map([['restaron_language', 'en']]);
  const storage = { getItem: key => values.get(key) ?? null };
  for (const role of ['admin', 'waiter', 'cashier', 'developer']) {
    const user = { id: 5, restaurant_id: 1, role };
    assert.equal(readLanguagePreference(storage, user), 'ru');
  }
  const admin = { id: 5, restaurant_id: 1, role: 'admin' };
  const waiter = { id: 6, restaurant_id: 1, role: 'waiter' };
  values.set(languagePreferenceKey(admin), 'uz');
  values.set(languagePreferenceKey(waiter), 'oz');
  assert.equal(readLanguagePreference(storage, admin), 'uz');
  assert.equal(readLanguagePreference(storage, waiter), 'oz');
  assert.equal(readLanguagePreference(storage, { ...admin, restaurant_id: 2 }), 'ru');
  assert.equal(readLanguagePreference(storage, null), 'en');
  values.set(languagePreferenceKey(admin), 'invalid');
  assert.equal(readLanguagePreference(storage, admin), 'ru');
  assert.equal(readLanguagePreference({ getItem: () => { throw new Error('blocked'); } }, admin), 'ru');
});

test('the staff provider renders Russian on first login and a saved language on reopening', () => {
  const user = { id: 9, restaurant_id: 1, role: 'waiter' };
  const values = new Map([['restaron_language', 'en']]);
  const module = { exports: {} };
  runInNewContext(bundle, { module, exports: module.exports, require, localStorage: { getItem: key => values.get(key) ?? null } });
  const { LanguageProvider, useLanguage } = module.exports;
  function Example() { return React.createElement('span', null, useLanguage().ui('Saqlash')); }
  const render = () => renderToStaticMarkup(React.createElement(LanguageProvider, { user }, React.createElement(Example)));
  assert.equal(render(), '<span>Сохранить</span>');
  values.set(languagePreferenceKey(user), 'uz');
  assert.equal(render(), '<span>Saqlash</span>');
});

test('Russian staff UI transliterates dishes to Uzbek Cyrillic without translating their names', () => {
  const user = { id: 12, restaurant_id: 1, role: 'admin' };
  const values = new Map();
  const module = { exports: {} };
  runInNewContext(bundle, { module, exports: module.exports, require, localStorage: { getItem: key => values.get(key) ?? null } });
  const { LanguageProvider, useLanguage } = module.exports;
  const dish = { name: 'Somsa', name_ru: 'Самса', name_en: 'Samsa' };
  function Example() {
    const { ui, getDishName, getLocalizedName } = useLanguage();
    return React.createElement('span', null, [ui('Saqlash'), getDishName(dish), getDishName('Qo‘y shashlik'), getDishName('Қўй шашлик'),
      getLocalizedName({ name: 'Taomlar', name_ru: 'Блюда' })].join('|'));
  }
  const render = account => renderToStaticMarkup(React.createElement(LanguageProvider, { user: account }, React.createElement(Example)));
  assert.equal(render(user), '<span>Сохранить|Сомса|Қўй шашлик|Қўй шашлик|Блюда</span>');
  assert.equal(render({ ...user, role: 'waiter' }), '<span>Сохранить|Сомса|Қўй шашлик|Қўй шашлик|Блюда</span>');
  values.set('restaron_language', 'ru');
  assert.match(render(null), /Сохранить\|Самса\|/); // Guest menu keeps actual Russian translations.
  values.set(languagePreferenceKey(user), 'uz');
  assert.match(render(user), /Saqlash\|Somsa\|Qo‘y shashlik\|/);
  values.set(languagePreferenceKey(user), 'en');
  assert.match(render(user), /Save\|Samsa\|/);
});

test('staff categories use their original name in Cyrillic while interface labels stay Russian', () => {
  const user = { id: 15, restaurant_id: 1, role: 'waiter' };
  const values = new Map();
  const module = { exports: {} };
  runInNewContext(bundle, { module, exports: module.exports, require, localStorage: { getItem: key => values.get(key) ?? null } });
  const { LanguageProvider, useLanguage } = module.exports;
  function Example() {
    const { ui, getCategoryName } = useLanguage();
    return React.createElement('span', null, [ui('Saqlash'),
      getCategoryName({ name: 'Asosiy taomlar', name_ru: 'Основные блюда', name_en: 'Main dishes' }),
      getCategoryName({ name: 'Non', name_ru: 'Хлеб' }),
      getCategoryName({ name: 'Choy', name_ru: 'Чай' }),
      getCategoryName({ name: 'Салатлар', name_ru: 'Салаты' })].join('|'));
  }
  const render = account => renderToStaticMarkup(React.createElement(LanguageProvider, { user: account }, React.createElement(Example)));
  assert.equal(render(user), '<span>Сохранить|Асосий таомлар|Нон|Чой|Салатлар</span>');
  assert.equal(render({ ...user, role: 'admin' }), '<span>Сохранить|Асосий таомлар|Нон|Чой|Салатлар</span>');
  values.set('restaron_language', 'ru');
  assert.equal(render(null), '<span>Сохранить|Основные блюда|Хлеб|Чай|Салаты</span>');
  values.set(languagePreferenceKey(user), 'uz');
  assert.match(render(user), /Saqlash\|Asosiy taomlar\|Non\|Choy/);
  values.set(languagePreferenceKey(user), 'en');
  assert.match(render(user), /Save\|Main dishes\|/);
});

test('staff table and zone names are transliterated without Russian name substitutions', () => {
  const module = { exports: {} };
  runInNewContext(bundle, { module, exports: module.exports, require, localStorage: { getItem: () => null } });
  const { LanguageProvider, useLanguage } = module.exports;
  function Example() {
    const { ui, getLocationName } = useLanguage();
    return React.createElement('span', null, [ui('Saqlash'),
      tableDisplayName({ room: 'xona', number: 1 }, ui, getLocationName),
      tableDisplayName({ room: 'Ko‘cha', number: 2 }, ui, getLocationName),
      tableDisplayName({ name: 'Oilaviy joy', number: 5 }, ui, getLocationName)].join('|'));
  }
  for (const role of ['admin', 'waiter']) {
    assert.equal(renderToStaticMarkup(React.createElement(LanguageProvider, { user: { id: 1, role } }, React.createElement(Example))), '<span>Сохранить|Хона 1|Кўча 2|Оилавий жой</span>');
  }
});
