from datetime import datetime, timezone, timedelta
import pytest
from test_audit_regressions import env
from app.core.database import AsyncSessionLocal
from app.models import Order

pytestmark=pytest.mark.anyio


async def test_old_open_account_is_found_behind_over_100_closed_accounts(env):
    rid,req,_=env
    now=datetime.now(timezone.utc)
    async with AsyncSessionLocal() as db:
        for i in range(120):
            db.add(Order(restaurant_id=rid,order_number=f'PAGE-{i}',order_type='delivery',
                customer_name='100% client' if i==0 else 'other',is_paid=i!=0,
                status='pending' if i==0 else 'paid',created_at=now-timedelta(minutes=200-i)))
        await db.commit()
    active=await req('GET',f'/orders/?restaurant_id={rid}&order_type=delivery&active_only=true&limit=51')
    assert [o['order_number'] for o in active.json()]==['PAGE-0']
    search=await req('GET',f'/orders/?restaurant_id={rid}&order_type=delivery&search=100%25')
    assert [o['order_number'] for o in search.json()]==['PAGE-0']
    pages=[]
    for offset in (0,50,100):
        response=await req('GET',f'/orders/?restaurant_id={rid}&order_type=delivery&limit=50&offset={offset}')
        pages.extend(o['id'] for o in response.json())
    assert len(pages)==len(set(pages))==120
