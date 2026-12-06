"""O14: «Продукты по дням недели» (dishes × time intervals) and the ABC/XYZ settings."""
from datetime import datetime, timedelta, timezone
import itertools

import pytest
from sqlalchemy import select

from test_audit_regressions import env
from app.core.database import AsyncSessionLocal
from app.models import Order, OrderItem, PrintJob, ReceiptArchive

pytestmark = pytest.mark.anyio
# Order numbers fit the 20-character column, which PostgreSQL enforces and SQLite does not.
_numbers = itertools.count(1)
# Tashkent is UTC+5. Monday 16 Nov 2026 00:00 local = 15 Nov 19:00 UTC.
MONDAY = datetime(2026, 11, 15, 19, 0, tzinfo=timezone.utc)
WEEK = '&from_at=2026-11-15T19:00:00Z&to_at=2026-11-22T19:00:00Z'
TWO_WEEKS = '&from_at=2026-11-15T19:00:00Z&to_at=2026-11-29T19:00:00Z'


def local(day, hour, minute=0):
    """Day 0 = Monday 16 Nov; the time is Tashkent local."""
    return MONDAY + timedelta(days=day, hours=hour, minutes=minute)


async def sale(rid, lines, closed=None):
    """A paid order; lines are (name, category, quantity, price, ordered_at)."""
    closed = closed or max(line[4] for line in lines) + timedelta(minutes=30)
    total = sum(q * p for _, _, q, p, _ in lines)
    async with AsyncSessionLocal() as db:
        order = Order(restaurant_id=rid, order_number=f'O14-{next(_numbers)}', waiter_id=rid + 1,
                      status='paid', is_paid=True, total=total, subtotal=total, order_type='table', cash_amount=total,
                      card_amount=0, click_amount=0, debt_amount=0, discount=0, service_fee_amount=0,
                      closed_at=closed, created_at=min(line[4] for line in lines))
        db.add(order)
        await db.flush()
        for name, category, quantity, price, ordered in lines:
            db.add(OrderItem(order_id=order.id, menu_item_id=rid, name_snapshot=name, category_name_snapshot=category,
                             quantity=quantity, unit_price=price, total_price=quantity * price, created_at=ordered))
        db.add(ReceiptArchive(restaurant_id=rid, order_id=order.id, receipt_number=f'R14-{order.id}', receipt_type='final_bill',
                              items_json=[{'name': n, 'category_name': c, 'quantity': q, 'total_price': q * p, 'unit': 'dona',
                                           'is_weighted': False} for n, c, q, p, _ in lines]))
        await db.commit()


async def last_print(rid):
    async with AsyncSessionLocal() as db:
        return (await db.scalars(select(PrintJob.raw_text).where(PrintJob.restaurant_id == rid, PrintJob.order_id.is_(None))
                                 .order_by(PrintJob.id.desc()).limit(1))).one()


async def test_dishes_by_weekday_and_time_interval(env):
    rid, req, _ = env
    await sale(rid, [('Osh', 'Taomlar', 2, 10000, local(0, 12, 30)), ('Choy', 'Ichimlik', 1, 5000, local(0, 12, 40))])
    await sale(rid, [('Osh', 'Taomlar', 4, 10000, local(7, 13, 10))])      # the next Monday
    await sale(rid, [('Osh', 'Taomlar', 10, 10000, local(1, 12, 10))])     # a Tuesday

    catalog = {r['type']: r for r in (await req('GET', '/stats/report-catalog')).json()}
    assert catalog['weekday-dishes']['titles']['ru'] == 'Продукты по дням недели'

    path = f'/stats/reports/weekday-dishes?restaurant_id={rid}' + TWO_WEEKS
    monday = await req('GET', path + '&weekday=1', role='cashier')
    assert monday.status_code == 200, monday.text
    body = monday.json()
    assert (body['weekday_name'], body['days_count']) == ('Понедельник', 2)
    assert body['intervals'] == ['12:00–13:00', '13:00–14:00']
    rows = {r['name']: r for r in body['rows']}
    assert (rows['Osh']['12:00–13:00'], rows['Osh']['13:00–14:00'], rows['Osh']['average_per_day']) == ('1.00', '2.00', '3.00')
    assert (rows['Osh']['quantity'], rows['Osh']['category'], rows['Osh']['sales_amount']) == ('6', 'Taomlar', '60000.00')
    assert (rows['Choy']['12:00–13:00'], rows['Choy']['13:00–14:00']) == ('0.50', '0.00')
    assert body['totals']['12:00–13:00'] == '1.50' and body['totals']['orders_count'] == 2
    assert body['settings'] == {'categories': [], 'weekday': 1, 'interval_hours': 1}

    food = (await req('GET', path + '&weekday=1&category=Taomlar')).json()
    assert [r['name'] for r in food['rows']] == ['Osh'] and food['totals']['item_sales_amount'] == '60000.00'
    wide = (await req('GET', path + '&weekday=1&interval_hours=2')).json()
    assert wide['intervals'] == ['12:00–14:00'] and wide['rows'][0]['12:00–14:00'] in ('3.00', '0.50')
    every = (await req('GET', path)).json()
    osh = next(r for r in every['rows'] if r['name'] == 'Osh')
    assert (every['days_count'], every['weekday_name'], osh['quantity'], osh['12:00–13:00']) == (14, None, '16', '0.86')

    for bad in ('&interval_hours=5', '&weekday=8', '&variation=month', '&abc_a=90&abc_b=20', '&xyz_x=30&xyz_y=20'):
        assert (await req('GET', path + bad)).status_code == 422, bad

    printed = await req('POST', f'/stats/reports/weekday-dishes/print?restaurant_id={rid}&weekday=1' + TWO_WEEKS)
    assert printed.status_code == 200, printed.text
    text = await last_print(rid)
    assert 'ПРОДУКТЫ ПО ДНЯМ НЕДЕЛИ' in text and 'Понедельник' in text and '12:00–13:00' in text
    assert all(len(line) <= 48 for line in text.splitlines())
    exported = await req('GET', f'/stats/reports/weekday-dishes/export?restaurant_id={rid}&format=csv&weekday=1' + TWO_WEEKS)
    assert exported.status_code == 200 and '13:00–14:00' in exported.text and 'Kategoriya' in exported.text


async def test_abc_xyz_settings_categories_limits_and_weeks(env):
    rid, req, _ = env
    for day in range(7):
        await sale(rid, [('Osh', 'Taomlar', 2, 10000, local(day, 12))])
    await sale(rid, [('Kabob', 'Taomlar', 1, 30000, local(0, 13)), ('Choy', 'Ichimlik', 1, 5000, local(0, 13))])
    await sale(rid, [('Choy', 'Ichimlik', 1, 5000, local(1, 13))])
    path = f'/stats/reports/abc-xyz?restaurant_id={rid}' + WEEK

    default = (await req('GET', path)).json()
    assert {r['name']: r['group'] for r in default['rows']} == {'Osh': 'AX', 'Kabob': 'AZ', 'Choy': 'BZ'}
    assert default['settings'] == {'categories': [], 'variation': 'day', 'abc_a': 80.0, 'abc_b': 15.0,
                                   'xyz_x': 10.0, 'xyz_y': 25.0, 'abc_c': 5.0}
    assert {r['name']: r['category'] for r in default['rows']} == {'Osh': 'Taomlar', 'Kabob': 'Taomlar', 'Choy': 'Ichimlik'}

    strict = (await req('GET', path + '&abc_a=70&abc_b=20')).json()
    assert {r['name']: r['abc'] for r in strict['rows']} == {'Osh': 'A', 'Kabob': 'B', 'Choy': 'C'}
    assert strict['settings']['abc_c'] == 10.0
    assert any('70% i A' in w for w in strict['warnings'])

    food = (await req('GET', path + '&category=Taomlar')).json()
    rows = {r['name']: r for r in food['rows']}
    assert set(rows) == {'Osh', 'Kabob'} and rows['Osh']['sales_share'] == '82.35' and rows['Kabob']['abc'] == 'B'
    assert food['totals']['orders_count'] == 8 and food['totals']['item_sales_amount'] == '170000.00'
    assert (await req('GET', path + '&category=Taomlar&category=Ichimlik')).json()['totals']['orders_count'] == 9

    loose = (await req('GET', path + '&xyz_x=1&xyz_y=500')).json()
    assert {r['name']: r['xyz'] for r in loose['rows']} == {'Osh': 'X', 'Kabob': 'Y', 'Choy': 'Y'}

    weekly = (await req('GET', f'/stats/reports/abc-xyz?restaurant_id={rid}&variation=week' + TWO_WEEKS)).json()
    weeks = {r['name']: r for r in weekly['rows']}
    assert (weeks['Osh']['variation'], weeks['Osh']['xyz']) == ('100.00', 'Z')   # 14 portions, then none
    assert any('4 haftalik' in w for w in weekly['warnings']) and weekly['settings']['variation'] == 'week'

    printed = await req('POST', f'/stats/reports/abc-xyz/print?restaurant_id={rid}&abc_a=70&abc_b=20&category=Taomlar' + WEEK)
    assert printed.status_code == 200, printed.text
    text = await last_print(rid)
    assert 'A 70 / B 20 / C 10' in text and 'Категории: Taomlar' in text and '[AX] Osh' in text
