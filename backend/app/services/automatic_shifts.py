"""Close a due cash shift once, only after every open bill has finished."""
import asyncio
import logging
from datetime import datetime, timezone
from types import SimpleNamespace
from sqlalchemy import select
from app.core.database import AsyncSessionLocal, write_session
from app.core.shift_clock import closing_due, shift_start
from app.core.tenant import apply_tenant_scope
from app.core.transactions import lock_rows
from app.models.restaurant import Restaurant
from app.models.receipt import ShiftReport
from app.models.order import Order, OrderStatus
from app.schemas.receipt import ShiftReportCreate
from app.services.shift_reports import ShiftReportService

logger = logging.getLogger(__name__)


async def close_due_shift(restaurant_id, now=None):
    actor = SimpleNamespace(id=None, restaurant_id=restaurant_id, role='system',
                            full_name='Avtomatik smena', username='system')
    result = None
    async with write_session() as db:
        # Same exclusive tenant lock as manual Z closing, against all POS writers.
        await apply_tenant_scope(db, actor)
        await lock_rows(db, Restaurant, [restaurant_id])
        restaurant = await db.get(Restaurant, restaurant_id)
        if restaurant is None or not restaurant.is_active:
            return None
        previous = await db.scalar(select(ShiftReport).where(
            ShiftReport.restaurant_id == restaurant_id, ShiftReport.report_type == 'z_report',
            ShiftReport.is_closed == True, ShiftReport.closed_at.is_not(None))
            .order_by(ShiftReport.closed_at.desc(), ShiftReport.id.desc()).limit(1))
        moment = now or datetime.now(timezone.utc)
        opened = shift_start(restaurant, previous.closed_at if previous else None, moment)
        if restaurant.cash_shift_opened_at is None:
            # Adopt today's existing shift, without manufacturing old Z reports.
            restaurant.cash_shift_opened_at = opened
        if not closing_due(opened, moment):
            return None
        unpaid = await db.scalar(select(Order.id).where(
            Order.restaurant_id == restaurant_id, Order.is_paid == False,
            Order.status.notin_([OrderStatus.PAID, OrderStatus.CANCELLED])).limit(1))
        if unpaid is not None:
            return None
        result = await ShiftReportService(db).create_shift_report(
            ShiftReportCreate(restaurant_id=restaurant_id, report_type='z_report', close_shift=True,
                              force_close=False, print_to_usb=False), actor, automatic=True, now=moment)
    return result


async def automatic_shift_cycle():
    now = datetime.now(timezone.utc)
    async with AsyncSessionLocal() as db:
        restaurants = (await db.execute(select(Restaurant.id, Restaurant.cash_shift_opened_at)
                                        .where(Restaurant.is_active == True))).all()
        # A normal daytime tick does not join the writer queue at all.
        candidates = [(rid, opened) for rid, opened in restaurants if opened is None or closing_due(opened, now)]
        ready = []
        for rid, opened in candidates:
            busy = await db.scalar(select(Order.id).where(Order.restaurant_id == rid, Order.is_paid == False,
                Order.status.notin_([OrderStatus.PAID, OrderStatus.CANCELLED])).limit(1))
            if busy is None or opened is None:
                ready.append(rid)
    for rid in ready:
        try:
            result = await close_due_shift(rid)
            if result is not None:
                from app.websockets.manager import manager
                await manager.broadcast_to_restaurant(rid, {'type': 'shift_closed', 'shift_number': result.shift_number,
                                                            'automatic': True})
        except asyncio.CancelledError:
            raise
        except Exception:
            logger.exception('Automatic shift closing failed for restaurant %s; retrying next cycle', rid)


async def automatic_shift_loop(interval=5):
    while True:
        try:
            await automatic_shift_cycle()
        except asyncio.CancelledError:
            raise
        except Exception:
            logger.exception('Automatic shift scan failed; retrying next cycle')
        # Some database cleanup paths finish their transaction after consuming
        # CancelledError. Respect the outstanding shutdown request instead of
        # going back to sleep forever with a cancelling-but-running task.
        if asyncio.current_task().cancelling():
            return
        await asyncio.sleep(interval)
