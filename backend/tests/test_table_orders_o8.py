"""O8: several orders on one table (AliPos «Новый заказ на стол», «1 заказ ▾», «Разделить заказ по гостям»,
«Перенести гостя на другой стол», «Перенести на другой стол»)."""
import pytest
from sqlalchemy import select

from test_audit_regressions import env
from app.core.database import AsyncSessionLocal
from app.models.audit_log import AuditLog

pytestmark = pytest.mark.anyio


async def new_order(req, rid, items, table=None, role='waiter'):
    response = await req('POST', '/orders/waiter-create', {'restaurant_id': rid, 'table_id': table or rid,
                                                           'items': items, 'new_order': True}, role)
    assert response.status_code == 201, response.text
    return response.json()


async def card(req, rid, table_id):
    return next(t for t in (await req('GET', f'/tables/?restaurant_id={rid}')).json() if t['id'] == table_id)


async def test_new_order_on_occupied_table_and_main_order_by_default(env):
    rid, req, create = env
    main = await create([{'menu_item_id': rid, 'quantity': 1}])
    second = await new_order(req, rid, [{'menu_item_id': rid + 3, 'quantity': 2}])
    assert second['id'] != main['id'] and second['table_id'] == rid and second['total'] == 11000
    # Without «Новый заказ» dishes still join the main (first) order, as before.
    joined = await create([{'menu_item_id': rid, 'quantity': 1}])
    assert joined['id'] == main['id'] and joined['items'][0]['quantity'] == 2
    active = (await req('GET', f'/orders/table/{rid}/active', role='waiter')).json()
    assert sorted(o['id'] for o in active) == [main['id'], second['id']]
    table = await card(req, rid, rid)
    assert table['open_orders_count'] == 2 and table['active_order_id'] is None
    assert table['open_bill_total'] == joined['total'] + second['total']
    # A customer's QR order joins the main order (owner decision).
    await req('PATCH', f'/restaurants/{rid}/settings', {'allow_orders_from_qr': True})
    qr = await req('POST', '/orders/', {'table_id': rid, 'qr_token': f'qr-{rid}', 'items': [{'menu_item_id': rid, 'quantity': 1}]}, role=None)
    assert qr.status_code == 201, qr.text
    assert qr.json()['id'] == main['id']
    lines = (await req('GET', f"/orders/{main['id']}")).json()['items']
    assert sum(i['quantity'] for i in lines if i['menu_item_id'] == rid) == 3  # the guest's dish is its own line


async def test_each_order_is_paid_separately_and_table_frees_after_last(env):
    rid, req, create = env
    main = await create([{'menu_item_id': rid, 'quantity': 1}])
    second = await new_order(req, rid, [{'menu_item_id': rid, 'quantity': 1}])
    refused = await req('POST', f'/tables/{rid}/checkout', {'payment_method': 'cash'})
    assert refused.status_code == 409 and 'alohida' in refused.text
    assert (await req('POST', f"/orders/{second['id']}/checkout", {'payment_method': 'cash'}, 'cashier')).status_code == 200
    assert (await card(req, rid, rid))['open_orders_count'] == 1
    assert (await card(req, rid, rid))['status'] == 'occupied'
    assert (await req('POST', f"/orders/{main['id']}/checkout", {'payment_method': 'cash'}, 'cashier')).status_code == 200
    assert (await card(req, rid, rid))['status'] == 'available'


async def test_pre_check_locks_only_its_own_order(env):
    rid, req, create = env
    main = await create([{'menu_item_id': rid, 'quantity': 1}])
    second = await new_order(req, rid, [{'menu_item_id': rid, 'quantity': 1}])
    assert (await req('POST', f"/orders/{main['id']}/print-bill", {}, 'waiter')).status_code == 200
    add = {'items': [{'menu_item_id': rid, 'quantity': 1}]}
    assert (await req('POST', f"/orders/{main['id']}/add-items", add, 'waiter')).status_code == 409
    assert (await req('POST', f"/orders/{second['id']}/add-items", add, 'waiter')).status_code == 200


async def test_split_guests_into_a_separate_bill(env):
    rid, req, create = env
    order = await create([{'menu_item_id': rid, 'quantity': 1}, {'menu_item_id': rid, 'quantity': 2, 'guest_number': 2},
                          {'menu_item_id': rid + 3, 'quantity': 1, 'guest_number': 3}])
    assert (await req('POST', f"/orders/{order['id']}/send-to-kitchen", {})).status_code == 200
    path = f"/orders/{order['id']}/split-guests"
    assert (await req('POST', path, {'guest_numbers': [2]}, 'waiter')).status_code == 403
    assert (await req('POST', path, {'guest_numbers': [1, 2, 3]}, 'cashier')).status_code == 409
    assert (await req('POST', path, {'guest_numbers': [5]}, 'cashier')).status_code == 409
    split = await req('POST', path, {'guest_numbers': [2, 3]}, 'cashier')
    assert split.status_code == 200, split.text
    source, created = split.json()['order'], split.json()['new_order']
    assert created['table_id'] == rid and created['guest_count'] == 2
    assert sorted((i['guest_number'], i['menu_item_id']) for i in created['items']) == [(1, rid), (2, rid + 3)]
    assert all(i['sent_quantity'] == i['quantity'] for i in created['items'])  # kitchen history moved with the dishes
    assert created['status'] == source['status']
    assert (source['subtotal'], source['total']) == (10000, 11000)
    assert (created['subtotal'], created['total']) == (25000, 27500)
    assert source['total'] + created['total'] == order['total']
    async with AsyncSessionLocal() as db:
        audit = await db.scalar(select(AuditLog).where(AuditLog.restaurant_id == rid, AuditLog.action == 'order_split_guests'))
    assert audit.details['new_order_id'] == created['id'] and audit.details['guests'] == [2, 3]


async def test_split_refuses_printed_or_discounted_orders(env):
    rid, req, create = env
    order = await create([{'menu_item_id': rid, 'quantity': 1}, {'menu_item_id': rid, 'quantity': 1, 'guest_number': 2}])
    assert (await req('POST', f"/orders/{order['id']}/print-bill", {}, 'cashier')).status_code == 200
    locked = await req('POST', f"/orders/{order['id']}/split-guests", {'guest_numbers': [2]}, 'cashier')
    assert locked.status_code == 409 and 'Пречек' in locked.text


async def test_waiter_moves_a_guest_to_another_table(env):
    rid, req, create = env
    order = await create([{'menu_item_id': rid, 'quantity': 1}, {'menu_item_id': rid + 3, 'quantity': 1, 'guest_number': 2}])
    there = await create([{'menu_item_id': rid, 'quantity': 1}], table=rid + 1)
    moved = await req('POST', f"/orders/{order['id']}/move-table", {'table_id': rid + 1, 'guest_numbers': [2]}, 'waiter')
    assert moved.status_code == 200, moved.text
    new = moved.json()['new_order']
    assert new['table_id'] == rid + 1 and new['id'] not in (order['id'], there['id'])
    assert [i['menu_item_id'] for i in new['items']] == [rid + 3]
    assert (await card(req, rid, rid + 1))['open_orders_count'] == 2
    assert (await card(req, rid, rid))['open_orders_count'] == 1


async def test_whole_order_moves_and_frees_the_old_table(env):
    rid, req, create = env
    main = await create([{'menu_item_id': rid, 'quantity': 1}])
    second = await new_order(req, rid, [{'menu_item_id': rid, 'quantity': 1}])
    path = f"/orders/{second['id']}/move-table"
    assert (await req('POST', path, {'table_id': rid}, 'waiter')).status_code == 409
    assert (await req('POST', path, {'table_id': 999999}, 'waiter')).status_code == 404
    moved = await req('POST', path, {'table_id': rid + 2}, 'waiter')
    assert moved.status_code == 200 and moved.json()['order']['table_id'] == rid + 2
    assert moved.json()['new_order'] is None
    assert (await card(req, rid, rid))['status'] == 'occupied'  # the main order is still there
    back = await req('POST', f"/orders/{main['id']}/move-table", {'table_id': rid + 2}, 'cashier')
    assert back.status_code == 200
    old, target = await card(req, rid, rid), await card(req, rid, rid + 2)
    assert old['status'] == 'available' and old['open_orders_count'] == 0
    assert target['open_orders_count'] == 2 and target['status'] == 'occupied'
    async with AsyncSessionLocal() as db:
        moves = (await db.execute(select(AuditLog).where(AuditLog.restaurant_id == rid, AuditLog.action == 'order_moved_table'))).scalars().all()
    assert len(moves) == 2
