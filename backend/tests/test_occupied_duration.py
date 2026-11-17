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
    assert response.json()['is_occupied'] is False
    assert response.json()['status'] == 'available'


@pytest.mark.parametrize('direct_access', [True, False])
async def test_qr_scan_does_not_occupy_an_empty_table_or_cancel_reservation(env, monkeypatch, direct_access):
    from unittest.mock import AsyncMock
    from app.websockets.manager import manager

    rid, req, _ = env
    assert (await req('PATCH', f'/restaurants/{rid}/settings', {'direct_qr_access': direct_access})).status_code == 200
    signal = AsyncMock()
    monkeypatch.setattr(manager, 'broadcast_to_roles', signal)
    for state in ('available', 'reserved', 'maintenance'):
        async with AsyncSessionLocal() as db:
            table = await db.get(Table, rid)
            table.status = state
            table.is_unlocked = False
            await db.commit()
        scanned = await req('GET', f'/tables/scan/qr-{rid}', role=None)
        assert scanned.status_code == 200, scanned.text
        assert scanned.json()['is_unlocked'] is direct_access
        async with AsyncSessionLocal() as db:
            assert (await db.get(Table, rid)).status.value == state
        card = (await req('GET', f'/tables/{rid}')).json()
        assert card['status'] == state and not card['is_occupied']
        assert card['open_orders_count'] == 0 and card['occupied_since'] is None
    assert all(call.args[2]['type'] == 'table_guest_arrived' for call in signal.await_args_list)


async def test_qr_scan_keeps_a_real_open_account_occupied(env):
    rid, req, create = env
    order = await create()
    scanned = await req('GET', f'/tables/scan/qr-{rid}', role=None)
    assert scanned.status_code == 200
    card = (await req('GET', f'/tables/{rid}')).json()
    assert card['is_occupied'] and card['open_orders_count'] == 1
    assert card['active_order_id'] == order['id']
