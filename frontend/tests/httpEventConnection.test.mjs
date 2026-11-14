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

test('resume bypasses HTTP retry backoff and ignores the retired stream completion',async()=>{
  const jobs=new Map(),states=[],streams=[],requests=[];
  let next=0,time=0;
  const later=(fn,ms)=>{const id=++next;jobs.set(id,{fn,ms});return id;};
  const cancelLater=id=>jobs.delete(id);
  const connection=openHttpEventConnection({url:'https://local/events/1',token:'test',later,cancelLater,now:()=>time,
    onState:v=>states.push(v),onMessage:()=>{},onDenied:()=>assert.fail('unexpected denial'),
    fetcher:async(url,{signal})=>{
      requests.push(signal);
      return {ok:true,status:200,body:new ReadableStream({start(controller){
        streams.push(controller);
        signal.addEventListener('abort',()=>controller.error(new Error('aborted')),{once:true});
      }})};
    }});
  await tick();
  const bytes=new TextEncoder().encode('data: {"type":"connection_established"}\n\n');
  streams[0].enqueue(bytes);await tick();
  assert.equal(typeof connection.resume,'function');
  connection.resume();connection.resume();
  await tick();
  assert.equal(requests.length,2,'lifecycle burst must start just one replacement');
  assert.equal(requests[0].aborted,true);
  assert.equal(requests[1].aborted,false,'retired reader must not abort the new controller');
  streams[1].enqueue(bytes);await tick();
  assert.equal(states.at(-1),true);
  streams[1].error(new Error('network lost'));await tick();
  assert.ok([...jobs.values()].some(job=>job.ms===1000));
  time+=1000;connection.resume();await tick();
  assert.equal(requests.length,3,'online must bypass the pending retry timer');
  assert.ok(![...jobs.values()].some(job=>job.ms===1000),'old backoff timer must be cancelled');
  streams[2].enqueue(bytes);await tick();
  assert.equal(states.at(-1),true);
  connection.dispose();await tick();
  assert.equal(jobs.size,0);
  time+=1000;connection.resume();await tick();
  assert.equal(requests.length,3,'disposed sessions must not restart');
});

test('late denied handshake cannot deny a replacement session, but the active denial stops retries',async()=>{
  const jobs=new Map(),requests=[],denied=[],states=[];
  let next=0,time=0;
  const later=(fn,ms)=>{const id=++next;jobs.set(id,{fn,ms});return id;};
  const connection=openHttpEventConnection({url:'https://local/events/1',token:'test',later,
    cancelLater:id=>jobs.delete(id),now:()=>time,onState:v=>states.push(v),onMessage:()=>{},
    onDenied:v=>denied.push(v),fetcher:()=>new Promise(resolve=>requests.push(resolve))});
  connection.resume();
  assert.equal(requests.length,2);
  requests[0]({status:401});await tick();
  assert.deepEqual(denied,[]);
  assert.ok([...jobs.values()].some(job=>job.ms===12000),'replacement handshake deadline remains armed');
  requests[1]({status:403});await tick();
  assert.deepEqual(denied,[4403]);
  assert.equal(jobs.size,0);
  time+=2000;connection.resume();await tick();
  assert.equal(requests.length,2,'denied connection cannot be resumed');
  connection.dispose();
});

test('offline pauses the HTTP stream and rapid online recovery does not wait for retry cooldown',async()=>{
  const timers=new Map(),states=[],signals=[];let next=0,time=0;
  const connection=openHttpEventConnection({url:'https://local/events/1',token:'test',now:()=>time,
    later:(fn,ms)=>{const id=++next;timers.set(id,{fn,ms});return id;},cancelLater:id=>timers.delete(id),
    onState:v=>states.push(v),onMessage:()=>{},onDenied:()=>assert.fail('unexpected denial'),
    fetcher:async(url,{signal})=>{
      signals.push(signal);
      return {ok:true,status:200,body:new ReadableStream({start(controller){
        controller.enqueue(new TextEncoder().encode('data: {"type":"connection_established"}\n\n'));
        signal.addEventListener('abort',()=>controller.error(new Error('aborted')),{once:true});
      }})};
    }});
  await tick();assert.equal(states.at(-1),true);
  connection.pause();connection.pause();await tick();
  assert.equal(states.at(-1),false);assert.equal(signals[0].aborted,true);assert.equal(timers.size,0);
  connection.resume();await tick();assert.equal(signals.length,2);assert.equal(states.at(-1),true);
  time+=50;connection.pause();connection.resume();await tick();
  assert.equal(signals.length,3,'real network recovery must bypass resume burst throttle');
  assert.equal(states.at(-1),true);
  connection.dispose();await tick();assert.equal(timers.size,0);
});

test('manual retry bypasses a recent automatic resume but repeated manual clicks are throttled',async()=>{
  let requests=0;const jobs=new Map();let next=0;
  const connection=openHttpEventConnection({url:'https://local/events/1',token:'test',now:()=>100,
    later:(fn,ms)=>{const id=++next;jobs.set(id,{fn,ms});return id;},cancelLater:id=>jobs.delete(id),
    onState:()=>{},onMessage:()=>{},onDenied:()=>assert.fail('unexpected denial'),
    fetcher:async()=>{requests++;throw new Error('synthetic network failure');}});
  await tick();connection.resume();await tick();assert.equal(requests,2);
  assert.equal(typeof connection.retryNow,'function');
  connection.retryNow();connection.retryNow();await tick();
  assert.equal(requests,3);
  connection.dispose();assert.equal(jobs.size,0);
});
