"""O13: cash shifts as AliPos numbers them — every closed Z report and the shift that is open now.

The bounds are the ones the Z report itself used: a shift opens when the previous Z report closed it (the first
one at the start of its day) and closes with its own Z report. The open shift gets the number the next Z report
will take (all Z reports so far + 1), exactly as `ShiftReportService` counts it.
"""
from bisect import bisect_right
from datetime import datetime, timezone

from fastapi import HTTPException
from sqlalchemy import func, select

from app.core.timeutil import uz_day_bounds_utc
from app.models.audit_log import AuditLog
from app.models.receipt import ShiftReport
from app.models.restaurant import Restaurant
from app.core.shift_clock import shift_start
from app.services.report_catalog import stamp


def naive(value):
    """UTC without tzinfo, as report periods are kept."""
    if value is None:
        return None
    return value.replace(tzinfo=None) if value.tzinfo is None else value.astimezone(timezone.utc).replace(tzinfo=None)


class ShiftTimeline:
    def __init__(self, closed, open_shift):
        self.closed = closed            # oldest first; each has 'start' (may be None) and 'end'
        self.open = open_shift
        self._ends = [shift['end'] for shift in closed]

    def find(self, number):
        if number is None or number == self.open['number']:
            return self.open
        return next((shift for shift in reversed(self.closed) if shift['number'] == number), None)

    def number_at(self, when):
        """The shift a payment or a cancellation at `when` fell into; None before the first known shift."""
        moment = naive(when)
        if moment is None:
            return None
        index = bisect_right(self._ends, moment)   # the first shift that closed after it
        if index < len(self.closed):
            shift = self.closed[index]
            return shift['number'] if shift['start'] is None or shift['start'] <= moment else None
        return self.open['number'] if moment >= self.open['start'] else None


def public(shift):
    """What the screen shows on the shift card and in the picker."""
    return {'id': shift['id'], 'number': shift['number'], 'opened_at': stamp(shift['start']),
            'closed_at': None if shift['is_open'] else stamp(shift['end']), 'is_open': shift['is_open'],
            'cashier': shift['cashier']}


async def load_timeline(db, rid):
    records = (await db.scalars(select(ShiftReport).where(
        ShiftReport.restaurant_id == rid, ShiftReport.report_type == 'z_report', ShiftReport.is_closed == True,
        ShiftReport.closed_at.is_not(None)))).all()
    # The cashier as recorded when the shift closed (never today's user name).
    audits = (await db.scalars(select(AuditLog).where(
        AuditLog.restaurant_id == rid, AuditLog.action == 'shift_closed', AuditLog.entity_type == 'shift_report',
        AuditLog.entity_id.in_([str(r.id) for r in records] or ['0'])))).all()
    cashiers = {a.entity_id: a.user_name for a in audits}
    records.sort(key=lambda r: (naive(r.closed_at), r.id))
    closed, previous_end = [], None
    for record in records:
        end = naive(record.closed_at)
        start = naive(record.opened_at) or previous_end
        closed.append({'id': record.id, 'number': record.shift_number, 'start': start, 'end': end, 'is_open': False,
                       'cashier': cashiers.get(str(record.id)), 'record': record})
        previous_end = end
    # As the Z report does: the open shift starts where the last closed Z report (by creation) ended.
    last = max(records, key=lambda r: (naive(r.created_at) or datetime.min, r.id), default=None)
    restaurant = await db.get(Restaurant, rid)
    if restaurant is None:
        raise HTTPException(404, 'Restoran topilmadi')
    start = naive(shift_start(restaurant, last.closed_at if last else None))
    count = await db.scalar(select(func.count(ShiftReport.id)).where(
        ShiftReport.restaurant_id == rid, ShiftReport.report_type == 'z_report'))
    open_shift = {'id': None, 'number': (count or 0) + 1, 'start': start, 'end': None, 'is_open': True,
                  'cashier': None, 'record': None}
    return ShiftTimeline(closed, open_shift)


async def shift_list(db, rid, limit=60):
    """For the «По сменам» picker: the open shift first, then the closed ones, newest first."""
    timeline = await load_timeline(db, rid)
    newest = timeline.closed[::-1][:max(0, limit - 1)]
    return [public(timeline.open)] + [public(shift) for shift in newest]


async def shift_period(db, rid, number):
    """[start, end) of one shift and the shift itself; the open shift runs until now."""
    from datetime import timedelta
    timeline = await load_timeline(db, rid)
    shift = timeline.find(number)
    if shift is None:
        raise HTTPException(404, 'Smena topilmadi')
    if shift['start'] is None:
        raise HTTPException(409, 'Bu smenaning ochilgan vaqti qayd etilmagan')
    end = shift['end'] or naive(datetime.now(timezone.utc)) + timedelta(seconds=1)
    return shift['start'], end, shift
