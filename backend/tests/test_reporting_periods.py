from datetime import datetime, timedelta, timezone
from urllib.parse import urlencode
import pytest
from app.services.reporting_periods import report_period
from app.core.database import AsyncSessionLocal
from app.models import Order
from test_audit_regressions import env

NOW = datetime(2027, 1, 3, 20, 30, tzinfo=timezone.utc)  # Monday 01:30 Tashkent

@pytest.mark.parametrize('preset,start', [
    ('today', datetime(2027,1,3,19,tzinfo=timezone.utc)),
    ('24h', NOW-timedelta(days=1)), ('3d', NOW-timedelta(days=3)),
    ('7d', NOW-timedelta(days=7)),
    ('this_week', datetime(2027,1,3,19,tzinfo=timezone.utc)),
    ('this_month', datetime(2026,12,31,19,tzinfo=timezone.utc)),
    ('last_month', datetime(2026,11,30,19,tzinfo=timezone.utc)),
])
def test_presets(preset, start):
    begin, end = report_period(preset=preset, now=NOW)
    assert begin == start.replace(tzinfo=None)
    assert end == (datetime(2026,12,31,19) if preset == 'last_month' else NOW.replace(tzinfo=None))

def test_leap_month_and_offset_equivalence():
    assert report_period('last_month', now=datetime(2024,3,1,tzinfo=timezone.utc)) == (datetime(2024,1,31,19), datetime(2024,2,29,19))
    assert report_period(from_at='2026-11-16T00:00:00+05:00', to_at='2026-11-16T01:00:00+05:00') == (datetime(2026,11,15,19), datetime(2026,11,15,20))

@pytest.mark.parametrize('preset', ['today','this_week','this_month'])
def test_calendar_period_can_be_empty_at_exact_opening_midnight(preset):
    midnight = datetime(2027,1,31,19,tzinfo=timezone.utc)  # Monday Feb 1
    assert report_period(preset, now=midnight) == (midnight.replace(tzinfo=None),)*2

@pytest.mark.parametrize('kwargs', [
    {}, {'preset':'bad'}, {'preset':'24h','from_at':'x'},
    {'from_at':'2026-11-16T00:00','to_at':'2026-11-17T00:00Z'},
    {'from_at':'2026-02-30T00:00Z','to_at':'2026-03-01T00:00Z'},
    {'from_at':'2026-11-16T00:00Z'},
    {'from_at':'2026-11-16T00:00Z','to_at':'2026-11-16T00:00Z'},
    {'from_at':'2026-11-17T00:00Z','to_at':'2026-11-16T00:00Z'},
    {'from_at':'2024-01-01T00:00Z','to_at':'2026-01-01T00:00Z'},
])
def test_invalid_ranges_have_detail(kwargs):
    from fastapi import HTTPException
    with pytest.raises(HTTPException) as error:
        report_period(**kwargs)
    assert error.value.status_code == 400
    assert isinstance(error.value.detail, str)

@pytest.mark.anyio
async def test_half_open_range_export_scope_and_missing_history(env):
    rid, req, _ = env
    start = datetime(2026,11,15,19,tzinfo=timezone.utc)
    async with AsyncSessionLocal() as db:
        for i, closed in enumerate([start-timedelta(microseconds=1), start, start+timedelta(hours=1)-timedelta(microseconds=1), start+timedelta(hours=1), None]):
            db.add(Order(restaurant_id=rid, waiter_id=rid+1, order_number=f'PERIOD-{rid}-{i}', is_paid=True, status='paid', total=100, cash_amount=100, created_at=start, closed_at=closed))
        db.add(Order(restaurant_id=rid+1, order_number=f'FOREIGN-{rid}', is_paid=True, status='paid', total=999, cash_amount=999, closed_at=start))
        await db.commit()
    query = urlencode({'restaurant_id':rid+1,'from_at':start.isoformat(),'to_at':(start+timedelta(hours=1)).isoformat(),'limit':1})
    response = await req('GET', '/stats/payments-period-report?'+query)
    assert response.status_code == 200, response.text
    data = response.json()
    assert data['orders_count'] == 2
    assert data['total_revenue'] == 200
    assert len(data['rows']) == 1
    assert data['period']['missing_closed_at_count'] == 1
    following = (await req('GET','/stats/payments-period-report?'+query+'&before_id='+str(data['next_cursor']))).json()
    assert following['rows'][0]['order_id'] != data['rows'][0]['order_id']
    exported = await req('GET','/stats/payments-period-export?'+query)
    assert exported.status_code == 200
    assert 'PERIOD-'+str(rid)+'-1' in exported.text and 'PERIOD-'+str(rid)+'-2' in exported.text
    assert f'PERIOD-{rid}-4' not in exported.text and 'FOREIGN' not in exported.text
    for suffix, role, code in [('',None,401),('', 'chef',403),('&preset=24h','admin',400)]:
        bad = await req('GET','/stats/payments-period-report?'+query+suffix, role=role)
        assert bad.status_code == code
        assert 'detail' in bad.json()
