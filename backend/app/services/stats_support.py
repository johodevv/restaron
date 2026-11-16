from fastapi import HTTPException
from datetime import datetime
from app.core.timeutil import uz_now, uz_range_bounds_utc

_cached_lan_info = None


_cached_lan_info_time = 0.0


def _report_date_bounds(start_date, end_date):
    def parse(value):
        if value is None:
            return None
        try:
            parsed = datetime.strptime(value, "%Y-%m-%d").date()
            if parsed.isoformat() != value:
                raise ValueError()
            return parsed
        except ValueError:
            raise HTTPException(400, "Sana YYYY-MM-DD formatida va mavjud kun bo‘lishi kerak")

    start = parse(start_date)
    end = parse(end_date)
    effective_start = start or uz_now().date()
    effective_end = end or effective_start
    if effective_end < effective_start:
        raise HTTPException(400, "Tugash sanasi boshlanish sanasidan oldin bo‘lishi mumkin emas")
    if (effective_end - effective_start).days > 366:
        raise HTTPException(400, "Sana oralig‘i 366 kundan oshmasligi kerak")
    start_utc, end_utc = uz_range_bounds_utc(effective_start, effective_end)
    return start, end, start_utc, end_utc
