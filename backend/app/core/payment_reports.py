"""Bounded payment details and consistent SQLite report snapshots."""
import csv
import os
from pathlib import Path
import tempfile
from sqlalchemy import select, func, and_, or_, case, cast, collate, String, text
from fastapi import HTTPException
from starlette.background import BackgroundTask
from starlette.responses import FileResponse
from app.models import Order, Table, User
from app.models.order import OrderStatus
from app.core.timeutil import format_uz


async def ensure_sqlite_snapshot(db):
    if db.bind.dialect.name == 'sqlite':
        connection = await db.connection()
        raw = await connection.get_raw_connection()
        # aiosqlite's legacy mode does not begin a snapshot for SELECT alone.
        if not raw.driver_connection.in_transaction:
            await db.execute(text('BEGIN'))


def report_scope(restaurant_id, waiter_id, current_user):
    role = getattr(current_user.role, 'value', current_user.role)
    if role != 'developer':
        restaurant_id = current_user.restaurant_id
    if role == 'waiter':
        waiter_id = current_user.id
    return restaurant_id, waiter_id


def queries(db, restaurant_id, waiter_id, start_utc, end_utc, search='', waiter_search='', strict_closed=False):
    table_name = case((Table.number.is_not(None), func.trim(
        func.coalesce(func.nullif(Order.hall_name, ''), Table.room, '') + ' #' + cast(Table.number, String))),
        else_=func.coalesce(Order.order_type, 'Olib ketish'))
    waiter_name = func.coalesce(func.nullif(Order.waiter_name_snapshot, ''), func.nullif(User.full_name, ''), func.nullif(User.username, ''), '—')
    historical_identity = func.coalesce(Order.historical_waiter_id, Order.waiter_id)
    filters = [Order.restaurant_id == restaurant_id, Order.is_paid == True,
        Order.status != OrderStatus.CANCELLED,
        (Order.closed_at if strict_closed else func.coalesce(Order.closed_at, Order.created_at)) >= start_utc,
        (Order.closed_at if strict_closed else func.coalesce(Order.closed_at, Order.created_at)) < end_utc]
    if waiter_id:
        filters.append(historical_identity == waiter_id)
    # PostgreSQL's lower() follows the database locale; pg_c_utf8 (PostgreSQL 17+) lowers Cyrillic everywhere.
    lower = func.unicode_casefold if db.bind.dialect.name == 'sqlite' else (lambda value: func.lower(collate(value, 'pg_c_utf8')))
    def contains(expression, value):
        term = value.strip().casefold().replace('!', '!!').replace('%', '!%').replace('_', '!_')
        return lower(expression).like('%' + term + '%', escape='!')
    if search.strip():
        filters.append(or_(contains(table_name, search), contains(Order.order_number, search)))
    if waiter_search.strip():
        filters.append(contains(waiter_name, waiter_search))

    def joined(statement):
        return statement.select_from(Order).outerjoin(Table, and_(Order.table_id == Table.id,
            Table.restaurant_id == Order.restaurant_id)).outerjoin(User, and_(Order.waiter_id == User.id,
            User.restaurant_id == Order.restaurant_id)).where(*filters)
    aggregate = select(func.count(Order.id).label('orders_count'), *[
        func.coalesce(func.sum(getattr(Order, column)), 0).label(label) for column, label in (
            ('total', 'total_revenue'), ('cash_amount', 'total_cash'), ('card_amount', 'total_card'),
            ('click_amount', 'total_click'), ('debt_amount', 'total_debt'),
            ('advance_amount', 'total_advance'),
            ('waiter_share_amount', 'total_waiter_earnings'))])
    aggregate = joined(aggregate) if search.strip() or waiter_search.strip() else aggregate.where(*filters)
    details = joined(select(Order.id.label('order_id'), Order.order_number,
        table_name.label('table_name'), waiter_name.label('waiter_name'), historical_identity.label('waiter_id'),
        Order.cash_amount, Order.card_amount, Order.click_amount, Order.debt_amount, Order.advance_amount,
        Order.created_at, Order.closed_at, Order.total, Order.waiter_share_amount.label('waiter_earning'),
        Order.status, Order.is_paid))
    return aggregate, details


def report_row(row):
    result = dict(row._mapping)
    for name in ('cash_amount', 'card_amount', 'click_amount', 'debt_amount', 'advance_amount', 'total', 'waiter_earning'):
        result[name] = float(result[name] or 0)
    result['created_at'] = format_uz(row.created_at, '%d.%m.%Y %H:%M')
    result['closed_at'] = format_uz(row.closed_at, '%d.%m.%Y %H:%M') if row.closed_at else 'Hali yopilmagan'
    result['status'] = getattr(row.status, 'value', row.status)
    result['is_paid'] = bool(row.is_paid)
    return result


async def payment_page(db, restaurant_id, waiter_id, start_utc, end_utc,
                       search='', waiter_search='', limit=50, before_id=None, strict_closed=False):
    await ensure_sqlite_snapshot(db)
    aggregate, details = queries(db, restaurant_id, waiter_id, start_utc, end_utc, search, waiter_search, strict_closed=strict_closed)
    totals = dict((await db.execute(aggregate)).one()._mapping)
    if before_id is not None:
        details = details.where(Order.id < before_id)
    fetched = (await db.execute(details.order_by(Order.id.desc()).limit(limit+1))).all()
    rows = [report_row(row) for row in fetched[:limit]]
    from app.core.deposits import extra_cash_in_range
    whole_restaurant = not (waiter_id or search.strip() or waiter_search.strip())
    deposit_cash, debt_collections = await extra_cash_in_range(db, restaurant_id, start_utc, end_utc) if whole_restaurant else (0, 0)
    return {**{name: round(float(value or 0), 2) for name, value in totals.items() if name != 'orders_count'},
        'orders_count': int(totals['orders_count']), 'rows': rows, 'limit': limit,
        'next_cursor': rows[-1]['order_id'] if len(fetched) > limit else None,
        'deposit_cash': deposit_cash, 'debt_collections': debt_collections,
        'cash_drawer_scope': 'restaurant_day' if whole_restaurant else 'filtered_sales',
        'total_cash_in_drawer': round(float(totals['total_cash'])+deposit_cash+debt_collections, 2)}


def csv_text(value):
    value = str(value or '')
    if value.startswith(('\t', '\r', '\n')) or value.lstrip().startswith(('=', '+', '-', '@')):
        return "'" + value
    return value


async def payment_csv(db, restaurant_id, waiter_id, start_utc, end_utc, search='', waiter_search='', strict_closed=False):
    await ensure_sqlite_snapshot(db)
    aggregate, details = queries(db, restaurant_id, waiter_id, start_utc, end_utc, search, waiter_search, strict_closed=strict_closed)
    count = (await db.execute(aggregate)).one().orders_count
    if count > 100000:
        raise HTTPException(413, 'Eksport 100 000 chekdan oshmasin. Sana yoki qidiruvni toraytiring.')
    from app.core.disk_utils import ensure_disk_space
    ensure_disk_space(100, tempfile.gettempdir())
    path = None
    try:
        with tempfile.NamedTemporaryFile(mode='w', encoding='utf-8-sig', newline='',
                prefix='restaron_payment_export_', suffix='.csv', delete=False) as output:
            path = Path(output.name)
            writer = csv.writer(output)
            writer.writerow(['Chek', 'Stol', 'Ofitsiant', 'Naqd', 'Karta', 'Click', 'Nasiya',
                             'Avans', 'Jami', 'Ofitsiant ulushi', 'Ochildi', 'Yopildi'])
            cursor = None
            while True:
                query = details if cursor is None else details.where(Order.id < cursor)
                rows = (await db.execute(query.order_by(Order.id.desc()).limit(1000))).all()
                if not rows:
                    break
                for row in rows:
                    values = report_row(row)
                    writer.writerow([csv_text(values[key]) for key in ('order_number', 'table_name', 'waiter_name')] +
                        [values[key] for key in ('cash_amount', 'card_amount', 'click_amount', 'debt_amount',
                                                'advance_amount', 'total', 'waiter_earning')] +
                        [values['created_at'], values['closed_at']])
                cursor = rows[-1].order_id
        return FileResponse(path, filename='restaron-payments.csv', media_type='text/csv; charset=utf-8',
            headers={'Cache-Control': 'no-store'}, background=BackgroundTask(os.unlink, path))
    except BaseException:
        if path is not None:
            path.unlink(missing_ok=True)
        raise
