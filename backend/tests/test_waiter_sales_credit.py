"""Waiter sales credit: each waiter is credited for the dishes they added."""
from datetime import datetime, timedelta, timezone
from decimal import Decimal
import pytest
from app.core.database import AsyncSessionLocal
from app.core.sales_credit import credit_order, split
from app.models import User
from test_audit_regressions import env
from test_waiter_workflow import second_waiter

pytestmark = pytest.mark.anyio


def test_split_adds_up_exactly_and_keeps_the_rounding_with_the_largest_part():
    parts = split('100', {1: Decimal(1), 2: Decimal(1), 3: Decimal(1)}, 1)
    assert sum(parts.values()) == Decimal('100')
    assert parts == {1: Decimal('33.34'), 2: Decimal('33.33'), 3: Decimal('33.33')}
    assert split(500, {}, 7) == {7: Decimal('500')}
    assert split(500, {1: Decimal(0)}, 7) == {7: Decimal('500')}


def test_dishes_without_a_waiter_author_stay_with_the_tables_waiter():
    # Owner 1 added 100; waiter 2 added 300; a guest (None) and the cashier (99) added 50 each.
    parts = credit_order(1, [(1, 100), (2, 300), (None, 50), (99, 50)], {1, 2}, sales=550, share=50)
    assert parts == {1: {'sales': Decimal('220'), 'share': Decimal('20')},
                     2: {'sales': Decimal('330'), 'share': Decimal('30')}}
    # An account with no waiter keeps its waiters' dishes and leaves the rest unassigned.
    assert credit_order(None, [(2, 100), (None, 100)], {2}, sales=200) == {2: {'sales': Decimal('100')},
                                                                           None: {'sales': Decimal('100')}}


async def test_reports_credit_each_waiter_for_the_dishes_they_added(env, second_waiter):
    rid, req, create = env
    async with AsyncSessionLocal() as db:
        (await db.get(User, rid+1)).commission_percent = 10
        await db.commit()
    order = await create([{'menu_item_id': rid, 'quantity': 2}])  # table's waiter: 20 000
    helped = await second_waiter('POST', f'/orders/{order["id"]}/add-items',
                                 {'items': [{'menu_item_id': rid+3, 'quantity': 2}]})  # helper: 10 000
    assert helped.status_code == 200, helped.text
    by_admin = await req('POST', f'/orders/{order["id"]}/add-items',
                         {'items': [{'menu_item_id': rid+3, 'quantity': 1}]})  # admin: 5 000, the table's waiter's
    assert by_admin.status_code == 200, by_admin.text
    paid = await req('POST', f'/orders/{order["id"]}/checkout', {'payment_method': 'cash', 'print_receipt': False})
    assert paid.status_code == 200, paid.text
    saved = (await req('GET', f'/orders/{order["id"]}')).json()
    # 35 000 of dishes + 10% service = 38 500; the waiter share is 10% of the dishes.
    assert (saved['total'], saved['service_fee_amount'], saved['waiter_share_amount']) == (38500, 3500, 3500)

    kpi = (await req('GET', f'/stats/waiter-kpi-detail?restaurant_id={rid}&staff_status=all')).json()
    rows = {row['waiter_id']: row for row in kpi}
    assert (rows[rid+1]['total_sales'], rows[rid+90]['total_sales']) == (27500, 11000)
    assert (rows[rid+1]['total_service_fee'], rows[rid+90]['total_service_fee']) == (2500, 1000)
    assert (rows[rid+1]['earned_share'], rows[rid+90]['earned_share']) == (2500, 1000)
    assert rows[rid+1]['orders_count'] == rows[rid+90]['orders_count'] == 1

    shift = (await req('GET', f'/receipts/shift-report/current?restaurant_id={rid}')).json()
    waiters = {row['waiter_id']: row for row in shift['waiter_breakdown']}
    assert (waiters[rid+1]['sales'], waiters[rid+90]['sales']) == (27500, 11000)
    assert (waiters[rid+1]['earning'], waiters[rid+90]['earning']) == (2500, 1000)
    assert waiters[rid+90]['name'] == 'Ikkinchi ofitsiant' and waiters[rid+1]['name'] == 'Audit waiter'
    assert shift['total_sales'] == sum(row['sales'] for row in waiters.values()) == 38500

    now = datetime.now(timezone.utc)
    stamp = lambda moment: moment.strftime('%Y-%m-%dT%H:%M:%SZ')
    period = f'&from_at={stamp(now - timedelta(hours=1))}&to_at={stamp(now + timedelta(hours=1))}'
    report = (await req('GET', f'/stats/reports/employees?restaurant_id={rid}' + period)).json()
    employees = {row['identity']: row for row in report['rows']}
    assert (employees[rid+1]['sales_amount'], employees[rid+90]['sales_amount']) == ('27500.00', '11000.00')
    assert (employees[rid+1]['service_share'], employees[rid+90]['service_share']) == ('2500.00', '1000.00')
    assert employees[rid+90]['name'] == 'Ikkinchi ofitsiant'
    assert employees[rid+1]['order_ids'] == employees[rid+90]['order_ids'] == [order['id']]
