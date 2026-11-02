import asyncio
from unittest.mock import AsyncMock, patch
import pytest
from sqlalchemy import event
from app.core.database import AsyncSessionLocal, engine
from app.core.printer_queue import _execute_print_job
from app.models import PrintJob
from test_audit_regressions import env

pytestmark = pytest.mark.anyio


async def make_job(order_id, rid):
    async with AsyncSessionLocal() as db:
        job = PrintJob(restaurant_id=rid, order_id=order_id, printer_name='SIMULATED', raw_text='SINOV', status='pending')
        db.add(job)
        await db.commit()
        return job.id


async def test_twenty_competing_claims_deliver_a_job_once(env):
    rid, _, create = env
    order = await create()
    job_id = await make_job(order['id'], rid)
    printer = AsyncMock(return_value={'success': True})
    with patch('app.core.printer_service.async_print_to_windows_printer', new=printer):
        await asyncio.gather(*(_execute_print_job(job_id) for _ in range(20)))
    assert printer.await_count == 1
    async with AsyncSessionLocal() as db:
        assert (await db.get(PrintJob, job_id)).status == 'done'


async def test_claim_returns_its_saved_snapshot_without_reselecting_it(env):
    rid, _, create = env
    order = await create()
    job_id = await make_job(order['id'], rid)
    statements = []
    def record(*args): statements.append(1)
    event.listen(engine.sync_engine, 'before_cursor_execute', record)
    try:
        with patch('app.core.printer_service.async_print_to_windows_printer', new=AsyncMock(return_value={'success': True})):
            await _execute_print_job(job_id)
    finally:
        event.remove(engine.sync_engine, 'before_cursor_execute', record)
    assert len(statements) <= 5, len(statements)


async def test_claim_is_durable_before_transport_and_keeps_exact_ticket(env):
    rid, _, create = env
    order = await create()
    async with AsyncSessionLocal() as db:
        job = PrintJob(restaurant_id=rid, order_id=order['id'], printer_name='ORIGINAL-STATION',
            raw_text='IMMUTABLE TICKET', options={'copies': 1}, status='pending')
        db.add(job); await db.commit(); identity = job.id
    async def transport(**kwargs):
        # A separate connection must see the committed claim before any bytes
        # can be sent; a crash must not make it automatically pending again.
        async with AsyncSessionLocal() as db:
            claimed = await db.get(PrintJob, identity)
            assert claimed.status == 'printing' and claimed.printed_at is None
        assert kwargs == {'raw_text': 'IMMUTABLE TICKET', 'printer_name': 'ORIGINAL-STATION', 'copies': 1}
        return {'success': True}
    with patch('app.core.printer_service.async_print_to_windows_printer', new=transport):
        await _execute_print_job(identity)
    async with AsyncSessionLocal() as db:
        job = await db.get(PrintJob, identity)
        assert job.status == 'done' and job.printed_at is not None


async def test_claim_rejects_an_order_from_another_restaurant(env):
    rid, _, create = env
    order = await create()
    async with AsyncSessionLocal() as db:
        job = PrintJob(restaurant_id=rid+1, order_id=order['id'], printer_name='NEVER-PRINT',
            raw_text='MISMATCHED RESTAURANT', status='pending')
        db.add(job); await db.commit(); identity = job.id
    with patch('app.core.printer_service.async_print_to_windows_printer', new=AsyncMock()) as printer:
        await _execute_print_job(identity)
        await _execute_print_job(identity)
    printer.assert_not_awaited()
    async with AsyncSessionLocal() as db:
        job = await db.get(PrintJob, identity)
        assert job.status == 'uncertain' and job.alerted and job.printed_at is None


async def test_orderless_diagnostic_job_remains_supported(env):
    rid, _, _ = env
    identity = await make_job(None, rid)
    with patch('app.core.printer_service.async_print_to_windows_printer', new=AsyncMock(return_value={'success': True})) as printer:
        await _execute_print_job(identity)
    printer.assert_awaited_once()
    async with AsyncSessionLocal() as db:
        assert (await db.get(PrintJob, identity)).status == 'done'


@pytest.mark.parametrize('status', ['done', 'printing', 'uncertain', 'paused', 'cancelled'])
async def test_worker_never_reclaims_a_nonpending_job(env, status):
    rid, _, _ = env
    async with AsyncSessionLocal() as db:
        job = PrintJob(restaurant_id=rid, printer_name='NEVER-PRINT', raw_text='NONPENDING', status=status)
        db.add(job); await db.commit(); identity = job.id
    with patch('app.core.printer_service.async_print_to_windows_printer', new=AsyncMock()) as printer:
        await _execute_print_job(identity)
    printer.assert_not_awaited()
    async with AsyncSessionLocal() as db:
        assert (await db.get(PrintJob, identity)).status == status
