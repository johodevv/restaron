"""Explicit, half-open reporting periods; never infer a historical close time."""
import re
from datetime import datetime, timedelta, timezone
from fastapi import HTTPException
from sqlalchemy import select, func
from app.core.timeutil import UZ_TZ, uz_now, to_utc_naive
from app.core.payment_reports import payment_page, payment_csv, report_scope, ensure_sqlite_snapshot
from app.models.order import Order, OrderStatus


def report_period(preset=None, from_at=None, to_at=None, now=None):
    if preset and (from_at is not None or to_at is not None):
        raise HTTPException(400, 'Davr yoki sana-soat oralig‘idan faqat bittasini tanlang')
    if preset:
        end = (now or uz_now()).astimezone(UZ_TZ)
        midnight = end.replace(hour=0, minute=0, second=0, microsecond=0)
        if preset in ('24h', '3d', '7d'):
            start = end - timedelta(days={'24h': 1, '3d': 3, '7d': 7}[preset])
        elif preset == 'today':
            start = midnight
        elif preset == 'this_week':
            start = midnight - timedelta(days=midnight.weekday())
        elif preset in ('this_month', 'last_month'):
            start = midnight.replace(day=1)
            if preset == 'last_month':
                end = start
                start = (start-timedelta(days=1)).replace(day=1)
        else:
            raise HTTPException(400, 'Noma’lum hisobot davri')
    else:
        def parse(value):
            try:
                if not isinstance(value, str) or not re.fullmatch(r'\d{4}-\d{2}-\d{2}T\d{2}:\d{2}(:\d{2}(\.\d{1,6})?)?(Z|[+-]\d{2}:\d{2})', value):
                    raise ValueError()
                return datetime.fromisoformat(value.replace('Z', '+00:00'))
            except ValueError:
                raise HTTPException(400, 'Sana-soat RFC3339 formatida vaqt zonasi bilan kerak')
        start, end = parse(from_at), parse(to_at)
    empty_calendar = preset in ('today', 'this_week', 'this_month') and end == start
    if (end <= start and not empty_calendar) or end-start > timedelta(days=366):
        raise HTTPException(400, 'Davr musbat va 366 kundan oshmagan bo‘lishi kerak')
    return to_utc_naive(start), to_utc_naive(end)


class PeriodPaymentsService:
    def __init__(self, db):
        self.db = db

    async def read(self, restaurant_id, current_user, preset=None, from_at=None, to_at=None,
                   waiter_id=None, search='', waiter_search='', limit=50, before_id=None, exporting=False):
        start, end = report_period(preset, from_at, to_at)
        restaurant_id, waiter_id = report_scope(restaurant_id, waiter_id, current_user)
        if exporting:
            return await payment_csv(self.db, restaurant_id, waiter_id, start, end, search, waiter_search, strict_closed=True)
        await ensure_sqlite_snapshot(self.db)
        missing_query = select(func.count(Order.id)).where(
            Order.restaurant_id == restaurant_id, Order.is_paid == True,
            Order.status != OrderStatus.CANCELLED, Order.closed_at.is_(None))
        if waiter_id:
            missing_query = missing_query.where(Order.waiter_id == waiter_id)
        missing = await self.db.scalar(missing_query)
        result = await payment_page(self.db, restaurant_id, waiter_id, start, end,
            search, waiter_search, limit, before_id, strict_closed=True)
        return {**result, 'period': {
            'from_at': start.replace(tzinfo=timezone.utc).isoformat(),
            'to_at': end.replace(tzinfo=timezone.utc).isoformat(),
            'timezone': 'Asia/Tashkent', 'bounds': '[from_at,to_at)',
            'missing_closed_at_count': missing,
            'warnings': ['Yopilish vaqti yo‘q eski yozuvlar davrga kiritilmadi. Soni butun restoran/xodim doirasi bo‘yicha.'] if missing else []}}
