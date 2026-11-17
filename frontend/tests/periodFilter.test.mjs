import test from 'node:test';
import assert from 'node:assert/strict';
import { createRequire } from 'node:module';
import { runInNewContext } from 'node:vm';
import { fileURLToPath } from 'node:url';
import { buildSync } from 'esbuild';
import React from 'react';
import { renderToStaticMarkup } from 'react-dom/server';

test('period filter exposes labelled local times and all requested choices', () => {
  const code = buildSync({entryPoints:[fileURLToPath(new URL('../src/pages/admin/reports/PeriodFilter.jsx',import.meta.url))],bundle:true,platform:'node',format:'cjs',packages:'external',write:false}).outputFiles[0].text;
  const module={exports:{}};
  runInNewContext(code,{module,exports:module.exports,require:createRequire(import.meta.url)});
  const html=renderToStaticMarkup(React.createElement(module.exports.default,{range:{from:'2026-11-15T00:00:00+05:00',to:'2026-11-16T00:00:00+05:00'},onChange:()=>{}}));
  for(const text of ['Oxirgi 24 soat','Oxirgi 3 kun','Oxirgi 7 kun','Shu hafta','Shu oy','O‘tgan oy','Asia/Tashkent','Boshlanish','Tugash','Davrni qo‘llash']) assert.ok(html.includes(text),text);
  assert.equal((html.match(/type="datetime-local"/g)||[]).length,2);
  assert.ok(html.includes('value="2026-11-15T00:00:00"'));
  assert.equal((html.match(/aria-pressed="true"/g)||[]).length,1);
});
