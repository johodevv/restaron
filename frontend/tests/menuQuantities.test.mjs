import test from 'node:test';
import assert from 'node:assert/strict';
import { menuQuantity, unsentLineCount } from '../src/utils/menuQuantities.js';
import { tablePickerDirectory, tableWaiterId } from '../src/utils/tableDirectory.js';
import { createPosMutationQueue, projectPosOrder } from '../src/utils/posMutationQueue.js';

test('menu quantity includes sent portions but decrements only the latest unsent ordinary line', () => {
  const items = [
    {id:1,menu_item_id:7,quantity:2,sent_quantity:2},
    {id:2,menu_item_id:7,quantity:1,sent_quantity:0,portion_size:'katta'},
    {id:3,menu_item_id:8,quantity:4,sent_quantity:1},
  ];
  assert.deepEqual(menuQuantity(items,7),{total:3,sent:2,fresh:1,decrement:items[1]});
  assert.equal(unsentLineCount(items),2);
  assert.equal(menuQuantity([items[0]],7).decrement,null);
});

test('three half portions are three pending lines, and sending a line removes only its badge count', () => {
  const items = Array.from({ length: 3 }, () => ({ quantity: 0.5 }));
  assert.equal(unsentLineCount(items), 3);
  items[0].sent_quantity = 0.5;
  items[1].sent_quantity = 0.25;
  items[2].sent_to_kitchen = true;
  assert.equal(unsentLineCount(items), 1);
  items[1].sent_quantity = 0.5;
  assert.equal(unsentLineCount(items), 0);
});

test('weighted and legacy sent rows keep their protections and do not disappear from totals', () => {
  const items = [{id:1,menu_item_id:7,quantity:2,sent_to_kitchen:true},
    {id:2,menu_item_id:7,quantity:1,is_weighted:true}];
  assert.deepEqual(menuQuantity(items,7),{total:3,sent:2,fresh:1,decrement:null});
});

test('mine and empty filters span areas, exclude reservations and respect expiring claims', () => {
  const tables = [
    {id:1,number:1,room:'Zal',status:'occupied',assigned_waiter_id:5},
    {id:2,number:2,room:'VIP',status:'available'},
    {id:3,number:3,room:'VIP',status:'reserved'},
    {id:4,number:4,room:'Zal',status:'available',assigned_waiter_id:6,assignment_expires_at:'2026-11-01T10:00:00Z'},
    {id:5,number:5,room:'VIP',status:'available',is_occupied:true,assigned_waiter_id:6},
  ];
  const options={userId:5,now:Date.parse('2026-11-01T10:01:00Z')};
  assert.deepEqual(tablePickerDirectory(tables,'Zal',false,{...options,scope:'mine'}).matches.map(t=>t.id),[1]);
  assert.deepEqual(tablePickerDirectory(tables,'Zal',false,{...options,scope:'available'}).matches.map(t=>t.id),[2,4]);
  assert.equal(tableWaiterId(tables[3],options.now),null);
});

test('mixing cart and menu minus taps retains the server protection on the menu operation', async () => {
  let release;
  const gate = new Promise(resolve => { release=resolve; });
  const executed=[];
  const base={id:1,items:[{id:10,menu_item_id:7,quantity:5,sent_quantity:2,unit_price:1000,total_price:5000}]};
  const queue=createPosMutationQueue({onChange(){},execute:async(intent,order)=>{
    executed.push({...intent}); await gate; return projectPosOrder(order,[intent]);
  }});
  queue.enqueue('table:1',base,{kind:'add',menu:{id:7,name:'Somsa',price:1000},quantity:1},'add');
  await new Promise(resolve=>setImmediate(resolve));
  queue.enqueue('table:1',base,{kind:'delta',itemId:10,menuId:7,delta:-1,unsentOnly:false},'cart-minus');
  const idle=queue.enqueue('table:1',base,{kind:'delta',itemId:10,menuId:7,delta:-1,unsentOnly:true},'menu-minus');
  release(); await idle;
  assert.equal(executed.length,3);
  assert.deepEqual(executed.slice(1).map(intent=>[intent.delta,intent.unsentOnly]),[[-1,false],[-1,true]]);
});
