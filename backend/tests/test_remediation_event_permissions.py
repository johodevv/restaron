import asyncio
import json
from unittest.mock import AsyncMock

import pytest
from sqlalchemy import select
from test_audit_regressions import env
from app.core.database import AsyncSessionLocal
from app.models import User
from app.models.notification import Notification, NotificationTarget, NotificationType
from app.websockets.manager import manager, ConnectionManager
from app.routers.ws import HttpEventSocket

pytestmark = pytest.mark.anyio


async def test_full_order_events_are_private_in_both_transports(env):
    rid, req, create = env
    async with AsyncSessionLocal() as db:
        db.add(User(id=rid+8, restaurant_id=rid, username=f'other-{rid}',
            full_name='Other waiter', hashed_password='unused', role='waiter',
            is_active=True, is_approved=True))
        await db.commit()
    sockets = {}
    try:
        for label, identity, role, tenant in [('owner',rid+1,'waiter',rid),
                ('other',rid+8,'waiter',rid), ('admin',rid,'admin',rid),
                ('chef',rid+3,'chef',rid), ('foreign',rid+8,'admin',rid+1)]:
            socket = HttpEventSocket()
            await manager.connect(socket, tenant, user_id=identity, role=role)
            await socket.events.get()  # welcome
            sockets[label] = socket
        order = await create()
        path = f"/orders/{order['id']}"
        await req('POST', path+'/add-items', {'items':[{'menu_item_id':rid,'quantity':1}]})
        await req('POST', path+'/checkout', {'print_receipt':False})
        await manager.drain()
        events = {label:[json.loads(s.events.get_nowait()) for _ in range(s.events.qsize())]
            for label,s in sockets.items()}
        assert not events['foreign']
        for label in ('other','chef'):
            for event in events[label]:
                assert not {'order','total','subtotal','items','raw_text','print_document','payment_method'} & event.keys(), event
        assert any(e['type']=='new_order' and e.get('order') for e in events['owner'])
        assert any(e['type']=='order_paid' and 'total' in e for e in events['admin'])
        assert any(e.get('table_id')==rid for e in events['other'])
    finally:
        for socket in sockets.values():
            await manager.disconnect(socket)


async def test_policy_runs_before_websocket_queueing_and_unowned_orders_are_visible():
    mgr = ConnectionManager()
    socket = AsyncMock()
    await mgr.connect(socket, 7, user_id=20, role='waiter')
    try:
        await mgr.broadcast_to_restaurant(7, {'type':'new_order', 'order':{
            'id':12, 'restaurant_id':7, 'table_id':13, 'waiter_id':21,
            'customer_phone':'PRIVATE', 'items':[{'name':'secret'}]}})
        await mgr.drain()
        message = json.loads(socket.send_text.call_args.args[0])
        assert 'PRIVATE' not in json.dumps(message) and 'order' not in message
        await mgr.broadcast_to_restaurant(7, {'type':'new_order','order':{
            'id':14,'restaurant_id':7,'waiter_id':None,'table_id':13,'items':[]}})
        await mgr.drain()
        assert json.loads(socket.send_text.call_args.args[0])['order']['id']==14
    finally:
        await mgr.stop_heartbeat()


async def test_notification_list_single_read_and_read_all_share_scope(env):
    rid, req, _ = env
    async with AsyncSessionLocal() as db:
        alerts=[]
        for target, identity in [(NotificationTarget.ADMIN,rid),
                (NotificationTarget.WAITER,rid+1),(NotificationTarget.WAITER,rid+9),
                (NotificationTarget.ALL_STAFF,None)]:
            # Use an existing ID in the other restaurant for the foreign recipient.
            if identity == rid+9:
                identity=rid+2
            alert=Notification(restaurant_id=rid, user_id=identity, target=target,
                type=NotificationType.SYSTEM_ALERT, title='Test', message='Private alert')
            db.add(alert); alerts.append(alert)
        await db.commit()
        ids=[a.id for a in alerts]
    listed=await req('GET', f'/notifications/?restaurant_id={rid}', role='waiter')
    assert {a['id'] for a in listed.json()} == {ids[1],ids[3]}
    denied=await req('PATCH',f'/notifications/{ids[0]}/read',role='waiter')
    assert denied.status_code == 404
    assert (await req('PATCH',f'/notifications/mark-all-read?restaurant_id={rid}',role='waiter')).status_code==200
    async with AsyncSessionLocal() as db:
        records=(await db.scalars(select(Notification).where(Notification.id.in_(ids)).order_by(Notification.id))).all()
        assert [a.is_read for a in records] == [False,True,False,True]


async def test_logout_discards_already_queued_private_events(env):
    rid, req, _ = env
    socket = HttpEventSocket()
    await manager.connect(socket, rid, user_id=rid+1, role='waiter')
    try:
        response = await req('POST', '/auth/logout', {}, role='waiter')
        assert response.status_code == 200
        assert socket.closed and socket not in manager._connection_meta
        await manager.broadcast_to_restaurant(rid, {'type':'private_after_logout'})
        assert socket.events.qsize() == 1  # only the initial welcome
    finally:
        await manager.disconnect(socket)


async def test_staff_table_id_cannot_bypass_ownership_but_guest_keeps_safe_message():
    mgr=ConnectionManager()
    guest,staff=HttpEventSocket(),HttpEventSocket()
    await mgr.connect(guest,7,table_id=13,role='guest')
    await mgr.connect(staff,7,table_id=13,user_id=99,role='waiter')
    await guest.events.get();await staff.events.get()
    try:
        await mgr.broadcast_to_table(7,13,{'type':'order_delivered','order_id':12,
            'message':'Yetkazildi','customer_phone':'PRIVATE','nested':{'safe':'ok','pin':'SECRET'}})
        await mgr.drain()
        event=json.loads(guest.events.get_nowait())
        assert event['message']=='Yetkazildi' and event['nested']=={'safe':'ok'}
        assert 'PRIVATE' not in str(event) and 'SECRET' not in str(event)
        assert staff.events.empty()
    finally:
        await mgr.stop_heartbeat()
