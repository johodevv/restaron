from datetime import datetime,timedelta,timezone
import pytest
from test_audit_regressions import env
from app.core.database import AsyncSessionLocal
from app.models import Order,Table

pytestmark=pytest.mark.anyio


async def test_duration_origin_is_open_account_not_table_update_or_closed_history(env):
    rid,req,create=env
    order=await create()
    started=datetime.now(timezone.utc)-timedelta(minutes=85)
    async with AsyncSessionLocal() as db:
        current=await db.get(Order,order['id']);current.created_at=started
        table=await db.get(Table,rid);table.updated_at=datetime.now(timezone.utc)
        await db.commit()
    response=await req('GET',f'/tables/?restaurant_id={rid}')
    assert response.status_code==200
    table=next(item for item in response.json() if item['id']==rid)
    assert datetime.fromisoformat(table['occupied_since'].replace('Z','+00:00'))==started
    # A payment/cancellation must stop the timer for the next guest.
    async with AsyncSessionLocal() as db:
        current=await db.get(Order,order['id']);current.status='cancelled'
        await db.commit()
    table=(await req('GET',f'/tables/{rid}')).json()
    assert table['occupied_since'] is None


async def test_manual_busy_without_account_has_no_invented_start_time(env):
    rid,req,_=env
    async with AsyncSessionLocal() as db:
        table=await db.get(Table,rid);table.status='occupied';await db.commit()
    response=await req('GET',f'/tables/{rid}')
    assert response.status_code==200
    assert response.json()['occupied_since'] is None
