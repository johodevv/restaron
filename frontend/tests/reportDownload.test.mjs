import test from 'node:test';
import assert from 'node:assert/strict';
import { downloadReport } from '../src/pages/admin/reports/downloadReport.js';

function setup(t, fetcher) {
  const original=Object.fromEntries(['fetch','localStorage','window','document','URL'].map(key=>[key,globalThis[key]]));
  let token='old';
  const actions=[];
  globalThis.localStorage={getItem:()=>token,removeItem:()=>{token=null;}};
  globalThis.window={dispatchEvent:()=>actions.push('unauthorized')};
  globalThis.fetch=fetcher;
  globalThis.document={body:{appendChild:()=>{}},createElement:()=>({click:()=>actions.push('download'),remove(){}})};
  globalThis.URL={createObjectURL:()=> 'blob:test',revokeObjectURL:()=>{}};
  t.after(()=>Object.assign(globalThis,original));
  return {actions,setToken:value=>{token=value;},getToken:()=>token};
}

test('binary report downloads retain authorization and do not put token in URL',async t=>{
  const state=setup(t,async(url,options)=>{
    assert.equal(options.headers.Authorization,'Bearer old');
    assert.ok(!url.includes('old'));
    return new Response(new Uint8Array([80,75]),{headers:{'content-type':'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'}});
  });
  await downloadReport('/stats/reports/dishes/export?format=xlsx','report.xlsx');
  assert.deepEqual(state.actions,['download']);
});

test('a delayed download 401 cannot clear a newer login',async t=>{
  let state;
  state=setup(t,async()=>{
    state.setToken('new');
    return new Response(JSON.stringify({detail:'Expired'}),{status:401});
  });
  await assert.rejects(downloadReport('/stats/report-snapshots/1/export','x.pdf'),/Expired/);
  assert.equal(state.getToken(),'new');
  assert.deepEqual(state.actions,[]);
});

test('HTML fallback and API detail errors never become report files',async t=>{
  const state=setup(t,async()=>new Response('<html>SPA</html>',{headers:{'content-type':'text/html'}}));
  await assert.rejects(downloadReport('/stats/reports/dishes/export','x.pdf'),/sayt sahifasi/);
  assert.deepEqual(state.actions,[]);
});
