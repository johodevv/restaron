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
    assert len(statements) <= 6, len(statements)
