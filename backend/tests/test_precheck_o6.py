"""O6: AliPos «Пречек». Printing the guest's bill locks it; only admin or cashier cancel the pre-check (logged)."""
import pytest
from sqlalchemy import select

from test_audit_regressions import env
from app.core.database import AsyncSessionLocal
from app.models.audit_log import AuditLog

pytestmark = pytest.mark.anyio


async def locked_order(req, create, rid, table=None):
    order = await create([{'menu_item_id': rid, 'quantity': 2}], table=table)
    printed = await req('POST', f"/orders/{order['id']}/print-bill", {}, 'waiter')
    assert printed.status_code == 200, printed.text
    assert printed.json()['precheck_locked'] is True
    return (await req('GET', f"/orders/{order['id']}")).json()


async def table_card(req, rid, table_id):
    return next(t for t in (await req('GET', f'/tables/?restaurant_id={rid}')).json() if t['id'] == table_id)


async def test_printed_bill_locks_every_change_but_payment(env):
    rid, req, create = env
    order = await locked_order(req, create, rid)
    oid = order['id']; iid = order['items'][0]['id']; path = f'/orders/{oid}/items/{iid}'
    assert order['precheck_locked'] is True and order['precheck_at']
    card = await table_card(req, rid, rid)
    assert card['precheck_locked'] is True and card['precheck_at']
    changes = [
        ('POST', f'/orders/{oid}/add-items', {'items': [{'menu_item_id': rid, 'quantity': 1}]}, 'waiter'),
        ('PATCH', path + '/delta', {'delta': 1}, 'waiter'),
        ('PATCH', path + '/delta', {'delta': -1}, 'admin'),
        ('PATCH', path + '/quantity', {'quantity': 1, 'expected_version': order['version']}, 'waiter'),
        ('PATCH', path + '/takeaway', {'is_takeaway': True}, 'waiter'),
        ('PATCH', path + '/size', {'portion_size': '1 L'}, 'waiter'),
        ('DELETE', path, None, 'admin'),
        ('PATCH', f'/orders/{oid}/service-fee', {'percent': 5, 'expected_version': order['version']}, 'admin'),
        ('POST', f'/tables/{rid}/remove-items', {'order_item_ids': [iid], 'quantity': 1}, 'admin'),
        ('PATCH', f'/tables/{rid}/service-fee', {'percent': 0}, 'admin'),
    ]
    for method, url, body, role in changes:
        response = await req(method, url, body, role)
        assert response.status_code == 409 and 'Пречек' in response.text, (url, response.status_code, response.text)
    after = (await req('GET', f'/orders/{oid}')).json()
    for key in ('items', 'subtotal', 'service_fee_amount', 'total'):
        assert after[key] == order[key], key
    # Notes, a reprint and the payment still work.
    assert (await req('PATCH', f'/orders/{oid}/notes', {'kitchen_note': 'Tezroq'}, 'waiter')).status_code == 200
    again = await req('POST', f'/orders/{oid}/print-bill', {}, 'waiter')
    assert again.status_code == 200
    assert (await req('GET', f'/orders/{oid}')).json()['precheck_at'] == order['precheck_at']
    paid = await req('POST', f'/orders/{oid}/checkout', {'payment_method': 'cash'}, 'cashier')
    assert paid.status_code == 200, paid.text


async def test_only_admin_or_cashier_cancels_and_it_is_logged(env):
    rid, req, create = env
    order = await locked_order(req, create, rid)
    oid = order['id']
    assert (await req('POST', f'/orders/{oid}/precheck/cancel', {}, 'waiter')).status_code == 403
    assert (await req('POST', f'/orders/{oid}/precheck/cancel', {}, 'chef')).status_code == 403
    opened = await req('POST', f'/orders/{oid}/precheck/cancel', {}, 'cashier')
    assert opened.status_code == 200, opened.text
    assert opened.json()['precheck_locked'] is False and opened.json()['precheck_at'] is None
    assert (await table_card(req, rid, rid))['precheck_locked'] is False
    added = await req('POST', f'/orders/{oid}/add-items', {'items': [{'menu_item_id': rid, 'quantity': 1}]}, 'waiter')
    assert added.status_code == 200, added.text
    async with AsyncSessionLocal() as db:
        audit = await db.scalar(select(AuditLog).where(AuditLog.restaurant_id == rid, AuditLog.action == 'precheck_cancelled'))
    assert audit.user_id == rid + 2 and audit.details['amount'] == order['total']
    # Cancelling again changes nothing and logs nothing new.
    assert (await req('POST', f'/orders/{oid}/precheck/cancel', {}, 'admin')).status_code == 200
    async with AsyncSessionLocal() as db:
        count = len((await db.execute(select(AuditLog).where(AuditLog.restaurant_id == rid,
                                                              AuditLog.action == 'precheck_cancelled'))).scalars().all())
    assert count == 1


async def test_table_bill_locks_and_table_cancel_unlocks(env):
    rid, req, create = env
    order = await create([{'menu_item_id': rid, 'quantity': 1}])
    assert (await req('POST', f'/tables/{rid}/print-bill', {}, 'waiter')).status_code == 200
    assert (await req('GET', f"/orders/{order['id']}")).json()['precheck_locked'] is True
    assert (await req('POST', f'/tables/{rid}/precheck/cancel', {}, 'waiter')).status_code == 403
    opened = await req('POST', f'/tables/{rid}/precheck/cancel', {}, 'admin')
    assert opened.status_code == 200 and opened.json()['cancelled'] == 1
    assert (await req('GET', f"/orders/{order['id']}")).json()['precheck_locked'] is False


async def test_setting_off_marks_the_table_but_does_not_lock(env):
    rid, req, create = env
    assert (await req('PATCH', f'/restaurants/{rid}/settings', {'lock_after_precheck': False})).status_code == 200
    order = await create([{'menu_item_id': rid, 'quantity': 1}])
    printed = await req('POST', f"/orders/{order['id']}/print-bill", {}, 'waiter')
    assert printed.json()['precheck_locked'] is False
    saved = (await req('GET', f"/orders/{order['id']}")).json()
    assert saved['precheck_at'] and not saved['precheck_locked']
    assert (await req('POST', f"/orders/{order['id']}/add-items", {'items': [{'menu_item_id': rid, 'quantity': 1}]}, 'waiter')).status_code == 200


async def test_closed_order_precheck_cannot_be_cancelled(env):
    rid, req, create = env
    order = await locked_order(req, create, rid)
    assert (await req('POST', f"/orders/{order['id']}/checkout", {'payment_method': 'cash'})).status_code == 200
    assert (await req('POST', f"/orders/{order['id']}/precheck/cancel", {})).status_code == 409
