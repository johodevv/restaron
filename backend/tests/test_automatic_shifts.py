import asyncio
from datetime import datetime, timezone
import pytest
from fastapi import HTTPException
from sqlalchemy import select, func
from test_audit_regressions import env
from app.core.database import AsyncSessionLocal
from app.core.shift_clock import closing_due
from app.models import Restaurant, ShiftReport, Order, ReceiptArchive, PrintJob
from app.models.order import OrderStatus
from app.models.audit_log import AuditLog
from app.services.automatic_shifts import close_due_shift

pytestmark = pytest.mark.anyio

def at(value):
    return datetime.fromisoformat(value).replace(tzinfo=timezone.utc)

OPEN = at('2026-12-06T04:00:00')  # 09:00 Tashkent
MIDNIGHT = at('2026-12-06T19:00:00')

async def anchor(rid, value=OPEN):
    async with AsyncSessionLocal() as db:
        (await db.get(Restaurant, rid)).cash_shift_opened_at = value
        await db.commit()

async def reports(rid):
    async with AsyncSessionLocal() as db:
        return (await db.scalars(select(ShiftReport).where(ShiftReport.restaurant_id == rid).order_by(ShiftReport.id))).all()

async def test_midnight_closes_once_and_next_shift_waits_until_its_next_midnight(env):
    rid, _, _ = env
    await anchor(rid)
    assert await close_due_shift(rid, at('2026-12-06T18:59:59')) is None
    closed = await close_due_shift(rid, MIDNIGHT)
    assert closed.is_closed and closed.opened_at == OPEN and closed.closed_at == MIDNIGHT
    assert await close_due_shift(rid, at('2026-12-06T19:00:05')) is None
    assert len(await reports(rid)) == 1
    async with AsyncSessionLocal() as db:
        assert (await db.get(Restaurant, rid)).cash_shift_opened_at == MIDNIGHT
        assert await db.scalar(select(func.count(ReceiptArchive.id)).where(ReceiptArchive.restaurant_id == rid)) == 1
        assert await db.scalar(select(func.count(PrintJob.id))) == 0
        audit = await db.scalar(select(AuditLog).where(AuditLog.restaurant_id == rid, AuditLog.action == 'shift_closed'))
        assert audit.details['automatic'] is True and audit.user_role == 'system'
    assert (await close_due_shift(rid, at('2026-12-07T19:00:00'))).shift_number == 2

async def test_open_table_waits_across_midnight_and_closed_bill_is_in_the_original_shift(env):
    rid, _, create = env
    order = await create()
    await anchor(rid)
    assert await close_due_shift(rid, MIDNIGHT) is None
    assert await close_due_shift(rid, at('2026-12-06T23:00:00')) is None
    async with AsyncSessionLocal() as db:
        saved = await db.get(Order, order['id'])
        saved.status = OrderStatus.PAID; saved.is_paid = True; saved.closed_at = at('2026-12-06T23:30:00')
        saved.cash_amount = saved.total
        await db.commit()
    closed = await close_due_shift(rid, at('2026-12-06T23:30:05'))
    assert closed.opened_at == OPEN and closed.total_orders == 1 and closed.total_sales == order['total']
    assert closed.closed_at == at('2026-12-06T23:30:05')
    assert await close_due_shift(rid, at('2026-12-07T00:00:00')) is None

@pytest.mark.parametrize('order_type', ['takeaway', 'delivery'])
async def test_unfinished_counter_orders_also_prevent_closing(env, order_type):
    rid, _, create = env
    order = await create()
    await anchor(rid)
    async with AsyncSessionLocal() as db:
        (await db.get(Order, order['id'])).order_type = order_type
        await db.commit()
    assert await close_due_shift(rid, MIDNIGHT) is None
    assert not await reports(rid)

async def test_concurrent_or_restarted_workers_cannot_close_the_same_shift_twice(env):
    rid, _, _ = env
    await anchor(rid)
    results = await asyncio.gather(close_due_shift(rid, MIDNIGHT), close_due_shift(rid, MIDNIGHT))
    assert sum(result is not None for result in results) == 1
    assert await close_due_shift(rid, MIDNIGHT) is None
    assert len(await reports(rid)) == 1

async def test_failed_archive_or_audit_leaves_anchor_and_shift_unchanged_for_retry(env, monkeypatch):
    rid, _, _ = env
    await anchor(rid)
    async def failed(**kwargs): return None
    with monkeypatch.context() as patch:
        patch.setattr('app.core.audit.log_audit_event', failed)
        with pytest.raises(HTTPException) as failure:
            await close_due_shift(rid, MIDNIGHT)
        assert failure.value.status_code == 500
    assert not await reports(rid)
    async with AsyncSessionLocal() as db:
        assert (await db.get(Restaurant, rid)).cash_shift_opened_at == OPEN
        assert await db.scalar(select(func.count(ReceiptArchive.id)).where(ReceiptArchive.restaurant_id == rid)) == 0
    assert (await close_due_shift(rid, MIDNIGHT)).shift_number == 1

async def test_first_enable_adopts_today_without_inventing_historical_shifts(env):
    rid, _, _ = env
    assert await close_due_shift(rid, at('2026-12-06T20:00:00')) is None
    async with AsyncSessionLocal() as db:
        assert (await db.get(Restaurant, rid)).cash_shift_opened_at == at('2026-12-06T19:00:00')
    assert not await reports(rid)

def test_midnight_uses_tashkent_not_server_calendar():
    assert not closing_due(OPEN, at('2026-12-06T18:59:59'))
    assert closing_due(OPEN, MIDNIGHT)


async def test_worker_stops_when_database_cleanup_consumes_cancellation(monkeypatch):
    from app.services import automatic_shifts
    entered = asyncio.Event()
    async def database_cycle():
        entered.set()
        try:
            await asyncio.Future()
        except asyncio.CancelledError:
            return
    monkeypatch.setattr(automatic_shifts, 'automatic_shift_cycle', database_cycle)
    task = asyncio.create_task(automatic_shifts.automatic_shift_loop(interval=3600))
    await entered.wait()
    task.cancel()
    await asyncio.wait_for(task, 1)
    assert task.done()
