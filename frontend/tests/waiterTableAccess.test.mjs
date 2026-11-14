import test from 'node:test';
import assert from 'node:assert/strict';
import { tablePickerDirectory, tableAccessWarning, assignmentDisplacesWaiter } from '../src/utils/tableDirectory.js';

test('visiting an empty table never counts as a personal order, including live claim updates', () => {
  const tables=[
    {id:1,number:1,status:'available',assigned_waiter_id:5,assignment_expires_at:'2099-01-01T00:00:00Z',open_orders_count:0},
    {id:2,number:2,status:'occupied',assigned_waiter_id:5,open_orders_count:1,active_order_id:12},
    {id:3,number:3,status:'available',assigned_waiter_id:5,open_orders_count:0},
  ];
  const directory=tablePickerDirectory(tables,'',false,{scope:'mine',userId:5});
  assert.equal(directory.mineCount,1);
  assert.deepEqual(directory.matches.map(table=>table.id),[2]);
});

test('release and own renewals never mean reassignment; another named waiter is blocked', () => {
  assert.equal(assignmentDisplacesWaiter({table_id:1,assigned_waiter_id:null},5,1,false),false);
  assert.equal(assignmentDisplacesWaiter({table_id:1,assigned_waiter_id:5},5,1,false),false);
  const other={table_id:1,assigned_waiter_id:6,assigned_waiter_name:'Javlon'};
  assert.equal(assignmentDisplacesWaiter(other,5,1,false),true);
  assert.equal(assignmentDisplacesWaiter(other,5,1,true),false);
  assert.equal(assignmentDisplacesWaiter(other,5,2,false),false);
  assert.match(tableAccessWarning(other,5),/kira olmaysiz.*Javlon/);
  assert.equal(tableAccessWarning(other,6),null);
});
