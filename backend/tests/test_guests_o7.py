"""O7: AliPos «Гость N» inside one order. A guest groups dishes on the order, the bill and the kitchen ticket.
Money is never split here; separate bills per guest come with several orders on a table (O8)."""
import pytest
from sqlalchemy import select

from test_audit_regressions import env
from test_receipt_styles import available_fonts
from app.core import receipt_styles as styles
from app.core.database import AsyncSessionLocal
from app.core.printer_service import format_kitchen_ticket, kitchen_guest_title
from app.models import PrintJob

pytestmark = pytest.mark.anyio


def guest_lines(order, menu_id):
    return sorted((line['guest_number'], line['quantity']) for line in order['items'] if line['menu_item_id'] == menu_id)


async def test_dishes_belong_to_guests_and_money_does_not_change(env):
    rid, req, create = env
    order = await create([{'menu_item_id': rid, 'quantity': 1}, {'menu_item_id': rid, 'quantity': 2, 'guest_number': 2}])
    assert order['guest_count'] == 2 and guest_lines(order, rid) == [(1, 1), (2, 2)]
    assert order['subtotal'] == 30000
    added = await req('POST', f"/orders/{order['id']}/add-items",
                      {'items': [{'menu_item_id': rid, 'quantity': 1, 'guest_number': 2},
                                 {'menu_item_id': rid, 'quantity': 1, 'guest_number': 3}]}, 'waiter')
    assert added.status_code == 200, added.text
    assert added.json()['guest_count'] == 3
    assert guest_lines(added.json(), rid) == [(1, 1), (2, 3), (3, 1)]
    assert added.json()['subtotal'] == 50000
    bad = await req('POST', f"/orders/{order['id']}/add-items", {'items': [{'menu_item_id': rid, 'quantity': 1, 'guest_number': 0}]}, 'waiter')
    assert bad.status_code == 422


async def test_guest_count_add_and_remove_only_empty_guests(env):
    rid, req, create = env
    order = await create([{'menu_item_id': rid, 'quantity': 1, 'guest_number': 2}])
    path = f"/orders/{order['id']}/guests"
    assert (await req('PATCH', path, {'guest_count': 4}, 'chef')).status_code == 403
    assert (await req('PATCH', path, {'guest_count': 0}, 'waiter')).status_code == 422
    assert (await req('PATCH', path, {'guest_count': 51}, 'waiter')).status_code == 422
    grown = await req('PATCH', path, {'guest_count': 4}, 'waiter')
    assert grown.status_code == 200 and grown.json()['guest_count'] == 4
    assert grown.json()['version'] > order['version']
    refused = await req('PATCH', path, {'guest_count': 1}, 'waiter')
    assert refused.status_code == 409 and 'Mehmon 2' in refused.text
    assert (await req('PATCH', path, {'guest_count': 2}, 'waiter')).json()['guest_count'] == 2


async def test_cashier_moves_a_dish_to_another_guest(env):
    rid, req, create = env
    order = await create([{'menu_item_id': rid, 'quantity': 2}, {'menu_item_id': rid + 3, 'quantity': 1}])
    assert (await req('POST', f"/orders/{order['id']}/send-to-kitchen", {})).status_code == 200
    line = next(i for i in order['items'] if i['menu_item_id'] == rid)
    path = f"/orders/{order['id']}/items/{line['id']}/guest"
    assert (await req('PATCH', path, {'guest_number': 2}, 'waiter')).status_code == 403
    moved = await req('PATCH', path, {'guest_number': 2}, 'cashier')
    assert moved.status_code == 200, moved.text
    after = moved.json()
    assert next(i for i in after['items'] if i['id'] == line['id'])['guest_number'] == 2
    assert after['guest_count'] == 2 and after['total'] == order['total']
    assert (await req('PATCH', f"/orders/{order['id']}/items/999999/guest", {'guest_number': 1})).status_code == 404


async def test_printed_precheck_locks_guest_changes(env):
    rid, req, create = env
    order = await create([{'menu_item_id': rid, 'quantity': 1}])
    assert (await req('POST', f"/orders/{order['id']}/print-bill", {}, 'waiter')).status_code == 200
    line = order['items'][0]
    assert (await req('PATCH', f"/orders/{order['id']}/guests", {'guest_count': 2}, 'waiter')).status_code == 409
    assert (await req('PATCH', f"/orders/{order['id']}/items/{line['id']}/guest", {'guest_number': 2})).status_code == 409
    locked = await req('POST', f"/orders/{order['id']}/add-items", {'items': [{'menu_item_id': rid, 'quantity': 1, 'guest_number': 2}]}, 'waiter')
    assert locked.status_code == 409


async def kitchen_text(order_id):
    async with AsyncSessionLocal() as db:
        jobs = (await db.execute(select(PrintJob).where(PrintJob.order_id == order_id, PrintJob.ticket_type != 'bill'))).scalars().all()
    return '\n'.join(job.raw_text for job in jobs)


async def test_kitchen_ticket_groups_by_guest_when_two_or_more(env):
    rid, req, create = env
    order = await create([{'menu_item_id': rid, 'quantity': 1, 'guest_number': 2}, {'menu_item_id': rid, 'quantity': 3}])
    assert (await req('POST', f"/orders/{order['id']}/send-to-kitchen", {})).status_code == 200
    text = await kitchen_text(order['id'])
    first, second = text.index(kitchen_guest_title(1)), text.index(kitchen_guest_title(2))
    assert first < text.index('3 та') < second < text.index('1 та')
    single = await create([{'menu_item_id': rid, 'quantity': 1}], table=rid + 1)
    assert (await req('POST', f"/orders/{single['id']}/send-to-kitchen", {})).status_code == 200
    assert 'ГОСТЬ' not in await kitchen_text(single['id'])


async def test_setting_turns_guest_headings_off(env):
    rid, req, create = env
    switched = await req('PATCH', f'/restaurants/{rid}/settings', {'kitchen_ticket_show_guests': False})
    assert switched.status_code == 200, switched.text
    assert (await req('GET', f'/restaurants/{rid}')).json()['settings']['kitchen_ticket_show_guests'] is False
    order = await create([{'menu_item_id': rid, 'quantity': 1, 'guest_number': 2}, {'menu_item_id': rid, 'quantity': 1}])
    assert (await req('POST', f"/orders/{order['id']}/send-to-kitchen", {})).status_code == 200
    text = await kitchen_text(order['id'])
    assert 'ГОСТЬ' not in text and '2 та' in text  # without headings the same dish is one line again
    assert (await req('PATCH', f'/restaurants/{rid}/settings', {'kitchen_ticket_show_guests': True}, 'waiter')).status_code == 403


async def test_bill_keeps_guest_lines_apart(env):
    rid, req, create = env
    await create([{'menu_item_id': rid, 'quantity': 2}, {'menu_item_id': rid, 'quantity': 1, 'guest_number': 2}])
    bill = (await req('GET', f'/tables/{rid}/bill')).json()
    rows = sorted((i['guest_number'], i['quantity']) for i in bill['items'] if i['menu_item_id'] == rid)
    assert rows == [(1, 2), (2, 1)]


async def test_merged_table_becomes_the_next_guests(env):
    rid, req, create = env
    source = await create([{'menu_item_id': rid, 'quantity': 1}, {'menu_item_id': rid + 3, 'quantity': 1, 'guest_number': 2}], table=rid)
    target = await create([{'menu_item_id': rid, 'quantity': 1}], table=rid + 1)
    preview = (await req('GET', f'/tables/{rid}/merge-preview/{rid+1}')).json()
    body = {f: preview[f] for f in ('source_order_id', 'target_order_id', 'source_version', 'target_version')}
    merged = await req('POST', f'/tables/{rid}/merge/{rid+1}', body)
    assert merged.status_code == 200, merged.text
    order = merged.json()['order']
    assert order['id'] == target['id'] and order['guest_count'] == 3
    guests = {i['id']: i['guest_number'] for i in order['items']}
    assert guests[target['items'][0]['id']] == 1
    assert sorted(guests[i['id']] for i in source['items']) == [2, 3]


def ticket_items():
    return [{'name': 'Osh', 'quantity': 1, 'guest': 2}, {'name': 'Osh', 'quantity': 2, 'guest': 1},
            {'name': 'Choy', 'quantity': 1, 'guest': 2}]


def test_text_ticket_headings_follow_guest_order():
    text = format_kitchen_ticket('Zal', None, 1, 'Ofitsiant', ticket_items())
    assert text.index(kitchen_guest_title(1)) < text.index(kitchen_guest_title(2))
    assert text.count(kitchen_guest_title(2)) == 1
    plain = format_kitchen_ticket('Zal', None, 1, 'Ofitsiant', [dict(i, guest=None) for i in ticket_items()])
    assert 'ГОСТЬ' not in plain


async def test_styled_ticket_headings(available_fonts):
    layout = styles.ReceiptAppearance().model_dump()
    ticket = format_kitchen_ticket('Zal', None, 1, 'Ofitsiant', ticket_items(), layout=layout)
    cells = [c for b in ticket.print_document['blocks'] for c in b.get('cells', [])]
    assert cells.index(kitchen_guest_title(1)) < cells.index(kitchen_guest_title(2))
    styles.render_document(ticket.print_document)
