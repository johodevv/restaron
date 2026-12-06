"""O9: AliPos reports — «Итоговый», «ABC/XYZ анализ», «По дням недели», «Печатать» and AliPos names."""
from datetime import datetime, timedelta, timezone
import itertools

import pytest
from sqlalchemy import select

from test_audit_regressions import env
from app.core.database import AsyncSessionLocal
from app.models import Order, OrderItem, ReceiptArchive, PrintJob
from app.models.audit_log import AuditLog
from app.models.receipt import ShiftReport

pytestmark = pytest.mark.anyio
# Order numbers fit the 20-character column, which PostgreSQL enforces and SQLite does not.
_numbers = itertools.count(1)
# Tashkent is UTC+5: Monday 16 Nov 2026 00:00 local .. Monday 23 Nov 00:00 local.
WEEK = '&from_at=2026-11-15T19:00:00Z&to_at=2026-11-22T19:00:00Z'
MONDAY = datetime(2026, 11, 16, 7, 0, tzinfo=timezone.utc)


async def sale(rid, when, lines, order_type='table', debt=0, service=0, delivery=False, discount=0):
    """A paid historical order with its final-bill receipt; lines are (name, quantity, price)."""
    total = sum(q * p for _, q, p in lines) + service - discount
    async with AsyncSessionLocal() as db:
        order = Order(restaurant_id=rid, order_number=f'O9-{next(_numbers)}', waiter_id=rid + 1,
                      status='paid', is_paid=True, total=total, subtotal=total, order_type=order_type,
                      cash_amount=total - debt, card_amount=0, click_amount=0, debt_amount=debt, discount=discount,
                      service_fee_amount=service, delivery_fee_mode='fixed' if delivery else None, closed_at=when)
        db.add(order)
        await db.flush()
        for name, quantity, price in lines:
            db.add(OrderItem(order_id=order.id, menu_item_id=rid, name_snapshot=name, quantity=quantity,
                             unit_price=price, total_price=quantity * price))
        db.add(ReceiptArchive(restaurant_id=rid, order_id=order.id, receipt_number=f'R-{order.id}', receipt_type='final_bill',
                              items_json=[{'name': n, 'quantity': q, 'total_price': q * p, 'unit': 'dona', 'is_weighted': False}
                                          for n, q, p in lines]))
        await db.commit()
        return order.id


async def test_catalog_names_follow_alipos_in_every_language(env):
    rid, req, _ = env
    catalog = {r['type']: r for r in (await req('GET', '/stats/report-catalog')).json()}
    assert catalog['shifts']['titles'] == {'uz': 'Kassa smenalari', 'ru': 'Кассовые смены', 'en': 'Cash shifts'}
    assert catalog['abc-xyz']['titles']['ru'] == 'ABC/XYZ анализ'
    assert catalog['weekdays']['titles']['ru'] == 'По дням недели'
    assert all(set(r['titles']) == {'uz', 'ru', 'en'} for r in catalog.values())


async def test_abc_xyz_groups_dishes_by_share_and_steadiness(env):
    rid, req, _ = env
    for day in range(7):
        await sale(rid, MONDAY + timedelta(days=day), [('Osh', 2, 10000)])
    await sale(rid, MONDAY, [('Kabob', 1, 30000), ('Choy', 1, 5000)])
    await sale(rid, MONDAY + timedelta(days=1), [('Choy', 1, 5000)])
    report = await req('GET', f'/stats/reports/abc-xyz?restaurant_id={rid}' + WEEK)
    assert report.status_code == 200, report.text
    rows = {r['name']: r for r in report.json()['rows']}
    assert [r['name'] for r in report.json()['rows']] == ['Osh', 'Kabob', 'Choy']
    assert (rows['Osh']['abc'], rows['Osh']['xyz'], rows['Osh']['variation']) == ('A', 'X', '0.00')
    assert rows['Kabob']['group'] == 'AZ' and rows['Choy']['group'] == 'BZ'
    assert rows['Choy']['cumulative_share'] == '100.00' and rows['Osh']['sales_share'] == '77.78'
    assert rows['Osh']['quantity'] == '14'
    assert report.json()['totals']['item_sales_amount'] == '180000.00'
    exported = await req('GET', f'/stats/reports/abc-xyz/export?restaurant_id={rid}&format=csv' + WEEK)
    assert exported.status_code == 200 and 'Guruh' in exported.text


async def test_weekdays_run_monday_to_sunday_with_average_per_day(env):
    rid, req, _ = env
    await sale(rid, MONDAY, [('Osh', 1, 10000)])
    await sale(rid, MONDAY + timedelta(hours=2), [('Osh', 3, 10000)])
    await sale(rid, MONDAY + timedelta(days=7), [('Osh', 2, 10000)])  # the next Monday
    await sale(rid, MONDAY + timedelta(days=6), [('Osh', 1, 5000)])   # Sunday
    two_weeks = '&from_at=2026-11-15T19:00:00Z&to_at=2026-11-29T19:00:00Z'
    report = await req('GET', f'/stats/reports/weekdays?restaurant_id={rid}' + two_weeks)
    assert report.status_code == 200, report.text
    rows = report.json()['rows']
    assert [r['weekday'] for r in rows] == [1, 2, 3, 4, 5, 6, 7] and rows[0]['name'] == 'Понедельник'
    monday, sunday = rows[0], rows[6]
    assert (monday['orders_count'], monday['days_count'], monday['sales_amount']) == (3, 2, '60000.00')
    assert (monday['average_check'], monday['average_per_day']) == ('20000.00', '30000.00')
    assert (sunday['orders_count'], sunday['sales_amount'], sunday['average_per_day']) == (1, '5000.00', '2500.00')
    assert rows[2]['orders_count'] == 0 and rows[2]['average_check'] == '0.00'


async def test_final_report_by_filter_with_shift_cash_and_order_types(env):
    rid, req, _ = env
    await sale(rid, MONDAY, [('Osh', 2, 10000)], service=2000)
    await sale(rid, MONDAY + timedelta(hours=1), [('Lagmon', 1, 30000)], order_type='takeaway', debt=10000, discount=1000)
    await sale(rid, MONDAY + timedelta(hours=2), [('Somsa', 3, 4000)], order_type='delivery', service=5000, delivery=True)
    await sale(rid, MONDAY + timedelta(days=9), [('Osh', 1, 10000)])  # outside the week
    async with AsyncSessionLocal() as db:
        db.add(ShiftReport(restaurant_id=rid, shift_number=1, report_type='z_report', is_closed=True,
                           closed_at=MONDAY + timedelta(hours=10), other_cash_in=50000, other_cash_out=12000))
        db.add(AuditLog(restaurant_id=rid, action='cancel_kitchen_item_qty', entity_type='order', entity_id='0',
                        details={'amount': 8000}, created_at=MONDAY + timedelta(hours=3)))
        await db.commit()
    final = await req('GET', f'/stats/report-final?restaurant_id={rid}&mode=filter' + WEEK)
    assert final.status_code == 200, final.text
    tiles = final.json()['tiles']
    assert (tiles['orders_count'], tiles['sales_amount']) == (3, '68000.00')
    assert tiles['average_check'] == '22666.67'
    assert (tiles['cash_amount'], tiles['debt_amount']) == ('58000.00', '10000.00')
    assert (tiles['cash_in_amount'], tiles['cash_out_amount']) == ('50000.00', '12000.00')
    assert (tiles['service_amount'], tiles['delivery_amount'], tiles['discount_amount']) == ('2000.00', '5000.00', '1000.00')
    assert (tiles['cancelled_count'], tiles['cancelled_amount']) == (1, '8000.00')
    body = final.json()
    assert [d['name'] for d in body['top_dishes']] == ['Lagmon', 'Osh', 'Somsa']
    assert {r['name']: r['orders_count'] for r in body['order_types']} == {'В зале': 1, 'С собой': 1, 'Доставка': 1}
    assert {p['method'] for p in body['payments']} == {'cash', 'mixed'}
    takeaway = (await req('GET', f'/stats/report-final?restaurant_id={rid}&mode=filter&order_type=takeaway' + WEEK)).json()
    assert takeaway['tiles']['orders_count'] == 1 and takeaway['tiles']['sales_amount'] == '29000.00'
    assert takeaway['tiles']['cancelled_count'] == 0  # the cut belongs to no takeaway order
    assert (await req('GET', f'/stats/report-final?restaurant_id={rid}&mode=filter')).status_code == 422
    assert (await req('GET', f'/stats/report-final?restaurant_id={rid}&order_type=bad')).status_code == 400
    assert (await req('GET', f'/stats/report-final?restaurant_id={rid}', role='waiter')).status_code == 403


async def test_final_report_by_last_shift_counts_only_the_open_shift(env):
    rid, req, create = env
    await sale(rid, datetime.now(timezone.utc) - timedelta(hours=3), [('Osh', 5, 10000)])  # the closed shift
    async with AsyncSessionLocal() as db:
        db.add(ShiftReport(restaurant_id=rid, shift_number=1, report_type='z_report', is_closed=True,
                           closed_at=datetime.now(timezone.utc) - timedelta(hours=2), other_cash_in=7000))
        await db.commit()
    paid = await create([{'menu_item_id': rid, 'quantity': 1}])
    assert (await req('POST', f"/orders/{paid['id']}/checkout", {'payment_method': 'cash'}, 'cashier')).status_code == 200
    await create([{'menu_item_id': rid, 'quantity': 2}], table=rid + 1)
    final = await req('GET', f'/stats/report-final?restaurant_id={rid}')
    assert final.status_code == 200, final.text
    tiles = final.json()['tiles']
    assert (tiles['orders_count'], tiles['sales_amount'], tiles['cash_amount']) == (1, '11000.00', '11000.00')
    assert (tiles['open_orders_count'], tiles['open_orders_amount']) == (1, '22000.00')
    assert tiles['cash_in_amount'] == '0.00' and final.json()['mode'] == 'shift'


async def test_final_report_shows_prepayments_and_the_cash_the_x_report_counts(env):
    rid, req, create = env
    bill = await create([{'menu_item_id': rid, 'quantity': 3}])
    prepaid = await req('PUT', f"/orders/{bill['id']}/prepayment", {'amount': 10000}, 'cashier')
    assert prepaid.status_code == 200, prepaid.text
    early = (await req('GET', f'/stats/report-final?restaurant_id={rid}')).json()['tiles']
    assert (early['sales_amount'], early['advance_amount'], early['received_cash_amount']) == ('0.00', '0.00', '10000.00')
    paid = await req('POST', f"/orders/{bill['id']}/checkout", {'payment_method': 'cash'}, 'cashier')
    assert paid.status_code == 200, paid.text
    tiles = (await req('GET', f'/stats/report-final?restaurant_id={rid}')).json()['tiles']
    assert (tiles['sales_amount'], tiles['cash_amount'], tiles['advance_amount']) == ('33000.00', '23000.00', '10000.00')
    assert tiles['received_cash_amount'] == '33000.00'
    x = await req('POST', '/receipts/shift-report', {'restaurant_id': rid, 'report_type': 'x_report'}, 'cashier')
    assert x.status_code in (200, 201), x.text
    assert x.json()['total_cash'] == 33000
    by_type = (await req('GET', f'/stats/report-final?restaurant_id={rid}&order_type=table')).json()['tiles']
    assert by_type['advance_amount'] == '10000.00' and by_type['received_cash_amount'] is None
    printed = await req('POST', f'/stats/report-final/print?restaurant_id={rid}')
    assert printed.status_code == 200, printed.text
    text = (await jobs(rid))[-1].raw_text
    assert all(word in text for word in ('Из аванса', 'Нал. в кассу', '23 000', '10 000'))


async def jobs(rid):
    async with AsyncSessionLocal() as db:
        return (await db.execute(select(PrintJob).where(PrintJob.restaurant_id == rid, PrintJob.order_id.is_(None))
                                 .order_by(PrintJob.id))).scalars().all()


async def test_print_goes_to_the_receipt_printer(env):
    rid, req, _ = env
    await sale(rid, MONDAY, [('Osh', 2, 10000)])
    printed = await req('POST', f'/stats/reports/dishes/print?restaurant_id={rid}' + WEEK, role='cashier')
    assert printed.status_code == 200, printed.text
    assert printed.json()['printer'] == 'TEST-USB'
    job = (await jobs(rid))[-1]
    assert job.ticket_type == 'kassa' and job.printer_name == 'TEST-USB'
    assert 'БЛЮДА' in job.raw_text and 'Osh' in job.raw_text and '20 000' in job.raw_text
    week = await req('POST', f'/stats/reports/weekdays/print?restaurant_id={rid}' + WEEK)
    assert week.status_code == 200 and 'Понедельник' in (await jobs(rid))[-1].raw_text
    final = await req('POST', f'/stats/report-final/print?restaurant_id={rid}&mode=filter' + WEEK)
    assert final.status_code == 200, final.text
    text = (await jobs(rid))[-1].raw_text
    assert 'ИТОГОВЫЙ' in text and 'Внесение' in text and 'ТОП-5 БЛЮД' in text
    assert all(len(line) <= 48 for line in text.splitlines())
    assert (await req('POST', f'/stats/reports/dishes/print?restaurant_id={rid}' + WEEK, role='waiter')).status_code == 403


def test_print_text_fits_a_narrow_paper():
    from app.services.report_final import final_report_text
    result = {'mode': 'shift', 'order_type': 'takeaway', 'warnings': [],
              'tiles': dict.fromkeys(('sales_amount', 'average_check', 'cash_amount', 'card_amount', 'click_amount',
                                      'debt_amount', 'cash_in_amount', 'cash_out_amount', 'service_amount',
                                      'delivery_amount', 'discount_amount', 'cancelled_amount', 'open_orders_amount',
                                      'advance_amount', 'received_cash_amount'),
                                     '1234567.50') | {'orders_count': 3, 'open_orders_count': 1},
              'top_dishes': [{'name': 'Juda uzun nomli taom', 'quantity': '2', 'unit': 'dona', 'sales_amount': '20000'}],
              'order_types': [{'name': 'С собой', 'orders_count': 3, 'sales_amount': '1234567.50'}]}
    text = final_report_text(result, 'Choyxona', MONDAY, MONDAY + timedelta(days=1), 22)
    assert all(len(line) <= 22 for line in text.splitlines()), text
    assert 'По последней смене' in text and 'С собой' in text and '2 шт.' in text and '1 234 567.50' in text
    assert 'неполные' not in text


async def test_z_close_with_unpaid_bills_is_refused_in_plain_words(env):
    rid, req, create = env
    await create([{'menu_item_id': rid, 'quantity': 1}])
    refused = await req('POST', '/receipts/shift-report', {'restaurant_id': rid, 'report_type': 'z_report'}, 'cashier')
    assert refused.status_code == 400, refused.text
    detail = refused.json()['detail']
    assert detail['error_code'] == 'OPEN_UNPAID_ORDERS_EXIST' and detail['open_orders_count'] == 1
    assert detail['message'] == ("Smena yopilmadi: 1 ta to'lanmagan buyurtma bor. "
                                 "Avval ularning hisobini yoping yoki bekor qiling, keyin Z-hisobotni qayta bosing.")
