"""O5: AliPos «С собой» for one dish — stored per line, kept apart from the same dish eaten at the table,
shown on the kitchen ticket and the customer bill, and locked once the kitchen has the dish."""
import pytest
from sqlalchemy import select

from test_audit_regressions import env
from test_receipt_styles import available_fonts
from app.core import receipt_styles as styles
from app.core.database import AsyncSessionLocal
from app.core.printer_service import TAKEAWAY_CUSTOMER, TAKEAWAY_KITCHEN, format_kitchen_ticket, format_pre_check
from app.models import PrintJob

pytestmark = pytest.mark.anyio


def lines(order, menu_id):
    return sorted((line for line in order['items'] if line['menu_item_id'] == menu_id), key=lambda line: line['is_takeaway'])


async def test_takeaway_dish_is_its_own_line_on_create_and_add(env):
    rid, req, create = env
    order = await create([{'menu_item_id': rid, 'quantity': 2}, {'menu_item_id': rid, 'quantity': 1, 'is_takeaway': True}])
    here, away = lines(order, rid)
    assert (here['quantity'], here['is_takeaway']) == (2, False) and (away['quantity'], away['is_takeaway']) == (1, True)
    added = await req('POST', f"/orders/{order['id']}/add-items",
                      {'items': [{'menu_item_id': rid, 'quantity': 1, 'is_takeaway': True}, {'menu_item_id': rid, 'quantity': 1}]}, 'waiter')
    assert added.status_code == 200, added.text
    here, away = lines(added.json(), rid)
    assert here['quantity'] == 3 and away['quantity'] == 2
    assert added.json()['subtotal'] == 50000  # money is unchanged by the mark


async def test_toggle_only_before_kitchen_and_bumps_version(env):
    rid, req, create = env
    order = await create([{'menu_item_id': rid, 'quantity': 1}, {'menu_item_id': rid + 3, 'quantity': 1}])
    oid = order['id']; item = next(i for i in order['items'] if i['menu_item_id'] == rid)
    path = f"/orders/{oid}/items/{item['id']}/takeaway"
    assert (await req('PATCH', path, {'is_takeaway': True}, 'chef')).status_code == 403
    assert (await req('PATCH', path, {'is_takeaway': True, 'extra': 1}, 'waiter')).status_code == 422
    toggled = await req('PATCH', path, {'is_takeaway': True}, 'waiter')
    assert toggled.status_code == 200, toggled.text
    assert next(i for i in toggled.json()['items'] if i['id'] == item['id'])['is_takeaway'] is True
    assert toggled.json()['version'] > order['version']
    same = await req('PATCH', path, {'is_takeaway': True}, 'cashier')
    assert same.status_code == 200 and same.json()['version'] == toggled.json()['version']
    assert (await req('POST', f'/orders/{oid}/send-to-kitchen', {})).status_code == 200
    locked = await req('PATCH', path, {'is_takeaway': False}, 'waiter')
    assert locked.status_code == 409, locked.text
    assert next(i for i in (await req('GET', f'/orders/{oid}')).json()['items'] if i['id'] == item['id'])['is_takeaway'] is True
    assert (await req('PATCH', f"/orders/{oid}/items/999999/takeaway", {'is_takeaway': True}, 'waiter')).status_code == 404


async def test_kitchen_ticket_marks_only_the_takeaway_dish(env):
    rid, req, create = env
    order = await create([{'menu_item_id': rid, 'quantity': 2}, {'menu_item_id': rid, 'quantity': 1, 'is_takeaway': True}])
    assert (await req('POST', f"/orders/{order['id']}/send-to-kitchen", {})).status_code == 200
    async with AsyncSessionLocal() as db:
        jobs = (await db.execute(select(PrintJob).where(PrintJob.order_id == order['id']))).scalars().all()
    text = '\n'.join(job.raw_text for job in jobs)
    assert text.count(TAKEAWAY_KITCHEN) == 1
    rows = [line for line in text.splitlines() if not set(line) <= set('├┼┤─┌┐└┘┬┴ ')]
    mark = next(i for i, line in enumerate(rows) if TAKEAWAY_KITCHEN in line)
    assert '1 та' in rows[mark - 1]  # the mark sits right under the one takeaway portion


async def test_bill_keeps_takeaway_line_apart(env):
    rid, req, create = env
    await create([{'menu_item_id': rid, 'quantity': 2}, {'menu_item_id': rid, 'quantity': 1, 'is_takeaway': True}])
    bill = await req('GET', f'/tables/{rid}/bill')
    assert bill.status_code == 200, bill.text
    rows = sorted((i for i in bill.json()['items'] if i['menu_item_id'] == rid), key=lambda i: i['is_takeaway'])
    assert [(r['quantity'], r['is_takeaway']) for r in rows] == [(2, False), (1, True)]


def receipt_items():
    return [{'name': 'Osh', 'quantity': 2, 'unit_price': 10000, 'total_price': 20000},
            {'name': 'Osh', 'quantity': 1, 'unit_price': 10000, 'total_price': 10000, 'takeaway': True}]


def test_text_receipts_show_the_mark_and_do_not_merge():
    kitchen = format_kitchen_ticket('Zal', None, 1, 'Ofitsiant', [dict(i, note=None) for i in receipt_items()])
    assert kitchen.count(TAKEAWAY_KITCHEN) == 1
    bill = format_pre_check('Dunyo', None, None, 'Stol 1', 'Ofitsiant', 'T-1', receipt_items(),
                            subtotal=30000, service_fee_percent=0, service_fee_amount=0, discount=0, total=30000)
    assert bill.count('собой') == 1 and TAKEAWAY_KITCHEN not in bill  # may wrap on narrow paper


async def test_styled_receipts_show_the_mark(available_fonts):
    layout = styles.ReceiptAppearance().model_dump()
    kitchen = format_kitchen_ticket('Zal', None, 1, 'Ofitsiant', receipt_items(), layout=layout)
    cells = [c for b in kitchen.print_document['blocks'] for c in b.get('cells', [])]
    assert cells.count(TAKEAWAY_KITCHEN) == 1
    bill = format_pre_check('Dunyo', None, None, 'Stol 1', 'Ofitsiant', 'T-1', receipt_items(), subtotal=30000,
                            service_fee_percent=0, service_fee_amount=0, discount=0, total=30000, layout=layout)
    cells = [c for b in bill.print_document['blocks'] for c in b.get('cells', [])]
    assert sum(TAKEAWAY_CUSTOMER.strip() in c for c in cells) == 1
    styles.render_document(bill.print_document)


# ─── Service fee and «С собой» (owner, 2026-12-04: off by default, switchable in settings) ─────
async def test_takeaway_dish_pays_no_service_fee_by_default(env):
    rid, req, create = env  # fee 10 %, Osh 10 000
    order = await create([{'menu_item_id': rid, 'quantity': 2}, {'menu_item_id': rid, 'quantity': 1, 'is_takeaway': True}])
    assert (order['subtotal'], order['service_fee_amount'], order['total']) == (30000, 2000, 32000)
    assert order['service_fee_takeaway_items'] is False
    bill = (await req('GET', f'/tables/{rid}/bill')).json()
    assert (bill['service_fee_amount'], bill['grand_total']) == (2000, 32000)
    added = (await req('POST', f"/orders/{order['id']}/add-items", {'items': [{'menu_item_id': rid, 'quantity': 1, 'is_takeaway': True}]}, 'waiter')).json()
    assert (added['subtotal'], added['service_fee_amount']) == (40000, 2000)
    table_line = next(i for i in added['items'] if not i['is_takeaway'])
    toggled = (await req('PATCH', f"/orders/{order['id']}/items/{table_line['id']}/takeaway", {'is_takeaway': True}, 'waiter')).json()
    assert (toggled['service_fee_amount'], toggled['total']) == (0, 40000)


async def test_setting_charges_takeaway_on_new_orders_only(env):
    rid, req, create = env
    before = await create([{'menu_item_id': rid, 'quantity': 1, 'is_takeaway': True}, {'menu_item_id': rid, 'quantity': 1}])
    assert before['service_fee_amount'] == 1000
    switched = await req('PATCH', f'/restaurants/{rid}/settings', {'service_fee_takeaway_items': True})
    assert switched.status_code == 200, switched.text
    settings = (await req('GET', f'/restaurants/{rid}')).json()['settings']
    assert settings['service_fee_takeaway_items'] is True
    after = await create([{'menu_item_id': rid, 'quantity': 1, 'is_takeaway': True}, {'menu_item_id': rid, 'quantity': 1}], table=rid + 1)
    assert after['service_fee_takeaway_items'] is True and after['service_fee_amount'] == 2000
    # The open order keeps the rule it was opened with, even after another edit.
    again = (await req('POST', f"/orders/{before['id']}/add-items", {'items': [{'menu_item_id': rid, 'quantity': 1}]}, 'waiter')).json()
    assert again['service_fee_amount'] == 2000 and again['subtotal'] == 30000
    assert (await req('PATCH', f'/restaurants/{rid}/settings', {'service_fee_takeaway_items': True}, 'waiter')).status_code == 403


async def test_checkout_charges_what_the_bill_shows(env):
    rid, req, create = env
    order = await create([{'menu_item_id': rid, 'quantity': 2}, {'menu_item_id': rid, 'quantity': 1, 'is_takeaway': True}])
    assert (await req('POST', f"/orders/{order['id']}/send-to-kitchen", {})).status_code == 200
    paid = await req('POST', f"/orders/{order['id']}/checkout", {'payment_method': 'cash'})
    assert paid.status_code == 200, paid.text
    saved = (await req('GET', f"/orders/{order['id']}")).json()
    assert (saved['service_fee_amount'], saved['total'], saved['is_paid']) == (2000, 32000, True)
