"""Real API transactions for fast table entry and durable admin cancellation notices."""
import pytest
from unittest.mock import AsyncMock
from sqlalchemy import select, func
from test_audit_regressions import env
from test_waiter_workflow import second_waiter
from app.core.database import AsyncSessionLocal
from app.models import Order, OrderItem, User, PrintJob
from app.models.audit_log import AuditLog
from app.websockets.manager import manager

pytestmark=pytest.mark.anyio


async def test_open_empty_table_is_only_a_claim_and_release_names_are_correct(env, second_waiter):
    rid,req,_=env
    response=await req('POST',f'/tables/{rid}/open',role='waiter')
    assert response.status_code==200,response.text
    snapshot=response.json()
    assert snapshot['orders']==[] and snapshot['table']['open_orders_count']==0
    assert snapshot['table']['assignment_expires_at']
    # The claim names who is seating guests; it never closes the table to another waiter.
    shared=await second_waiter('POST',f'/tables/{rid}/open')
    assert shared.status_code==200,shared.text
    assert shared.json()['table']['assigned_waiter_id']==rid+1 and shared.json()['orders']==[]
    released=await req('POST',f'/tables/{rid}/release-claim',role='waiter')
    assert released.json()['assigned_waiter_id'] is None
    assert (await second_waiter('POST',f'/tables/{rid}/open')).status_code==200
    async with AsyncSessionLocal() as db:
        assert await db.scalar(select(func.count(Order.id)).where(Order.restaurant_id==rid))==0


@pytest.mark.parametrize('creator',['waiter','admin','cashier'])
async def test_single_open_request_preserves_original_items_and_ownership(env,second_waiter,creator):
    rid,req,_=env
    created=await req('POST','/orders/waiter-create',{'restaurant_id':rid,'table_id':rid,'items':[{'menu_item_id':rid,'quantity':2}]},role=creator)
    assert created.status_code==201,created.text
    original=created.json()
    opened=await req('POST',f'/tables/{rid}/open',role='waiter')
    assert opened.status_code==200,opened.text
    order=opened.json()['orders'][0]
    assert order['id']==original['id'] and order['items']==original['items']
    assert order['waiter_id']==rid+1
    # Another waiter opens the occupied table to add dishes; the account stays with its waiter.
    helper=await second_waiter('POST',f'/tables/{rid}/open')
    assert helper.status_code==200,helper.text
    assert helper.json()['table']['assigned_waiter_id']==rid+1 and helper.json()['orders'][0]['waiter_id']==rid+1


@pytest.mark.parametrize('operation',['delete','delta_delete','delta','quantity'])
async def test_sent_cancellation_is_durable_and_notifies_admin_after_commit(env,monkeypatch,operation):
    rid,req,create=env
    order=await create([{'menu_item_id':rid,'quantity':2}]);oid=order['id'];iid=order['items'][0]['id']
    assert (await req('POST',f'/orders/{oid}/send-to-kitchen',{},'waiter')).status_code==200
    events=[]
    async def notify(restaurant,role,event):
        # A separate reader must see the committed cancellation before live delivery.
        async with AsyncSessionLocal() as db:
            assert await db.get(AuditLog,event['audit_id']) is not None
        events.append((restaurant,role,event))
    monkeypatch.setattr(manager,'broadcast_to_role',notify)
    path=f'/orders/{oid}/items/{iid}'
    if operation=='delete':response=await req('DELETE',path,role='waiter')
    else:response=await req('PATCH',path+('/quantity' if operation=='quantity' else '/delta'),
        {'quantity':1,'expected_version':(await req('GET',f'/orders/{oid}')).json()['version']} if operation=='quantity' else {'delta':-2 if operation=='delta_delete' else -1},'waiter',key='cancel-once')
    assert response.status_code==200,response.text
    assert len(events)==1 and events[0][:2]==(rid,'admin')
    event=events[0][2]
    assert event['waiter_name']=='Audit waiter' and event['dish_name']=='Osh'
    assert event['cancelled_qty']==(2 if operation in ('delete','delta_delete') else 1)
    history=await req('GET',f'/audit-logs/kitchen-cancellations?restaurant_id={rid}')
    assert history.status_code==200 and history.json()[0]['id']==event['audit_id']
    assert (await req('GET',f'/audit-logs/kitchen-cancellations?restaurant_id={rid}',role='waiter')).status_code==403
    if operation!='delete':
        replay=await req('PATCH',path+('/quantity' if operation=='quantity' else '/delta'),
            {'quantity':1,'expected_version':order['version']} if operation=='quantity' else {'delta':-2 if operation=='delta_delete' else -1},'waiter',key='cancel-once')
        if operation!='quantity':
            assert replay.status_code==200
            assert len(events)==1


async def test_unsent_delete_has_no_kitchen_alert(env,monkeypatch):
    _,req,create=env;order=await create()
    notify=AsyncMock();monkeypatch.setattr(manager,'broadcast_to_role',notify)
    response=await req('DELETE',f"/orders/{order['id']}/items/{order['items'][0]['id']}",role='waiter')
    assert response.status_code==200
    notify.assert_not_awaited()


async def test_failed_cancellation_history_rolls_back_items_and_print_jobs(env,monkeypatch):
    import app.core.kitchen_cancellations as cancellation
    rid,req,create=env;order=await create()
    await req('POST',f"/orders/{order['id']}/send-to-kitchen",{},'waiter')
    before=(await req('GET',f"/orders/{order['id']}")).json()
    async with AsyncSessionLocal() as db:
        jobs=await db.scalar(select(func.count(PrintJob.id)).where(PrintJob.order_id==order['id']))
    monkeypatch.setattr(cancellation,'log_audit_event',AsyncMock(return_value=None))
    response=await req('DELETE',f"/orders/{order['id']}/items/{order['items'][0]['id']}",role='waiter')
    assert response.status_code==503
    assert (await req('GET',f"/orders/{order['id']}")).json()==before
    async with AsyncSessionLocal() as db:
        assert await db.scalar(select(func.count(PrintJob.id)).where(PrintJob.order_id==order['id']))==jobs


async def test_active_staff_filter_keeps_history_but_excludes_dismissed_accounts(env):
    rid,req,create=env;order=await create()
    assert (await req('DELETE',f'/users/{rid+1}')).status_code==200
    staff=(await req('GET',f'/users/?restaurant_id={rid}&is_active=true')).json()
    assert all(user['is_active'] for user in staff) and not any(user['id']==rid+1 for user in staff)
    async with AsyncSessionLocal() as db:
        assert await db.get(User,rid+1) is not None
        assert (await db.get(Order,order['id'])).waiter_id==rid+1


async def test_admin_offline_does_not_lose_cancellation_history(env,monkeypatch):
    rid,req,create=env;order=await create()
    await req('POST',f"/orders/{order['id']}/send-to-kitchen",{},'waiter')
    monkeypatch.setattr(manager,'broadcast_to_role',AsyncMock(side_effect=RuntimeError('offline')))
    response=await req('DELETE',f"/orders/{order['id']}/items/{order['items'][0]['id']}",role='waiter')
    assert response.status_code==200,response.text
    history=await req('GET',f'/audit-logs/kitchen-cancellations?restaurant_id={rid}')
    assert len(history.json())==1


async def test_cancellation_history_is_admin_only_and_tenant_scoped(env):
    rid,req,_=env
    path=f'/audit-logs/kitchen-cancellations?restaurant_id={rid}'
    for role in ('waiter','chef','cashier'):
        assert (await req('GET',path,role=role)).status_code==403
    assert (await req('GET',f'/audit-logs/kitchen-cancellations?restaurant_id={rid+1}')).status_code==404
    assert (await req('GET',path+'&limit=10000')).status_code==422
