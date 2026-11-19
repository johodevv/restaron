import test from 'node:test';
import assert from 'node:assert/strict';
import { createRequire } from 'node:module';
import { fileURLToPath } from 'node:url';
import { runInNewContext } from 'node:vm';
import { buildSync } from 'esbuild';
import React from 'react';
import { renderToStaticMarkup } from 'react-dom/server';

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
