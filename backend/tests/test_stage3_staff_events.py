import json
import pytest
from test_audit_regressions import env
from app.websockets.manager import manager

pytestmark = pytest.mark.anyio


class TestSocket:
    __test__ = False

    def __init__(self):
        self.messages = []

    async def accept(self):
        pass

    async def close(self, **kwargs):
        pass

    async def send_json(self, value):
        self.messages.append(value)

    async def send_text(self, value):
        self.messages.append(json.loads(value))


async def test_cashier_receives_creation_and_kitchen_events_without_cross_tenant_leak(env):
    rid, req, create = env
    cashier, foreign = TestSocket(), TestSocket()
    await manager.connect(cashier, rid, user_id=rid+2, role='cashier')
    await manager.connect(foreign, rid+1, role='cashier')
    try:
        order = await create()
        sent = await req('POST', f"/orders/{order['id']}/send-to-kitchen", {})
        assert sent.status_code == 200
        await manager.drain()
        assert {'new_order', 'kitchen_ticket'} <= {event['type'] for event in cashier.messages}
        assert {event['type'] for event in foreign.messages} == {'connection_established'}
    finally:
        await manager.disconnect(cashier)
        await manager.disconnect(foreign)


async def test_assigned_waiter_and_cashier_receive_ready_event_once(env):
    rid, req, create = env
    waiter, cashier, chef = TestSocket(), TestSocket(), TestSocket()
    await manager.connect(waiter, rid, user_id=rid+1, role='waiter')
    await manager.connect(cashier, rid, user_id=rid+2, role='cashier')
    await manager.connect(chef, rid, user_id=rid+3, role='chef')
    try:
        order = await create()
        assert (await req('POST', f"/orders/{order['id']}/send-to-kitchen", {})).status_code == 200
        prepared = await req('PATCH', f"/orders/{order['id']}/items/{order['items'][0]['id']}/prepared",
                             {'expected_sent_quantity': 1}, role='chef')
        assert prepared.status_code == 200, prepared.text
        await manager.drain()
        for socket in (waiter, cashier, chef):
            assert len([event for event in socket.messages if event['type'] == 'order_ready']) == 1
    finally:
        await manager.disconnect(waiter)
        await manager.disconnect(cashier)
        await manager.disconnect(chef)
