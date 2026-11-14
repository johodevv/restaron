"""Checkout must keep its committed response contract without Python recursion."""
from fastapi.encoders import jsonable_encoder
import pytest
from app.core.idempotency import IdempotencyHandler
from app.core.database import engine
from sqlalchemy import event, select, func
from sqlalchemy.orm import Session
from app.core.database import AsyncSessionLocal
from app.models import Order, ReceiptArchive, PrintJob
from app.models.audit_log import AuditLog
from test_audit_regressions import env

pytestmark = pytest.mark.anyio


@pytest.mark.parametrize('sent', [False, True])
async def test_checkout_and_replay_preserve_the_complete_response(env, monkeypatch, sent):
    import fastapi.routing
    rid, req, create = env
    order = await create()
    if sent:
        response = await req('POST', f"/orders/{order['id']}/send-to-kitchen", {})
        assert response.status_code == 200, response.text
    expected, encodings = [], []
    original_save = IdempotencyHandler.save_response
    original_encoder = fastapi.routing.jsonable_encoder
    async def capture(self, user_id, response_data, status_code=200):
        if self.endpoint.endswith('/checkout'):
            expected.append(jsonable_encoder(response_data))
        return await original_save(self, user_id, response_data, status_code)
    def encode(*args, **kwargs):
        encodings.append(1)
        return original_encoder(*args, **kwargs)
    monkeypatch.setattr(IdempotencyHandler, 'save_response', capture)
    monkeypatch.setattr(fastapi.routing, 'jsonable_encoder', encode)
    path = f"/orders/{order['id']}/checkout"
    body = {'payment_method': 'cash', 'cash_amount': 15000, 'print_receipt': True}
    response = await req('POST', path, body, key='typed-checkout')
    assert response.status_code == 200, response.text
    assert response.json() == expected[0]
    assert (await req('POST', path, body, key='typed-checkout')).json() == expected[0]
    assert response.json()['change_amount'] == 4000
    assert response.json()['order']['is_paid'] and response.json()['order']['cash_amount'] == 11000
    assert response.json()['print_status'] == 'queued' and response.json()['print_job_id']
    assert response.json()['order']['items'][0]['sent_quantity'] == 1
    assert response.json()['kitchen'] is None if sent else response.json()['kitchen']['success']
    assert not encodings


async def test_sent_checkout_flushes_business_rows_together(env):
    rid, req, create = env
    order = await create()
    assert (await req('POST', f"/orders/{order['id']}/send-to-kitchen", {})).status_code == 200
    groups = []
    def capture(session, context, instances):
        if session.bind is engine.sync_engine:
            groups.append({type(row).__name__ for row in session.new})
    event.listen(Session, 'before_flush', capture)
    try:
        result = await req('POST', f"/orders/{order['id']}/checkout",
            {'print_receipt': True}, key='one-flush')
    finally:
        event.remove(Session, 'before_flush', capture)
    assert result.status_code == 200, result.text
    business_groups = [group for group in groups if group & {'ReceiptArchive', 'AuditLog', 'PrintJob'}]
    assert business_groups == [{'ReceiptArchive', 'AuditLog', 'PrintJob'}]


async def test_batched_checkout_failure_rolls_back_and_same_key_can_retry(env):
    rid, req, create = env
    order = await create()
    assert (await req('POST', f"/orders/{order['id']}/send-to-kitchen", {})).status_code == 200
    path = f"/orders/{order['id']}/checkout"
    async with AsyncSessionLocal() as db:
        jobs_before = await db.scalar(select(func.count(PrintJob.id)).where(PrintJob.order_id == order['id']))
    def fail_on_audit(session, context, instances):
        if session.bind is engine.sync_engine and any(isinstance(row, AuditLog) and
                row.action == 'order_checkout' for row in session.new):
            raise RuntimeError('Synthetic grouped checkout failure')
    event.listen(Session, 'before_flush', fail_on_audit)
    try:
        with pytest.raises(RuntimeError, match='Synthetic grouped checkout failure'):
            await req('POST', path, {'print_receipt': True}, key='retry-grouped')
    finally:
        event.remove(Session, 'before_flush', fail_on_audit)
    async with AsyncSessionLocal() as db:
        saved = await db.get(Order, order['id'])
        assert not saved.is_paid and saved.cash_amount == 0
        assert await db.scalar(select(func.count(ReceiptArchive.id)).where(
            ReceiptArchive.order_id == saved.id, ReceiptArchive.receipt_type == 'final_bill')) == 0
        assert await db.scalar(select(func.count(PrintJob.id)).where(PrintJob.order_id == saved.id)) == jobs_before
        assert await db.scalar(select(func.count(AuditLog.id)).where(
            AuditLog.restaurant_id == rid, AuditLog.action == 'order_checkout')) == 0
    result = await req('POST', path, {'print_receipt': True}, key='retry-grouped')
    assert result.status_code == 200 and result.json()['payment_status'] == 'paid'
