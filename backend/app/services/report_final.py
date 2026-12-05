"""O9: AliPos reports — «Итоговый», «ABC/XYZ анализ», «По дням недели» and «Печатать» to the receipt printer.

Every figure comes from recorded evidence (paid orders by `closed_at`, audit amounts of cancellations,
the amounts entered at shift close). Nothing is estimated; a missing old amount stays missing.
"""
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from decimal import Decimal
import math

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import selectinload, load_only

from app.core.money import decimal, money_sum
from app.core.payment_reports import ensure_sqlite_snapshot
from app.core.timeutil import to_uz, format_uz
from app.models.audit_log import AuditLog
from app.models.order import Order, OrderStatus
from app.models.receipt import ReceiptArchive, ShiftReport
from app.services.report_catalog import amount, stamp, scope, MAX_ROWS
from app.services.reporting_periods import report_period

# AliPos names, in the interface languages [uz, ru, en].
TITLES = {
    'final': ('Итоговый', 'Итоговый', 'Final'),
    'summary': ('Umumiy yakun', 'Итоги периода', 'Period totals'),
    'orders': ('Buyurtmalar', 'Заказы', 'Orders'),
    'payments': ('To‘lovlar', 'Оплаты', 'Payments'),
    'days': ('Kunlar', 'По дням', 'By day'),
    'weekdays': ('Hafta kunlari', 'По дням недели', 'By weekday'),
    'weekday-dishes': ('Taomlar hafta kunlari bo‘yicha', 'Продукты по дням недели', 'Dishes by weekday'),
    'tables': ('Stollar', 'Столы', 'Tables'),
    'zones': ('Zonalar', 'Залы', 'Halls'),
    'dishes': ('Taomlar', 'Блюда', 'Dishes'),
    'abc-xyz': ('ABC/XYZ tahlil', 'ABC/XYZ анализ', 'ABC/XYZ analysis'),
    'categories': ('Kategoriyalar', 'Категории', 'Categories'),
    'employees': ('Xodimlar', 'Сотрудники', 'Employees'),
    'payment-types': ('To‘lov turlari', 'Типы оплат', 'Payment types'),
    'order-types': ('Buyurtma turlari', 'Типы заказов', 'Order types'),
    'cancellations': ('Bekor qilishlar', 'Отмены', 'Cancellations'),
    'discounts': ('Chegirmalar', 'Скидки', 'Discounts'),
    'debts': ('Qarzlar', 'Долги', 'Debts'),
    'preorders': ('Oldindan buyurtmalar', 'Предзаказы', 'Pre-orders'),
    'preorder-times': ('Oldindan buyurtma vaqti', 'Время предзаказов', 'Pre-order times'),
    'services': ('Xizmatlar', 'Услуги', 'Services'),
    'ingredients': ('Ingredientlar', 'Ингредиенты', 'Ingredients'),
    'receipts': ('Kirimlar', 'Приходы', 'Receipts'),
    'ingredient-movements': ('Ingredient harakati', 'Движение ингредиентов', 'Ingredient movements'),
    'couriers': ('Kuryerlar', 'Курьеры', 'Couriers'),
    'shifts': ('Kassa smenalari', 'Кассовые смены', 'Cash shifts'),
}

ORDER_TYPES = {'all': None, 'table': ('table', 'dine_in'), 'takeaway': ('takeaway',), 'delivery': ('delivery',)}
ORDER_TYPE_NAMES = {'table': 'В зале', 'dine_in': 'В зале', 'takeaway': 'С собой', 'delivery': 'Доставка'}
CANCEL_ACTIONS = ('delete_kitchen_item', 'cancel_kitchen_item_qty', 'order_cancelled', 'item_removed')
WEEKDAYS = ('Понедельник', 'Вторник', 'Среда', 'Четверг', 'Пятница', 'Суббота', 'Воскресенье')
# ABC: share of revenue (cumulative), XYZ: coefficient of variation of the daily (weekly) quantity.
# The limits are report settings (O14, `report_analysis.report_options`): AliPos A 80 / B 15 / C 5, X 10 / Y 25.


def local_days(start, end):
    """Every local (Tashkent) calendar day that the UTC-naive period [start, end) touches."""
    first = to_uz(start.replace(tzinfo=timezone.utc)).date()
    last = to_uz((end - timedelta(microseconds=1)).replace(tzinfo=timezone.utc)).date()
    days, day = [], first
    while day <= last:
        days.append(day)
        day += timedelta(days=1)
    return days


def abc_xyz_rows(service, orders, receipts, start, end, warnings, options=None):
    """ABC by sales share, XYZ by how steadily the dish sells from day to day (or week to week).

    O14 settings: categories, «Вариация» day|week, ABC limits A/B (C is the rest), XYZ limits X/Y."""
    from app.services.report_analysis import category_filter, report_options
    options = report_options(options)
    keep = category_filter(options, warnings)
    a, b, x, y = options['abc_a'], options['abc_b'], options['xyz_x'], options['xyz_y']
    weekly = options['variation'] == 'week'
    bucket = (lambda day: tuple(day.isocalendar())[:2]) if weekly else (lambda day: day)
    totals = service.dishes(orders, receipts, warnings, keep)
    days = list(dict.fromkeys(bucket(day) for day in local_days(start, end)))
    by_day = defaultdict(list)
    for order in orders:
        by_day[bucket(to_uz(order.closed_at).date())].append(order)
    daily = defaultdict(dict)
    for day, values in by_day.items():
        for row in service.dishes(values, receipts, set(), keep):
            daily[(row['name'], row['unit'])][day] = decimal(row['quantity']) if row['quantity'] is not None else None
    known = [r for r in totals if r['sales_amount'] is not None]
    revenue = money_sum(r['sales_amount'] for r in known)
    known.sort(key=lambda r: (-decimal(r['sales_amount']), str(r['name'] or '')))
    rows, cumulative = [], Decimal(0)
    for row in known:
        share = decimal(row['sales_amount']) / decimal(revenue) * 100 if revenue else Decimal(0)
        before = cumulative
        cumulative += share
        abc = 'A' if before < Decimal(str(a)) else 'B' if before < Decimal(str(a + b)) else 'C'
        series = daily[(row['name'], row['unit'])]
        xyz = variation = None
        if row['quantity'] is not None and None not in series.values():
            values = [float(series.get(day, 0)) for day in days]
            mean = sum(values) / len(values)
            if mean:
                variation = math.sqrt(sum((v - mean) ** 2 for v in values) / len(values)) / mean * 100
                xyz = 'X' if variation <= x else 'Y' if variation <= y else 'Z'
        rows.append({**row, 'sales_share': amount(share), 'cumulative_share': amount(cumulative), 'abc': abc,
                     'variation': None if variation is None else amount(variation), 'xyz': xyz,
                     'group': abc + (xyz or '?')})
    if len(known) != len(totals):
        warnings.add('Savdo summasi yo‘q eski taomlar ABC tahliliga kiritilmadi.')
    if any(r['xyz'] is None for r in rows):
        warnings.add('Miqdori aniq bo‘lmagan taomlarda XYZ guruhi aniqlanmadi.')
    if weekly and len(days) < 4:
        warnings.add('Hafta bo‘yicha XYZ uchun kamida 4 haftalik davr tavsiya etiladi.')
    elif not weekly and len(days) < 7:
        warnings.add('XYZ barqarorligi uchun kamida 7 kunlik davr tavsiya etiladi.')
    if weekly:
        warnings.add('Hafta bo‘yicha: davr chetidagi to‘liq bo‘lmagan haftalar ham hisobga olinadi.')
    c = round(100 - a - b, 2)
    unit = 'haftalik' if weekly else 'kunlik'
    warnings.add(f'ABC: tushumning birinchi {a:g}% i A, keyingi {b:g}% i B, qolgan {c:g}% i C. '
                 f'XYZ: {unit} miqdor o‘zgaruvchanligi {x:g}% gacha X, {y:g}% gacha Y, undan ko‘p Z.')
    return rows


def weekday_rows(orders, start, end):
    """AliPos «По дням недели»: Monday to Sunday, with how many such days the period has."""
    counts = defaultdict(int)
    for day in local_days(start, end):
        counts[day.weekday()] += 1
    groups = defaultdict(list)
    for order in orders:
        groups[to_uz(order.closed_at).weekday()].append(order)
    rows = []
    for index, name in enumerate(WEEKDAYS):
        values = groups[index]
        missing = any(o.total is None for o in values)
        sales = money_sum(o.total for o in values)
        days = counts[index]
        rows.append({'name': name, 'weekday': index + 1, 'identity': index + 1, 'days_count': days,
                     'orders_count': len(values), 'order_ids': [o.id for o in values],
                     'sales_amount': None if missing else amount(sales),
                     'average_check': None if missing else amount(decimal(sales) / len(values)) if values else '0.00',
                     'average_per_day': None if missing else amount(decimal(sales) / days) if days else '0.00'})
    return rows


class FinalReportService:
    """AliPos «Итоговый»: «По последней смене» or «По фильтру», for all orders or one order type."""

    def __init__(self, db):
        self.db = db

    async def bounded(self, statement):
        rows = (await self.db.scalars(statement.limit(MAX_ROWS + 1))).all()
        if len(rows) > MAX_ROWS:
            raise HTTPException(413, 'Hisobot juda katta. Davrni toraytiring.')
        return rows

    async def period(self, rid, mode, from_at, to_at, shift_number=None):
        """(start, end, shift): «По фильтру» is a period; «По сменам» one shift — the open one unless a number is given."""
        if mode == 'filter':
            if not from_at or not to_at:
                raise HTTPException(422, 'Filtr uchun davrning ikkala chegarasi kerak')
            return (*report_period(from_at=from_at, to_at=to_at), None)
        if mode != 'shift':
            raise HTTPException(400, 'Noma’lum rejim')
        from app.services.report_shifts import shift_period
        return await shift_period(self.db, rid, shift_number)

    async def build(self, restaurant_id, user, mode='shift', from_at=None, to_at=None, order_type='all', shift_number=None):
        from app.services.report_catalog import ReportCatalogService, payment_method_of
        from app.services.report_shifts import public
        if order_type not in ORDER_TYPES:
            raise HTTPException(400, 'Noma’lum buyurtma turi')
        rid = scope(user, restaurant_id)
        start, end, shift = await self.period(rid, mode, from_at, to_at, shift_number)
        closed_shift = shift is not None and not shift['is_open']
        await ensure_sqlite_snapshot(self.db)
        types = ORDER_TYPES[order_type]
        warnings, notes = set(), set()
        paid = [Order.restaurant_id == rid, Order.is_paid == True, Order.status != OrderStatus.CANCELLED,
                Order.closed_at >= start, Order.closed_at < end]
        open_filters = [Order.restaurant_id == rid, Order.is_paid == False,
                        Order.status.notin_([OrderStatus.PAID, OrderStatus.CANCELLED]), Order.items.any()]
        if types:
            paid.append(Order.order_type.in_(types))
            open_filters.append(Order.order_type.in_(types))
        orders = await self.bounded(select(Order).where(*paid).options(selectinload(Order.items)).order_by(Order.id))
        open_orders = await self.bounded(select(Order).where(*open_filters)
                                         .options(load_only(Order.id, Order.total)).order_by(Order.id))
        archived = await self.bounded(select(ReceiptArchive).where(
            ReceiptArchive.restaurant_id == rid, ReceiptArchive.receipt_type == 'final_bill',
            ReceiptArchive.order_id.in_([o.id for o in orders] or [0])).order_by(ReceiptArchive.id))
        receipts = {r.order_id: r for r in archived}

        def total(field, rows=orders):
            return None if any(getattr(o, field) is None for o in rows) else amount(money_sum(getattr(o, field) for o in rows))

        missing_sales = any(o.total is None for o in orders)
        sales = money_sum(o.total for o in orders)
        if missing_sales or any(getattr(o, f) is None for o in orders for f in ('cash_amount', 'card_amount', 'click_amount')):
            warnings.add('Ayrim eski moliyaviy summalar yo‘q. Tegishli jami nol deb ko‘rsatilmaydi.')
        delivery = [o for o in orders if o.delivery_fee_mode]
        service = [o for o in orders if not o.delivery_fee_mode]

        cancel_query = select(AuditLog).where(AuditLog.restaurant_id == rid, AuditLog.created_at >= start,
                                              AuditLog.created_at < end, AuditLog.action.in_(CANCEL_ACTIONS))
        cancels = await self.bounded(cancel_query.order_by(AuditLog.id))
        if types:
            ids = {str(i) for i in (await self.db.scalars(select(Order.id).where(
                Order.restaurant_id == rid, Order.order_type.in_(types)))).all()}
            cancels = [c for c in cancels if str((c.details or {}).get('order_id') or c.entity_id) in ids]
        cancelled = [(c.details or {}).get('amount') for c in cancels]
        if any(value is None for value in cancelled):
            warnings.add('Ayrim eski bekor qilishlarda summa qayd etilmagan; bekor summasi to‘liq emas.')

        # «Внесение/Расходы» are entered when a shift closes, so the open shift has none yet.
        if mode == 'shift':
            shifts = [shift['record']] if closed_shift else []
        else:
            shifts = await self.bounded(select(ShiftReport).where(
                ShiftReport.restaurant_id == rid, ShiftReport.report_type == 'z_report', ShiftReport.is_closed == True,
                ShiftReport.closed_at >= start, ShiftReport.closed_at < end).order_by(ShiftReport.id))
        if types:
            notes.add('Kassaga kirim va xarajatlar smena bo‘yicha kiritiladi; buyurtma turiga ajratilmaydi.')
        if shift is not None and shift['is_open']:
            notes.add('Kassaga kirim va xarajatlar smena yopilganda kiritiladi; ochiq smenada ular hali yo‘q.')
        else:
            notes.add('«Ochiq buyurtmalar» — hozir ochiq turgan hisoblar (o‘tgan davr uchun tarixi saqlanmaydi).')

        # What the drawer took in, counted as the X/Z report counts it: cash of the closed bills, prepayments taken
        # (less returned) and debts paid off in the period. That money is not split by order type.
        received = None
        if not types and all(o.cash_amount is not None for o in orders):
            from app.core.deposits import extra_cash_in_range
            extra = await extra_cash_in_range(self.db, rid, start, end)
            received = amount(money_sum([*(o.cash_amount for o in orders), *extra]))

        catalog = ReportCatalogService(self.db)
        dishes = catalog.dishes(orders, receipts, warnings)
        top = sorted((r for r in dishes if r['sales_amount'] is not None),
                     key=lambda r: (-decimal(r['sales_amount']), str(r['name'] or '')))[:5]
        types_rows = defaultdict(list)
        for order in orders:
            types_rows[ORDER_TYPE_NAMES.get(order.order_type, order.order_type or '—')].append(order)

        return {
            'report_type': 'final', 'title': TITLES['final'][1], 'mode': mode, 'order_type': order_type,
            'shift': public(shift) if shift else None,
            'period': {'start': stamp(start), 'end': stamp(end), 'timezone': 'Asia/Tashkent', 'bounds': '[start,end)'},
            'tiles': {
                'open_orders_count': len(open_orders), 'open_orders_amount': total('total', open_orders),
                'cash_amount': total('cash_amount'), 'card_amount': total('card_amount'),
                'click_amount': total('click_amount'), 'debt_amount': total('debt_amount'),
                'advance_amount': total('advance_amount'), 'received_cash_amount': received,
                'orders_count': len(orders), 'sales_amount': None if missing_sales else amount(sales),
                'guests_count': sum(o.guest_count or 0 for o in orders),
                'average_check': None if missing_sales else amount(decimal(sales) / len(orders)) if orders else '0.00',
                'cash_in_amount': amount(money_sum(s.other_cash_in for s in shifts)),
                'cash_out_amount': amount(money_sum(s.other_cash_out for s in shifts)),
                'delivery_amount': total('service_fee_amount', delivery),
                'service_amount': total('service_fee_amount', service),
                'discount_amount': total('discount'),
                'cancelled_count': len(cancels),
                'cancelled_amount': amount(money_sum(v for v in cancelled if v is not None)),
            },
            'payments': [{'id': o.id, 'order_ids': [o.id], 'name': o.order_number, 'time': stamp(o.closed_at),
                          'order_type': ORDER_TYPE_NAMES.get(o.order_type, o.order_type), 'method': payment_method_of(o),
                          'sales_amount': amount(o.total)} for o in orders],
            'top_dishes': top,
            'order_types': [{'name': name, 'orders_count': len(values), 'order_ids': [o.id for o in values],
                             'sales_amount': None if any(o.total is None for o in values) else amount(money_sum(o.total for o in values))}
                            for name, values in types_rows.items()],
            'shift_ids': [s.id for s in shifts],
            'warnings': sorted(warnings), 'notes': sorted(notes), 'data_status': 'partial' if warnings else 'complete',
            'updated_at': stamp(datetime.now(timezone.utc)),
        }


# --- «Печатать»: plain text for the receipt printer -------------------------------------------------------------

def _money(value):
    if value is None:
        return '—'
    number = decimal(value)
    text = f'{abs(number):,.2f}'.replace(',', ' ')
    if text.endswith('.00'):
        text = text[:-3]
    return ('-' if number < 0 else '') + text


def _line(left, right, width):
    left, right = str(left or '—'), str(right)
    room = width - len(right) - 1
    if room < 4:
        return f'{left[:width]}\n{right.rjust(width)}'
    return left[:room].ljust(room) + ' ' + right


def _quantity(row):
    value = row.get('quantity')
    if value is None:
        return None
    number = decimal(value)
    text = format(number.normalize(), 'f') if number != number.to_integral() else str(int(number))
    unit = {'dona': 'шт.', 'kg': 'кг', 'g': 'г', 'l': 'л'}.get(row.get('unit'), row.get('unit') or '')
    return f'{text} {unit}'.strip()


def _header(title, restaurant_name, start, end, width):
    sep = '=' * width
    period = f'{format_uz(start)} — {format_uz(end)}'
    dates = [period] if len(period) <= width else [f'{format_uz(start)} —', format_uz(end)]
    return [sep, (restaurant_name or '').center(width).rstrip(), title.upper().center(width).rstrip(),
            *(line.center(width).rstrip() for line in dates), sep]


def _footer(warnings, width):
    printed = f'Напечатано: {format_uz(datetime.now(timezone.utc))}'
    lines = ['-' * width, *([printed] if len(printed) <= width else ['Напечатано:', format_uz(datetime.now(timezone.utc))])]
    if warnings:
        lines.append('* Неполные данные'[:width])
    return lines + ['', '']


def catalog_report_text(result, restaurant_name, start, end, width):
    """One line per row: name, then quantity or count, then the amount; totals at the end."""
    kind = result['report_type']
    lines = _header(TITLES.get(kind, (kind,) * 3)[1], restaurant_name, start, end, width)
    settings, chosen = result.get('settings') or {}, []
    if kind == 'abc-xyz' and settings:
        chosen.append(f"A {settings['abc_a']:g} / B {settings['abc_b']:g} / C {settings['abc_c']:g}")
        chosen.append(f"X {settings['xyz_x']:g} / Y {settings['xyz_y']:g} · {'неделя' if settings['variation'] == 'week' else 'день'}")
    if kind == 'weekday-dishes':
        chosen.append(f"{result.get('weekday_name') or 'Все дни'} · дней: {result.get('days_count')}")
    if settings.get('categories'):
        chosen.append('Категории: ' + ', '.join(settings['categories']))
    if chosen:
        lines += [line[:width] for line in chosen] + ['-' * width]
    rows = result['rows']
    if result.get('data_status') == 'not_used':
        lines.append('Не используется')
    for row in rows:
        name = row.get('name') or row.get('dish_name') or '—'
        if kind == 'abc-xyz':
            name = f"[{row.get('group')}] {name}"
        if row.get('status') == 'cancelled':
            name = f'[Отменён] {name}'
        value = row.get('sales_amount')
        for key in ('received_amount', 'amount', 'cancelled_amount', 'discount_amount', 'closing_amount'):
            if value is None and row.get(key) is not None:
                value = row[key]
        lines.append(_line(name, _money(value), width))
        detail = _quantity(row)
        if detail is None and row.get('orders_count') is not None:
            detail = f"{row['orders_count']} зак."
        if kind == 'weekdays':
            detail = f"{row['orders_count']} зак. · {row['days_count']} дн. · ср. {_money(row['average_per_day'])}"
        if kind == 'weekday-dishes':
            detail = f"{row['quantity']} шт. · ср. в день {_money(row['average_per_day'])}"
        if detail:
            lines.append(f'  {detail}'[:width])
        if kind == 'weekday-dishes':
            for label in result.get('intervals') or []:
                if row.get(label) not in (None, '0.00'):
                    lines.append(_line(f'  {label}', _money(row[label]), width))
    if not rows and result.get('data_status') != 'not_used':
        lines.append('Нет данных')
    totals = result.get('totals') or {}
    if totals:
        lines.append('-' * width)
        for key, label in (('orders_count', 'Заказов'), ('sales_amount', 'Сумма'), ('average_check', 'Средний чек'),
                           ('item_sales_amount', 'Сумма блюд'), ('received_amount', 'Получено'),
                           ('discount_amount', 'Скидки'), ('cancelled_count', 'Отменено'), ('debt_count', 'В долг')):
            if key in totals:
                value = totals[key] if key in ('orders_count', 'cancelled_count', 'debt_count') else _money(totals[key])
                lines.append(_line(label, value, width))
    return '\n'.join(lines + _footer(result.get('warnings'), width))


def final_report_text(result, restaurant_name, start, end, width):
    tiles = result['tiles']
    type_name = {'all': 'Все заказы', 'table': 'В зале', 'takeaway': 'С собой', 'delivery': 'Доставка'}[result['order_type']]
    mode = 'По последней смене' if result['mode'] == 'shift' else 'По фильтру'
    lines = _header(TITLES['final'][1], restaurant_name, start, end, width)
    shift = result.get('shift')
    if shift:
        mode = f"Смена №{shift['number']}" + (' (открыта)' if shift['is_open'] else '')
    lines += [mode[:width], type_name[:width], '-' * width]
    for key, label in (('sales_amount', 'Выручка'), ('orders_count', 'Количество заказов'),
                       ('average_check', 'Средний чек'), ('cash_amount', 'Наличные'), ('card_amount', 'Карта'),
                       ('click_amount', 'Click/Payme'), ('debt_amount', 'В долг'), ('advance_amount', 'Из аванса'),
                       ('received_cash_amount', 'Нал. в кассу'), ('cash_in_amount', 'Внесение'),
                       ('cash_out_amount', 'Расходы'), ('service_amount', 'Обслуживание'),
                       ('delivery_amount', 'Доставка'), ('discount_amount', 'Скидки'),
                       ('cancelled_amount', 'Отмены'), ('open_orders_amount', 'Открытые заказы')):
        if key == 'received_cash_amount' and tiles.get(key) is None:
            continue
        value = tiles[key] if key == 'orders_count' else _money(tiles[key])
        lines.append(_line(label, value, width))
    lines.append(_line('Открытых заказов', tiles['open_orders_count'], width))
    lines.append(_line('Гостей', tiles.get('guests_count', '—'), width))
    if result['top_dishes']:
        lines += ['-' * width, 'ТОП-5 БЛЮД']
        for row in result['top_dishes']:
            lines.append(_line(row['name'], _money(row['sales_amount']), width))
            if _quantity(row):
                lines.append(f'  {_quantity(row)}'[:width])
    if result['order_types']:
        lines += ['-' * width, 'ТИПЫ ЗАКАЗОВ']
        for row in result['order_types']:
            lines.append(_line(f"{row['name']} ({row['orders_count']})", _money(row['sales_amount']), width))
    return '\n'.join(lines + _footer(result.get('warnings'), width))


async def print_report_text(db, restaurant_id, text):
    """Queue the text to the receipt (customer) printer, as the shift report does."""
    from app.core.printer_queue import enqueue_print_job, wake_printer_worker
    from app.core.printer_service import printer_options
    from app.models.restaurant import RestaurantSettings
    settings = await db.scalar(select(RestaurantSettings).where(RestaurantSettings.restaurant_id == restaurant_id))
    printer = (getattr(settings, 'printer_customer_name', None) or 'XP-Q80A').strip()
    job = await enqueue_print_job(db, restaurant_id=restaurant_id, order_id=None, ticket_type='kassa',
                                  printer_name=printer, raw_text=text,
                                  options={**printer_options(settings), 'cut_paper': True})
    await db.commit()
    wake_printer_worker()
    return {'success': True, 'job_id': job.id, 'status': 'queued', 'printer': printer,
            'message': f'Hisobot {printer} printeri navbatiga qo‘shildi'}


async def report_width(db, restaurant_id):
    from app.core.printer_service import printer_options, receipt_columns
    from app.models.restaurant import RestaurantSettings
    settings = await db.scalar(select(RestaurantSettings).where(RestaurantSettings.restaurant_id == restaurant_id))
    options = printer_options(settings)
    return receipt_columns(getattr(settings, 'printer_paper_width', None) or 80, options['font_size'], options['char_spacing'])
