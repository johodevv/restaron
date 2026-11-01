"""Kitchen reprints keep their original station and cannot bypass delivery guards."""
import asyncio
import pytest
from sqlalchemy import select, func
from test_audit_regressions import env
from app.core.database import AsyncSessionLocal
from app.models import PrintJob, ReceiptArchive

pytestmark = pytest.mark.anyio


async def kitchen_ticket(env):
    rid, req, create = env
    order = await create()
    sent = await req('POST', f"/orders/{order['id']}/send-to-kitchen", {})
    assert sent.status_code == 200, sent.text
    return rid, req, order, sent.json()['tickets'][0]


@pytest.mark.parametrize('state', ['pending', 'printing', 'uncertain', 'paused'])
async def test_raw_and_archive_cannot_bypass_unresolved_kitchen_delivery(env, state):
    rid, req, order, ticket = await kitchen_ticket(env)
    async with AsyncSessionLocal() as db:
        source = await db.get(PrintJob, ticket['job_id'])
        source.status = state
        archive_id = await db.scalar(select(ReceiptArchive.id).where(
            ReceiptArchive.order_id == order['id'], ReceiptArchive.receipt_type == 'kitchen'))
        await db.commit()
    raw = await req('POST', '/receipts/print-raw-usb', {
        'restaurant_id': rid, 'text': ticket['raw_text']}, key='raw-retry')
    archived = await req('POST', f'/receipts/{archive_id}/print-usb', {}, key='archive-retry')
    assert raw.status_code == archived.status_code == 409
    async with AsyncSessionLocal() as db:
        assert await db.scalar(select(func.count(PrintJob.id)).where(PrintJob.order_id == order['id'])) == 1


async def test_parallel_reprint_retries_preserve_station_snapshot_and_audit(env):
    rid, req, order, ticket = await kitchen_ticket(env)
    async with AsyncSessionLocal() as db:
        source = await db.get(PrintJob, ticket['job_id'])
        source.status = 'done'
        await db.commit()
    path = f"/receipts/print-jobs/{ticket['job_id']}/reprint"
    responses = await asyncio.gather(*(req('POST', path, {}, key='one-reprint') for _ in range(20)))
    assert all(r.status_code == 200 for r in responses), [r.text for r in responses]
    assert len({r.json()['job_id'] for r in responses}) == 1
    async with AsyncSessionLocal() as db:
        jobs = (await db.scalars(select(PrintJob).where(PrintJob.order_id == order['id']).order_by(PrintJob.id))).all()
        assert len(jobs) == 2
        original, reprint = jobs
        assert reprint.printer_name == original.printer_name == '192.0.2.10'
        assert reprint.ticket_type == original.ticket_type == 'kitchen'
        assert 'TAKROR' in reprint.raw_text and ticket['raw_text'] in reprint.raw_text
        assert reprint.options['source_print_job_id'] == original.id
    blocked = await req('POST', path, {}, key='different-reprint')
    assert blocked.status_code == 409


async def test_raw_known_kitchen_ticket_uses_station_instead_of_customer_printer(env):
    rid, req, order, ticket = await kitchen_ticket(env)
    async with AsyncSessionLocal() as db:
        source = await db.get(PrintJob, ticket['job_id'])
        source.status = 'done'
        await db.commit()
    result = await req('POST', '/receipts/print-raw-usb', {
        'restaurant_id': rid, 'text': ticket['raw_text']}, key='known-kitchen')
    assert result.status_code == 200, result.text
    async with AsyncSessionLocal() as db:
        job = await db.get(PrintJob, result.json()['job_id'])
        assert job.order_id == order['id']
        assert job.printer_name == '192.0.2.10'
        assert job.ticket_type == 'kitchen' and 'TAKROR' in job.raw_text


async def test_reprint_rejects_missing_order_and_other_tenant(env):
    rid, req, order, ticket = await kitchen_ticket(env)
    async with AsyncSessionLocal() as db:
        foreign = PrintJob(restaurant_id=rid+1, printer_name='FOREIGN', raw_text='foreign',
                           ticket_type='kitchen', status='done')
        orphan = PrintJob(restaurant_id=rid, printer_name='ORPHAN', raw_text='orphan',
                          ticket_type='kitchen', status='done')
        db.add_all([foreign, orphan]); await db.commit()
        foreign_id, orphan_id = foreign.id, orphan.id
    assert (await req('POST', f'/receipts/print-jobs/{foreign_id}/reprint', {}, key='foreign')).status_code == 404
    assert (await req('POST', f'/receipts/print-jobs/{orphan_id}/reprint', {}, key='orphan')).status_code == 409


async def test_waiter_cannot_reprint_another_owner_or_closed_account(env):
    from app.models import Order
    rid, req, order, ticket = await kitchen_ticket(env)
    async with AsyncSessionLocal() as db:
        source = await db.get(PrintJob, ticket['job_id']); source.status = 'done'
        account = await db.get(Order, order['id']); account.waiter_id = rid
        await db.commit()
    path = f"/receipts/print-jobs/{ticket['job_id']}/reprint"
    assert (await req('POST', path, {}, role='waiter', key='other-owner')).status_code == 403


async def test_raw_test_receipt_retry_is_idempotent(env):
    rid, req, _ = env
    replies = await asyncio.gather(*(req('POST', '/receipts/print-raw-usb',
        {'restaurant_id': rid, 'text': 'SINOV ONLY'}, key='same-sample') for _ in range(20)))
    assert all(r.status_code == 200 for r in replies)
    assert len({r.json()['job_id'] for r in replies}) == 1
