"""O12: money actions on an open order from the till — discount, prepayment (table advance, cash) and undoing
a table merge («Разделить столы»). The payment window keeps its rules."""
import pytest
from sqlalchemy import select

from test_audit_regressions import env
from app.core.database import AsyncSessionLocal
from app.models import Table
from app.models.audit_log import AuditLog
from app.models.deposit import DepositMovement

pytestmark = pytest.mark.anyio

# env: service fee 10 %, Osh (rid) 10 000, Suv (rid+3) 5 000; cashier discount limit 10 %.


@pytest.fixture
def till(env):
    rid, req, create = env

    async def order(quantity=2, table=None):
        return await create([{'menu_item_id': rid, 'quantity': quantity}], table)
    return rid, req, order


def money_of(order):
    return order['subtotal'], order['service_fee_amount'], order['discount'], order['total']


async def test_percent_discount_follows_the_dishes_and_can_be_removed(till):
    rid, req, order = till
    bill = await order()
    path = f"/orders/{bill['id']}/discount"
    for role in ('waiter', 'chef'):
        assert (await req('PUT', path, {'percent': 10}, role)).status_code == 403
    for body in ({}, {'percent': 10, 'amount': 1}, {'percent': 101}, {'amount': -1}, {'percent': 10, 'x': 1}):
        assert (await req('PUT', path, body)).status_code == 422, body
    given = await req('PUT', path, {'percent': 10})
    assert given.status_code == 200, given.text
    assert money_of(given.json()) == (20000, 2000, 2000, 20000) and given.json()['discount_percent'] == 10
    assert given.json()['version'] > bill['version']
    added = await req('POST', f"/orders/{bill['id']}/add-items", {'items': [{'menu_item_id': rid, 'quantity': 1}]}, 'waiter')
    assert money_of(added.json()) == (30000, 3000, 3000, 30000)
    removed = await req('PUT', path, {'percent': 0}, 'cashier')
    assert money_of(removed.json()) == (30000, 3000, 0, 33000) and removed.json()['discount_percent'] is None
    async with AsyncSessionLocal() as db:
        actions = (await db.scalars(select(AuditLog.action).where(AuditLog.entity_id == str(bill['id'])))).all()
    assert actions.count('order_discount_set') == 2


async def test_amount_discount_stays_inside_the_bill(till):
    rid, req, order = till
    bill = await order()
    path = f"/orders/{bill['id']}/discount"
    assert (await req('PUT', path, {'amount': 22001})).status_code == 400
    assert money_of((await req('GET', f"/orders/{bill['id']}")).json()) == (20000, 2000, 0, 22000)
    fixed = await req('PUT', path, {'amount': 5000})
    assert money_of(fixed.json()) == (20000, 2000, 5000, 17000) and fixed.json()['discount_percent'] is None
    # Fewer dishes: the fixed amount is never larger than the bill.
    item = bill['items'][0]
    cut = await req('PATCH', f"/orders/{bill['id']}/items/{item['id']}/delta", {'delta': -1}, 'admin')
    assert cut.status_code == 200, cut.text
    assert money_of(cut.json()) == (10000, 1000, 5000, 6000)
    empty = await order(table=rid + 1)
    await req('DELETE', f"/orders/{empty['id']}/items/{empty['items'][0]['id']}", role='admin')
    # The last dish removed closes an empty bill (400) — never a discount on nothing.
    assert (await req('PUT', f"/orders/{empty['id']}/discount", {'percent': 5})).status_code in (400, 409)


async def test_cashier_limit_applies_when_setting_but_not_to_the_admins_discount_at_payment(till):
    rid, req, order = till
    bill = await order()
    path = f"/orders/{bill['id']}/discount"
    assert (await req('PUT', path, {'percent': 15}, 'cashier')).status_code == 403
    assert (await req('PUT', path, {'percent': 10}, 'cashier')).status_code == 200
    admin = await req('PUT', path, {'percent': 20})
    assert admin.json()['discount'] == 4000
    # The payment window sends the discount it shows; unchanged, the cashier may close the bill.
    changed = await req('POST', f"/orders/{bill['id']}/checkout", {'payment_method': 'cash', 'discount': 4500}, 'cashier')
    assert changed.status_code == 403, changed.text
    paid = await req('POST', f"/orders/{bill['id']}/checkout", {'payment_method': 'cash', 'discount': 4000}, 'cashier')
    assert paid.status_code == 200, paid.text
    closed = (await req('GET', f"/orders/{bill['id']}")).json()
    assert closed['is_paid'] and (closed['discount'], closed['total'], closed['cash_amount']) == (4000, 18000, 18000)
    assert (await req('PUT', path, {'percent': 0})).status_code == 400


async def test_discount_changed_in_the_payment_window_drops_the_percent(till):
    rid, req, order = till
    bill = await order()
    await req('PUT', f"/orders/{bill['id']}/discount", {'percent': 10})
    paid = await req('POST', f"/orders/{bill['id']}/checkout", {'payment_method': 'card', 'discount': 1000})
    assert paid.status_code == 200, paid.text
    closed = (await req('GET', f"/orders/{bill['id']}")).json()
    assert (closed['discount'], closed['discount_percent'], closed['total'], closed['card_amount']) == (1000, None, 21000, 21000)


async def test_discount_is_locked_by_the_precheck(till):
    rid, req, order = till
    bill = await order()
    assert (await req('POST', f"/orders/{bill['id']}/send-to-kitchen", {})).status_code == 200
    assert (await req('POST', f"/orders/{bill['id']}/print-bill", {})).status_code == 200
    assert (await req('PUT', f"/orders/{bill['id']}/discount", {'percent': 10})).status_code == 409


async def deposit_rows(table_id):
    async with AsyncSessionLocal() as db:
        rows = (await db.scalars(select(DepositMovement).where(DepositMovement.table_id == table_id)
                                 .order_by(DepositMovement.id))).all()
        table = await db.get(Table, table_id)
        return [(row.kind, row.amount, row.cash_amount, row.order_id) for row in rows], table.deposit_amount


async def test_prepayment_is_the_tables_cash_advance_and_the_checkout_takes_it(till):
    rid, req, order = till
    bill = await order()  # total 22 000
    path = f"/orders/{bill['id']}/prepayment"
    assert (await req('PUT', path, {'amount': 5000}, 'waiter')).status_code == 403
    assert (await req('PUT', path, {'amount': 22001}, 'cashier')).status_code == 409
    given = await req('PUT', path, {'amount': 5000}, 'cashier')
    assert given.status_code == 200, given.text
    assert (given.json()['advance_amount'], given.json()['amount_due']) == (5000, 17000)
    lowered = await req('PUT', path, {'amount': 3000}, 'cashier')
    assert (lowered.json()['advance_amount'], lowered.json()['amount_due']) == (3000, 19000)
    rows, deposit = await deposit_rows(rid)
    assert rows == [('received', 5000, 5000, bill['id']), ('refund', -2000, -2000, bill['id'])] and deposit == 3000
    # A discount may not leave the advance larger than the bill.
    assert (await req('PUT', f"/orders/{bill['id']}/discount", {'amount': 19500})).status_code == 409
    paid = await req('POST', f"/orders/{bill['id']}/checkout", {'payment_method': 'cash'}, 'cashier')
    assert paid.status_code == 200, paid.text
    closed = (await req('GET', f"/orders/{bill['id']}")).json()
    assert (closed['advance_amount'], closed['cash_amount'], closed['total']) == (3000, 19000, 22000)
    rows, deposit = await deposit_rows(rid)
    assert rows[-1][:2] == ('applied', -3000) and deposit == 0
    assert (await req('PUT', path, {'amount': 1000}, 'cashier')).status_code == 400


async def test_prepayment_needs_a_single_bill_on_the_table(till):
    rid, req, order = till
    first = await order()
    second = await req('POST', '/orders/waiter-create', {'restaurant_id': rid, 'table_id': rid, 'new_order': True,
                                                         'items': [{'menu_item_id': rid + 3, 'quantity': 1}]}, 'waiter')
    assert second.status_code == 201, second.text
    refused = await req('PUT', f"/orders/{first['id']}/prepayment", {'amount': 1000})
    assert refused.status_code == 409, refused.text
    assert (await deposit_rows(rid))[1] in (0, None)


async def merge(req, source_table, target_table):
    preview = (await req('GET', f'/tables/{source_table}/merge-preview/{target_table}')).json()
    body = {f: preview[f] for f in ('source_order_id', 'target_order_id', 'source_version', 'target_version')}
    merged = await req('POST', f'/tables/{source_table}/merge/{target_table}', body)
    assert merged.status_code == 200, merged.text
    return merged.json()['order']


async def test_unmerge_gives_the_merged_table_its_guests_back(env):
    rid, req, create = env
    source = await create([{'menu_item_id': rid, 'quantity': 1}, {'menu_item_id': rid + 3, 'quantity': 1, 'guest_number': 2}], table=rid)
    target = await create([{'menu_item_id': rid, 'quantity': 2}], table=rid + 1)
    merged = await merge(req, rid, rid + 1)
    assert merged['guest_count'] == 3
    # After the merge the guests from table 1 ordered one more Suv.
    added = await req('POST', f"/orders/{target['id']}/add-items", {'items': [{'menu_item_id': rid + 3, 'quantity': 1, 'guest_number': 3}]}, 'waiter')
    assert added.status_code == 200, added.text
    before_total = added.json()['subtotal']
    assert (await req('POST', f"/orders/{target['id']}/unmerge", {}, 'waiter')).status_code == 403
    split = await req('POST', f"/orders/{target['id']}/unmerge", {}, 'cashier')
    assert split.status_code == 200, split.text
    kept, back = split.json()['order'], split.json()['new_order']
    assert back['table_id'] == rid and back['guest_count'] == 2 and back['waiter_id'] == source['waiter_id']
    assert sorted((i['menu_item_id'], i['guest_number'], i['quantity']) for i in back['items']) == [
        (rid, 1, 1), (rid + 3, 2, 2)]
    assert [(i['menu_item_id'], i['quantity']) for i in kept['items']] == [(rid, 2)] and kept['guest_count'] == 1
    assert kept['subtotal'] + back['subtotal'] == before_total
    tables = {t['id']: t for t in (await req('GET', f'/tables/?restaurant_id={rid}')).json()}
    assert tables[rid]['status'] == 'occupied'
    async with AsyncSessionLocal() as db:
        audit = await db.scalar(select(AuditLog).where(AuditLog.action == 'table_accounts_unmerged'))
    assert audit.details['source_order_id'] == source['id'] and audit.details['new_order_id'] == back['id']
    again = await req('POST', f"/orders/{target['id']}/unmerge", {}, 'cashier')
    assert again.status_code == 409, again.text


async def test_unmerge_refuses_without_a_merge_or_with_money_on_the_bill(env):
    rid, req, create = env
    alone = await create(table=rid + 2)
    assert (await req('POST', f"/orders/{alone['id']}/unmerge", {})).status_code == 409
    await create([{'menu_item_id': rid, 'quantity': 1}], table=rid)
    target = await create([{'menu_item_id': rid, 'quantity': 1}], table=rid + 1)
    await merge(req, rid, rid + 1)
    await req('PUT', f"/orders/{target['id']}/discount", {'percent': 5})
    refused = await req('POST', f"/orders/{target['id']}/unmerge", {})
    assert refused.status_code == 409 and 'chegirma' in refused.json()['detail']
    await req('PUT', f"/orders/{target['id']}/discount", {'percent': 0})
    await req('PUT', f"/orders/{target['id']}/prepayment", {'amount': 1000})
    refused = await req('POST', f"/orders/{target['id']}/unmerge", {})
    assert refused.status_code == 409 and 'avans' in refused.json()['detail']
