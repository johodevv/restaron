"""O14: report settings and AliPos «Продукты по дням недели».

AliPos describes the day-of-week product report only as «Категория», «День недели» and a period, showing the average
number of sales by time interval. Here it is: rows = dishes, columns = time-of-day intervals, a cell = how many
portions of the dish were sold in that interval on an average such day of the period.
"""
from collections import defaultdict
from decimal import Decimal

from fastapi import HTTPException

from app.core.money import decimal
from app.core.timeutil import to_uz
from app.services.report_catalog import amount

INTERVALS = (1, 2, 3, 4, 6)
WEEKDAY_NAMES = ('Понедельник', 'Вторник', 'Среда', 'Четверг', 'Пятница', 'Суббота', 'Воскресенье')
DEFAULTS = {'categories': [], 'weekday': None, 'interval_hours': 1, 'variation': 'day',
            'abc_a': 80.0, 'abc_b': 15.0, 'xyz_x': 10.0, 'xyz_y': 25.0}


def report_options(options=None):
    """Checked settings with the defaults (AliPos ABC 80/15/5 of revenue; XYZ 10%/25%)."""
    raw = {**DEFAULTS, **{k: v for k, v in (options or {}).items() if v is not None}}
    categories = sorted({str(c).strip() for c in raw['categories'] or [] if str(c).strip()})
    if len(categories) > 100 or any(len(c) > 200 for c in categories):
        raise HTTPException(422, 'Kategoriya tanlovi juda katta')
    weekday = raw['weekday']
    if weekday is not None and weekday not in range(1, 8):
        raise HTTPException(422, 'Hafta kuni 1 (dushanba) dan 7 (yakshanba) gacha')
    if raw['interval_hours'] not in INTERVALS:
        raise HTTPException(422, 'Vaqt oralig‘i 1, 2, 3, 4 yoki 6 soat bo‘lishi kerak')
    if raw['variation'] not in ('day', 'week'):
        raise HTTPException(422, 'Variatsiya: day yoki week')
    a, b, x, y = (float(raw[k]) for k in ('abc_a', 'abc_b', 'xyz_x', 'xyz_y'))
    if not (0 < a < 100 and 0 < b and a + b <= 100):
        raise HTTPException(422, 'ABC chegaralari: A va B musbat, A + B 100 dan oshmasin')
    if not (0 < x < y <= 1000):
        raise HTTPException(422, 'XYZ chegaralari: 0 < X < Y')
    return {'categories': categories, 'weekday': weekday, 'interval_hours': raw['interval_hours'],
            'variation': raw['variation'], 'abc_a': a, 'abc_b': b, 'xyz_x': x, 'xyz_y': y}


def category_filter(options, warnings):
    """A receipt/order line is kept when its recorded category is one of the chosen ones (none chosen = all)."""
    wanted = set(options['categories'])
    if not wanted:
        return None

    def keep(item):
        name = (item.get('category_name') or '').strip()
        if not name:
            warnings.add('Kategoriyasi qayd etilmagan eski taomlar kategoriya bo‘yicha tanlovga kirmadi.')
        return name in wanted
    return keep


def interval_label(start, hours):
    return f'{start:02d}:00–{(start + hours) % 24:02d}:00'


def weekday_dish_rows(orders, start, end, options, warnings):
    """Rows of dishes with the average portions sold per interval on the chosen weekday (or on any day)."""
    from app.services.report_final import local_days
    hours, weekday = options['interval_hours'], options['weekday']
    days = [d for d in local_days(start, end) if weekday is None or d.isoweekday() == weekday]
    wanted = set(options['categories'])
    groups, used = {}, set()
    for order in orders:
        for line in order.items:
            category = (line.category_name_snapshot or '').strip() or None
            if wanted and category not in wanted:
                if category is None:
                    warnings.add('Kategoriyasi qayd etilmagan eski taomlar kategoriya bo‘yicha tanlovga kirmadi.')
                continue
            # When the dish was ordered (its line was added); an old line without it takes the bill's time.
            when = line.created_at or order.created_at or order.closed_at
            local = to_uz(when)
            if weekday is not None and local.isoweekday() != weekday:
                continue
            slot = local.hour - local.hour % hours
            used.add(slot)
            name = line.name_snapshot or None
            if name is None:
                warnings.add('Ayrim satrlarda taomning tarixiy nomi yo‘q.')
            row = groups.setdefault(name, {'name': name, 'category': category, 'quantity': Decimal(0),
                                           'sales_amount': Decimal(0), 'orders': set(), 'slots': defaultdict(Decimal),
                                           'missing_price': False})
            row['category'] = row['category'] or category
            row['quantity'] += decimal(line.quantity)
            row['slots'][slot] += decimal(line.quantity)
            row['orders'].add(order.id)
            if line.total_price is None:
                row['missing_price'] = True
            row['sales_amount'] += decimal(line.total_price)
    columns = [interval_label(slot, hours) for slot in sorted(used)]
    count = len(days)
    if not count:
        warnings.add('Tanlangan davrda bu hafta kuni yo‘q; o‘rtacha hisoblanmadi.')

    def average(value):
        return amount(value / count) if count else None

    rows = []
    for row in groups.values():
        cells = {interval_label(slot, hours): average(row['slots'].get(slot, Decimal(0))) for slot in sorted(used)}
        rows.append({'name': row['name'], 'category': row['category'], 'quantity': format(row['quantity'].normalize(), 'f'),
                     'average_per_day': average(row['quantity']), **cells,
                     'sales_amount': None if row['missing_price'] else amount(row['sales_amount']),
                     'orders_count': len(row['orders']), 'order_ids': sorted(row['orders'])})
    totals = {interval_label(slot, hours): average(sum((r['slots'].get(slot, Decimal(0)) for r in groups.values()), Decimal(0)))
              for slot in sorted(used)}
    totals['average_per_day'] = average(sum((r['quantity'] for r in groups.values()), Decimal(0)))
    warnings.add('Miqdor — porsiya (dona) soni: tortiladigan taomda necha marta sotilgani, kg emas. Vaqt — taom '
                 'buyurtmaga qo‘shilgan vaqt. Katakda — davrdagi shunday kunlar bo‘yicha o‘rtacha.')
    meta = {'intervals': columns, 'days_count': count,
            'weekday_name': WEEKDAY_NAMES[weekday - 1] if weekday else None}
    return rows, totals, meta
