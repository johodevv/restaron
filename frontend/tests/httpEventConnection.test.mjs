import test from 'node:test';
import assert from 'node:assert/strict';
import { openHttpEventConnection } from '../src/utils/httpEventConnection.js';
const tick=()=>new Promise(resolve=>setImmediate(resolve));

test('split HTTP event chunks authenticate by header, filter heartbeats and deliver business messages',async()=>{
  const states=[],messages=[];let push,headers;
  const stream=new ReadableStream({start(controller){push=controller;}});
  const connection=openHttpEventConnection({url:'https://local/events/1',token:'private',onState:v=>states.push(v),
    onMessage:v=>messages.push(v),onDenied:()=>assert.fail('unexpected denial'),fetcher:async(url,options)=>{
      assert.ok(!url.includes('private'));headers=options.headers;return {ok:true,status:200,body:stream};}});
  const encoder=new TextEncoder();
  push.enqueue(encoder.encode(': keepalive\n\ndata: {"type":"connection_'));
  push.enqueue(encoder.encode('established"}\n\ndata: {"type":"ping"}\n\ndata: {"type":"order_updated","id":7}\n\n'));
  await tick();assert.equal(headers.Authorization,'Bearer private');assert.deepEqual(states,[true]);
  assert.deepEqual(messages.map(v=>v.type),['connection_established','order_updated']);
  connection.dispose();push.close();await tick();assert.deepEqual(states,[true]);
});

test('HTTP authentication failure stops retries and reports denial',async()=>{
  const denied=[],states=[];
  const connection=openHttpEventConnection({url:'https://local/events/1',token:'test',onState:v=>states.push(v),onMessage:()=>{},
    onDenied:v=>denied.push(v),fetcher:async()=>({status:401}),later:()=>1,cancelLater:()=>{}});
  await tick();assert.deepEqual(denied,[4401]);assert.deepEqual(states,[]);connection.dispose();
});

test('stalled HTTP handshake times out despite comments, reconnects, and detects a silent stream',async()=>{
  const jobs=new Map(),states=[],streams=[];
  let next=0,requests=0;
  const later=(fn,ms)=>{const id=++next;jobs.set(id,{fn,ms});return id;};
  const cancelLater=id=>jobs.delete(id);
  const fire=async ms=>{
    const entry=[...jobs].find(([,job])=>job.ms===ms);
    assert.ok(entry,`missing ${ms}ms timer`);
    jobs.delete(entry[0]);entry[1].fn();await tick();
  };
  const connection=openHttpEventConnection({url:'https://local/events/1',token:'test',later,cancelLater,
    onState:v=>states.push(v),onMessage:()=>{},onDenied:()=>assert.fail('unexpected denial'),
    fetcher:async(url,{signal})=>{
      requests++;
      const body=new ReadableStream({start(controller){
        streams.push(controller);
        signal.addEventListener('abort',()=>controller.error(new Error('aborted')),{once:true});
      }});
      return {ok:true,status:200,body};
    }});
  await tick();
  const encoder=new TextEncoder();
  streams[0].enqueue(encoder.encode(': initial proxy padding\n\n'));
  await tick();await fire(12000);
  assert.deepEqual(states,[false]);
  await fire(1000);assert.equal(requests,2);
  streams[1].enqueue(encoder.encode('data: {"type":"connection_established"}\n\n'));
  await tick();assert.deepEqual(states,[false,true]);
  await fire(45000);assert.deepEqual(states,[false,true,false]);
  await fire(1000);assert.equal(requests,3);
  connection.dispose();await tick();assert.equal(jobs.size,0);
});
