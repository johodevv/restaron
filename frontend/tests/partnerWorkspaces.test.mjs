import test from 'node:test';
import assert from 'node:assert/strict';
import { createRequire } from 'node:module';
import { runInNewContext } from 'node:vm';
import { fileURLToPath } from 'node:url';
import { buildSync } from 'esbuild';
import React from 'react';
import { renderToStaticMarkup } from 'react-dom/server';

function render(path,props) {
  const code=buildSync({entryPoints:[fileURLToPath(new URL(path,import.meta.url))],bundle:true,platform:'node',format:'cjs',packages:'external',write:false,logLevel:'silent'}).outputFiles[0].text;
  const module={exports:{}};
  runInNewContext(code,{module,exports:module.exports,require:createRequire(import.meta.url),URLSearchParams});
  return renderToStaticMarkup(React.createElement(module.exports.default,props));
}

test('report workspace has report choice, immutable snapshots and three export actions',()=>{
  const html=render('../src/pages/admin/reports/ReportWorkspace.jsx',{restaurantId:1,canSave:true});
  for(const text of ['Hisobot turi','Saqlangan nusxa','Nusxani saqlash','CSV','XLSX','PDF','Oxirgi 24 soat','Bugun']) assert.ok(html.includes(text),text);
});

test('warehouse UI exposes opening, receipts, count, waste and versioned recipe inputs',()=>{
  const html=render('../src/pages/admin/inventory/InventoryWorkspace.jsx',{restaurantId:1});
  for(const text of ['Ombor va retseptlar','Boshlang‘ich qoldiq','Xarid kirimi','Chiqindi','Qoldiqni sanash','Yangi retsept versiyasi','Mahsulot yaratish']) assert.ok(html.includes(text),text);
});
