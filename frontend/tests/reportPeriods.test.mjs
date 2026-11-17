import test from 'node:test';
import assert from 'node:assert/strict';
import { periodRange, customPeriod, periodQuery, comparisonRange, changePercent, reportNumber } from '../src/pages/admin/reports/periods.js';

test('comparisons preserve clock time, calendar months and unknown/zero baselines',()=>{
  const day=periodRange('today',new Date('2026-11-17T10:30:00Z'));
  assert.deepEqual(comparisonRange('today',day),{from:'2026-11-16T00:00:00+05:00',to:'2026-11-16T15:30:00+05:00'});
  const month=periodRange('this_month',new Date('2026-03-31T10:30:00Z'));
  assert.deepEqual(comparisonRange('this_month',month),{from:'2026-02-01T00:00:00+05:00',to:'2026-02-28T15:30:00+05:00'});
  const rolling=periodRange('3d',new Date('2026-11-17T10:30:00Z'));
  const before=comparisonRange('3d',rolling);
  assert.equal(before.to,rolling.from);
  assert.equal(Date.parse(before.to)-Date.parse(before.from),3*86400000);
  assert.equal(changePercent(200,100),100);assert.equal(changePercent(50,100),-50);
  assert.equal(changePercent(100,0),null);assert.equal(changePercent(null,1),null);
  assert.equal(reportNumber(null),'Qayd etilmagan');assert.ok(!reportNumber(0).includes('Qayd'));
});

test('rolling periods and calendars use Tashkent across device zones', () => {
  const old = process.env.TZ;
  try {
    for (const zone of ['UTC','America/Los_Angeles','Pacific/Kiritimati']) {
      process.env.TZ = zone;
      const now = new Date('2027-01-03T20:30:00Z');
      for (const [key, hours] of [['24h',24],['3d',72],['7d',168]]) {
        const r = periodRange(key, now);
        assert.equal(Date.parse(r.to)-Date.parse(r.from), hours*3600000);
      }
      assert.equal(periodRange('this_week',now).from,'2027-01-04T00:00:00+05:00');
      assert.equal(periodRange('today',now).from,'2027-01-04T00:00:00+05:00');
      assert.equal(periodRange('this_month',now).from,'2027-01-01T00:00:00+05:00');
      assert.deepEqual(periodRange('last_month',now),{from:'2026-12-01T00:00:00+05:00',to:'2027-01-01T00:00:00+05:00'});
      assert.equal(periodRange('last_month',new Date('2024-02-29T19:00:00Z')).to,'2024-03-01T00:00:00+05:00');
    }
  } finally { if(old === undefined) delete process.env.TZ; else process.env.TZ=old; }
});
test('custom time is explicit, validated and identical for page and export', () => {
  const range = customPeriod('2026-11-16T00:00','2026-11-16T01:00');
  assert.equal(range.from,'2026-11-16T00:00:00+05:00');
  for (const values of [['',''],['2026-02-30T00:00','2026-03-01T00:00'],['2026-11-16T01:00','2026-11-16T00:00']]) assert.throws(()=>customPeriod(...values));
  assert.throws(()=>periodRange('bad'));
  const values={restaurantId:1,range,search:'stol',waiterSearch:'Ali',beforeId:8};
  const page=new URLSearchParams(periodQuery(values));
  const exp=new URLSearchParams(periodQuery(values,true));
  assert.equal(page.get('from_at'),exp.get('from_at'));
  assert.equal(page.get('to_at'),exp.get('to_at'));
  assert.equal(page.get('before_id'),'8');
  assert.equal(exp.has('before_id'),false);
  assert.throws(()=>customPeriod('2024-01-01T00:00','2026-01-01T00:00'));
  assert.throws(()=>customPeriod('2026-11-16T00:00','2026-11-16T00:00'));
  assert.equal(new URLSearchParams(periodQuery({restaurantId:1,range})).has('before_id'),false);
});
