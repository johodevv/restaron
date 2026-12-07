"""Cash-shift boundaries use the restaurant calendar and survive process restarts."""
from datetime import datetime, timedelta, timezone
from app.core.timeutil import UZ_TZ, uz_day_bounds_utc


def utc(value):
    return value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value.astimezone(timezone.utc)


def shift_start(restaurant, last_closed=None, now=None):
    now = utc(now or datetime.now(timezone.utc))
    known = [utc(value) for value in (restaurant.cash_shift_opened_at, last_closed) if value is not None]
    return max(known) if known else utc(uz_day_bounds_utc(now.astimezone(UZ_TZ).date())[0])


def closing_due(opened_at, now):
    next_day = utc(opened_at).astimezone(UZ_TZ).date() + timedelta(days=1)
    return utc(now) >= utc(uz_day_bounds_utc(next_day)[0])
