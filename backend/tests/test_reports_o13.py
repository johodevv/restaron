"""O13: «Итоговый» by shift number with «Гостей»; «По заказам» with shift, payment method and status (cancelled too)."""
from datetime import datetime, timedelta, timezone
import itertools

import pytest

from test_audit_regressions import env
from app.core.database import AsyncSessionLocal
from app.models import Order, OrderItem
from app.models.audit_log import AuditLog
from app.models.receipt import ShiftReport

pytestmark = pytest.mark.anyio
# Order numbers fit the 20-character column, which PostgreSQL enforces and SQLite does not.
_numbers = itertools.count(1)
NOW = datetime.now(timezone.utc).replace(microsecond=0)


@pytest.fixture(autouse=True)
def fresh_clock():
    """Read the clock when each test starts, not at import. Orders the API creates carry the real time and must fall
    inside the test's own period, even when a long or paused run reaches this file hours after it was imported."""
    global NOW
    NOW = datetime.now(timezone.utc).replace(microsecond=0)


def at(hours):
    return NOW - timedelta(hours=hours)


def iso(value):
    return value.strftime('%Y-%m-%dT%H:%M:%SZ')


async def paid(rid, when, total, guests=1, cash=None, card=0, debt=0, number=None):
    """A paid historical order closed at `when`."""
    async with AsyncSessionLocal() as db:
        order = Order(restaurant_id=rid, order_number=number or f'O13-{next(_numbers)}', waiter_id=rid + 1,
                      status='paid', is_paid=True, total=total, subtotal=total, order_type='table', guest_count=guests,
                      cash_amount=total - card - debt if cash is None else cash, card_amount=card, click_amount=0,
                      debt_amount=debt, discount=0, service_fee_amount=0, closed_at=when, created_at=when - timedelta(minutes=40))
        db.add(order)
        await db.flush()
        db.add(OrderItem(order_id=order.id, menu_item_id=rid, name_snapshot='Osh', quantity=1, unit_price=total, total_price=total))
        await db.commit()
        return order.id


async def z_report(rid, number, opened, closed, cash_in=0, cashier=None):
    async with AsyncSessionLocal() as db:
        shift = ShiftReport(restaurant_id=rid, shift_number=number, report_type='z_report', is_closed=True,
                            opened_at=opened, closed_at=closed, other_cash_in=cash_in, other_cash_out=0)
        db.add(shift)
        await db.flush()
        if cashier:
            db.add(AuditLog(restaurant_id=rid, action='shift_closed', entity_type='shift_report', entity_id=str(shift.id),
                            user_name=cashier, details={'shift_number': number}))
        await db.commit()


async def two_closed_shifts(rid):
    """Shift 1: 20h..12h ago, shift 2: 12h..6h ago, shift 3 open since then."""
    await z_report(rid, 1, at(20), at(12), cash_in=5000, cashier='Kassir Aziza')
    await z_report(rid, 2, at(12), at(6), cashier='Kassir Bobur')


async def test_kitchen_cancellations_follow_selected_shift_boundaries(env):
    from urllib.parse import urlencode
    rid, req, _ = env
    opened = datetime(2026, 12, 5, 18, tzinfo=timezone.utc)
    closed = datetime(2026, 12, 6, 7, tzinfo=timezone.utc)
    await z_report(rid, 1, opened, closed)
    async with AsyncSessionLocal() as db:
        for name, moment in [('before', opened-timedelta(microseconds=1)), ('first', opened),
                             ('last', closed-timedelta(microseconds=1)), ('next', closed)]:
            db.add(AuditLog(restaurant_id=rid, user_id=rid+1, user_role='waiter', user_name=name,
                           action='cancel_kitchen_item_qty', created_at=moment, details={'cancelled_qty': 1}))
        await db.commit()
    response = await req('GET', f'/stats/report-shifts?restaurant_id={rid}')
    shift = next(row for row in response.json() if row['number'] == 1)
    query = urlencode({'restaurant_id': rid, 'from_at': shift['opened_at'], 'to_at': shift['closed_at']})
    feed = await req('GET', '/audit-logs/kitchen-cancellations?' + query)
    assert feed.status_code == 200, feed.text
    assert [row['user_name'] for row in feed.json()] == ['last', 'first']


async def test_shift_picker_and_final_report_by_shift_number(env):
    rid, req, create = env
    await paid(rid, at(15), 30000, guests=3)
    await paid(rid, at(14), 10000, guests=2)
    await paid(rid, at(8), 50000, guests=4, card=20000)
    await two_closed_shifts(rid)
    order = await create([{'menu_item_id': rid, 'quantity': 1}])
    assert (await req('POST', f"/orders/{order['id']}/checkout", {'payment_method': 'cash'}, 'cashier')).status_code == 200

    shifts = await req('GET', f'/stats/report-shifts?restaurant_id={rid}', role='cashier')
    assert shifts.status_code == 200, shifts.text
    listed = shifts.json()
    assert [(s['number'], s['is_open']) for s in listed] == [(3, True), (2, False), (1, False)]
    assert (listed[1]['cashier'], listed[2]['cashier']) == ('Kassir Bobur', 'Kassir Aziza')
    assert listed[0]['closed_at'] is None and listed[0]['opened_at'] == listed[1]['closed_at']
    assert [s['number'] for s in (await req('GET', f'/stats/report-shifts?restaurant_id={rid}&limit=2')).json()] == [3, 2]
    assert (await req('GET', f'/stats/report-shifts?restaurant_id={rid}', role='waiter')).status_code == 403

    first = await req('GET', f'/stats/report-final?restaurant_id={rid}&mode=shift&shift_number=1')
    assert first.status_code == 200, first.text
    body = first.json()
    assert (body['shift']['number'], body['shift']['is_open'], body['shift']['cashier']) == (1, False, 'Kassir Aziza')
    tiles = body['tiles']
    assert (tiles['orders_count'], tiles['sales_amount'], tiles['guests_count']) == (2, '40000.00', 5)
    assert tiles['cash_in_amount'] == '5000.00'  # entered when shift 1 closed
    second = (await req('GET', f'/stats/report-final?restaurant_id={rid}&shift_number=2')).json()
    assert (second['tiles']['orders_count'], second['tiles']['card_amount'], second['tiles']['guests_count']) == (1, '20000.00', 4)
    assert second['tiles']['cash_in_amount'] == '0.00'

    current = (await req('GET', f'/stats/report-final?restaurant_id={rid}')).json()
    assert (current['shift']['number'], current['shift']['is_open']) == (3, True)
    assert (current['tiles']['orders_count'], current['tiles']['sales_amount'], current['tiles']['guests_count']) == (1, '11000.00', 1)
    same = (await req('GET', f'/stats/report-final?restaurant_id={rid}&shift_number=3')).json()
    assert same['tiles'] == current['tiles']

    assert (await req('GET', f'/stats/report-final?restaurant_id={rid}&shift_number=9')).status_code == 404
    assert (await req('GET', f'/stats/report-final?restaurant_id={rid}&shift_number=0')).status_code == 422
    filtered = (await req('GET', f'/stats/report-final?restaurant_id={rid}&mode=filter&from_at={iso(at(30))}&to_at={iso(NOW + timedelta(hours=1))}')).json()
    assert filtered['shift'] is None and filtered['tiles']['guests_count'] == 10

    printed = await req('POST', f'/stats/report-final/print?restaurant_id={rid}&shift_number=1')
    assert printed.status_code == 200, printed.text
    from app.models import PrintJob
    from sqlalchemy import select
    async with AsyncSessionLocal() as db:
        text = (await db.scalars(select(PrintJob.raw_text).where(PrintJob.restaurant_id == rid, PrintJob.order_id.is_(None))
                                 .order_by(PrintJob.id.desc()).limit(1))).one()
    assert 'Смена №1' in text and 'Гостей' in text


async def test_orders_report_has_shift_payment_method_and_cancelled_orders(env):
    rid, req, create = env
    early = await paid(rid, at(22), 9000)                     # before the first known shift
    cash = await paid(rid, at(15), 30000, guests=3)
    mixed = await paid(rid, at(8), 50000, card=20000)
    card = await paid(rid, at(7), 40000, cash=0, card=40000)
    debt = await paid(rid, at(7), 25000, debt=25000)
    await two_closed_shifts(rid)

    cancelled = await create([{'menu_item_id': rid, 'quantity': 2}])
    response = await req('PATCH', f"/orders/{cancelled['id']}/status", {'status': 'cancelled', 'note': 'Mehmon ketdi'})
    assert response.status_code == 200, response.text
    emptied = await create([{'menu_item_id': rid, 'quantity': 1}], table=rid + 1)  # emptied dish by dish: not a whole-order cancel
    assert (await req('DELETE', f"/orders/{emptied['id']}/items/{emptied['items'][0]['id']}")).status_code == 200
    await create([{'menu_item_id': rid, 'quantity': 1}], table=rid + 2)        # still open: not in the report

    period = f'&from_at={iso(at(30))}&to_at={iso(NOW + timedelta(hours=1))}'
    report = await req('GET', f'/stats/reports/orders?restaurant_id={rid}' + period, role='cashier')
    assert report.status_code == 200, report.text
    body = report.json()
    rows = {r['id']: r for r in body['rows']}
    assert set(rows) == {early, cash, mixed, card, debt, cancelled['id']}
    assert [rows[i]['shift_number'] for i in (early, cash, mixed, card, debt, cancelled['id'])] == [None, 1, 2, 2, 2, 3]
    assert [rows[i]['payment_method'] for i in (cash, mixed, card, debt)] == ['cash', 'mixed', 'card', 'debt']
    assert {rows[i]['status'] for i in (early, cash, mixed, card, debt)} == {'paid'}
    assert rows[cash]['guests_count'] == 3 and rows[cash]['closed_at'] == rows[cash]['time']

    gone = rows[cancelled['id']]
    assert (gone['status'], gone['sales_amount'], gone['cancelled_amount']) == ('cancelled', None, '22000.00')
    assert (gone['cancelled_by'], gone['reason'], gone['payment_method']) == ('Audit admin', 'Sinov sababi', None)
    assert gone['items'][0]['name'] == 'Osh' and gone['closed_at'] is not None

    totals = body['totals']
    assert (totals['orders_count'], totals['sales_amount']) == (5, '154000.00')  # the cancelled one is not a sale
    assert (totals['cancelled_count'], totals['cancelled_amount'], totals['debt_count']) == (1, '22000.00', 1)
    assert totals['guests_count'] == 7

    exported = await req('GET', f'/stats/reports/orders/export?restaurant_id={rid}&format=csv' + period)
    assert exported.status_code == 200 and 'Smena raqami' in exported.text and 'To‘lov usuli' in exported.text
    printed = await req('POST', f'/stats/reports/orders/print?restaurant_id={rid}' + period)
    assert printed.status_code == 200, printed.text
    from app.models import PrintJob
    from sqlalchemy import select
    async with AsyncSessionLocal() as db:
        text = (await db.scalars(select(PrintJob.raw_text).where(PrintJob.restaurant_id == rid, PrintJob.order_id.is_(None))
                                 .order_by(PrintJob.id.desc()).limit(1))).one()
    assert '[Отменён]' in text and 'Отменено' in text


async def test_a_merged_away_bill_is_not_a_cancellation(env):
    rid, req, create = env
    first = await create([{'menu_item_id': rid, 'quantity': 1}])
    async with AsyncSessionLocal() as db:
        order = await db.get(Order, first['id'])
        order.status = 'cancelled'
        order.merged_into_order_id = first['id']
        db.add(AuditLog(restaurant_id=rid, action='order_cancelled', entity_type='order', entity_id=str(first['id']),
                        details={'order_id': first['id'], 'amount': 11000}))
        await db.commit()
    period = f'&from_at={iso(at(2))}&to_at={iso(NOW + timedelta(hours=1))}'
    body = (await req('GET', f'/stats/reports/orders?restaurant_id={rid}' + period)).json()
    assert body['rows'] == [] and body['totals']['cancelled_count'] == 0
