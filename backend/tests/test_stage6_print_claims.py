import asyncio
from unittest.mock import AsyncMock, patch
import pytest
from sqlalchemy import event, update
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


async def test_printer_handoff_commits_next_claim_before_second_send(env, monkeypatch):
    from app.core import printer_queue as queue
    rid, _, _ = env
    first = await make_job(None, rid)
    second = await make_job(None, rid)
    snapshot, = await queue._claim_print_jobs([first])
    monkeypatch.setattr(queue, '_running', True)
    transport = AsyncMock(return_value={'success': True})
    with patch('app.core.printer_service.async_print_to_windows_printer', transport):
        next_job = await queue._execute_print_job(first, claimed_job=snapshot, worker_claims={first})
        assert next_job.id == second
        async with AsyncSessionLocal() as db:
            assert (await db.get(PrintJob, first)).status == 'done'
            assert (await db.get(PrintJob, second)).status == 'printing'
        transport.assert_awaited_once()
        assert await queue._claim_print_jobs([second]) == []
        await queue._execute_print_job(second, claimed_job=next_job)
        assert transport.await_count == 2


async def test_lost_handoff_acknowledgement_does_not_strand_or_resend(env, monkeypatch):
    from contextlib import asynccontextmanager
    from app.core import database, printer_queue as queue
    rid, _, _ = env
    first = await make_job(None, rid)
    second = await make_job(None, rid)
    snapshot, = await queue._claim_print_jobs([first])
    monkeypatch.setattr(queue, '_running', True)
    monkeypatch.setattr(queue, '_unrecorded_deliveries', set())
    write = database.write_session
    @asynccontextmanager
    async def lose_ack(**kwargs):
        async with write(**kwargs) as db:
            yield db
        raise RuntimeError('injected failure after commit')
    transport = AsyncMock(return_value={'success': True})
    with patch('app.core.printer_service.async_print_to_windows_printer', transport), patch.object(database, 'write_session', lose_ack):
        await queue._run_job_wrapper(first, 'simulated', snapshot)
    assert queue._unrecorded_deliveries == {first, second}
    transport.assert_awaited_once()
    async with AsyncSessionLocal() as db:
        assert (await db.get(PrintJob, first)).status == 'done'
        assert (await db.get(PrintJob, second)).status == 'printing'


async def test_worker_recovers_unrecorded_delivery_without_resending(env):
    from app.core.printer_queue import start_printer_worker, stop_printer_worker, wake_printer_worker
    rid, _, _ = env
    identity = await make_job(None, rid)
    transport = AsyncMock(return_value={'success': True})
    try:
        with patch('app.core.printer_service.async_print_to_windows_printer', transport), patch(
            'app.core.kitchen_history.acknowledge_kitchen_archive', side_effect=RuntimeError('injected write failure')
        ):
            start_printer_worker()
            wake_printer_worker()
            async with asyncio.timeout(5):
                while True:
                    async with AsyncSessionLocal() as db:
                        job = await db.get(PrintJob, identity)
                        if job.status == 'uncertain':
                            assert job.alerted and job.raw_text == 'SINOV'
                            break
                    await asyncio.sleep(.05)
            transport.assert_awaited_once()
    finally:
        await stop_printer_worker()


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


async def test_worker_claim_batch_is_durable_before_any_transport(env):
    from app.core.printer_queue import _claim_print_jobs
    rid,_,_=env
    async with AsyncSessionLocal() as db:
        jobs=[PrintJob(restaurant_id=rid,printer_name=name,raw_text=name,status='pending')
              for name in ('MOCK-HOT','MOCK-BAR','MOCK-CASH')]
        db.add_all(jobs); await db.commit()
        identities=[job.id for job in jobs]
    claimed=await _claim_print_jobs(identities)
    assert {job.id for job in claimed}==set(identities)
    # A competing claimant cannot transport any of the already reserved tickets.
    assert await _claim_print_jobs(identities)==[]
    async def transport(**kwargs):
        async with AsyncSessionLocal() as db:
            for identity in identities:
                assert (await db.get(PrintJob,identity)).status in ('printing','done')
        return {'success':True}
    with patch('app.core.printer_service.async_print_to_windows_printer',new=transport):
        await asyncio.gather(*(_execute_print_job(job.id,claimed_job=job) for job in claimed))
    async with AsyncSessionLocal() as db:
        for identity in identities:
            assert (await db.get(PrintJob,identity)).status=='done'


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
    assert len(statements) <= 4, len(statements)


async def test_worker_scheduling_does_not_reload_ticket_documents(env):
    from datetime import datetime, timezone
    from app.core.printer_queue import eligible_print_jobs
    rid, _, create = env
    order = await create()
    identity = await make_job(order['id'], rid)
    reads = []
    def capture(conn, cursor, statement, parameters, context, many):
        if statement.lstrip().upper().startswith('SELECT'):
            reads.append(statement)
    event.listen(engine.sync_engine, 'before_cursor_execute', capture)
    try:
        async with AsyncSessionLocal() as db:
            jobs = await eligible_print_jobs(db, datetime.now(timezone.utc))
            assert identity in [job.id for job in jobs]
    finally:
        event.remove(engine.sync_engine, 'before_cursor_execute', capture)
    assert len(reads) == 1
    assert 'raw_text' not in reads[0] and 'options' not in reads[0]


@pytest.mark.parametrize('success', [True, False])
async def test_late_transport_result_does_not_overwrite_changed_job(env, success):
    rid, _, create = env
    order = await create()
    identity = await make_job(order['id'], rid)
    async def transport(**kwargs):
        # Emulate a separate recovery decision while the transport is in flight.
        async with AsyncSessionLocal() as db:
            await db.execute(update(PrintJob).where(PrintJob.id == identity).values(
                status='uncertain', alerted=True, last_error='Recovery requires operator review'))
            await db.commit()
        return {'success': success, 'error': 'Synthetic transport result'}
    with patch('app.core.printer_service.async_print_to_windows_printer', new=transport):
        await _execute_print_job(identity)
    async with AsyncSessionLocal() as db:
        job = await db.get(PrintJob, identity)
        assert job.status == 'uncertain' and job.alerted and job.printed_at is None
        assert job.last_error == 'Recovery requires operator review'


async def test_claim_is_durable_before_transport_and_keeps_exact_ticket(env):
    rid, _, create = env
    order = await create()
    async with AsyncSessionLocal() as db:
        job = PrintJob(restaurant_id=rid, order_id=order['id'], printer_name='ORIGINAL-STATION',
            raw_text='IMMUTABLE TICKET', options={'cut_paper': False, 'source_print_job_id': 88}, status='pending')
        db.add(job); await db.commit(); identity = job.id
    async def transport(**kwargs):
        # A separate connection must see the committed claim before any bytes
        # can be sent; a crash must not make it automatically pending again.
        async with AsyncSessionLocal() as db:
            claimed = await db.get(PrintJob, identity)
            assert claimed.status == 'printing' and claimed.printed_at is None
            assert claimed.options == {'cut_paper': False, 'source_print_job_id': 88}
        assert kwargs == {'raw_text': 'IMMUTABLE TICKET', 'printer_name': 'ORIGINAL-STATION', 'cut_paper': False}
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
