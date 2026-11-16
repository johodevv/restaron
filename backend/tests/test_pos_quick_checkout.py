"""Quick cash payment and optional printing of its immutable final receipt."""
import asyncio
import pytest
from sqlalchemy import select, func
from test_audit_regressions import env
from app.core.database import AsyncSessionLocal
from app.models import Order, PrintJob, ReceiptArchive

pytestmark = pytest.mark.anyio


async def test_repeated_cash_close_returns_one_receipt_and_no_customer_print_without_yes(env):
    rid, req, create = env
    order = await create()
    card = (await req('GET', f'/tables/{rid}')).json()
    assert card['active_order_version'] == order['version']
    payload = {'payment_method': 'cash', 'print_receipt': False, 'expected_version': card['active_order_version']}
    replies = await asyncio.gather(*[
        req('POST', f"/orders/{order['id']}/checkout", payload, key='quick-close-one')
        for _ in range(8)
    ])
    assert all(r.status_code == 200 for r in replies), [r.text for r in replies]
    receipt_ids = {r.json()['receipt_id'] for r in replies}
    assert len(receipt_ids) == 1 and None not in receipt_ids
    async with AsyncSessionLocal() as db:
        paid = await db.get(Order, order['id'])
        assert paid.is_paid and paid.payment_method == 'cash' and paid.cash_amount == 11000
        receipts = list((await db.scalars(select(ReceiptArchive).where(
            ReceiptArchive.order_id == order['id'], ReceiptArchive.receipt_type == 'final_bill'))).all())
        assert len(receipts) == 1 and receipts[0].id in receipt_ids
        assert await db.scalar(select(func.count(PrintJob.id)).where(
            PrintJob.order_id == order['id'], PrintJob.ticket_type.in_(['bill', 'kassa']))) == 0


@pytest.mark.parametrize('role', ['admin', 'cashier'])
async def test_yes_prints_saved_final_receipt_once_and_never_charges_again(env, role):
    rid, req, create = env
    order = await create()
    response = await req('POST', f"/orders/{order['id']}/checkout",
                         {'payment_method': 'cash', 'print_receipt': False}, role=role)
    assert response.status_code == 200, response.text
    receipt_id = response.json()['receipt_id']
    async with AsyncSessionLocal() as db:
        saved = await db.get(ReceiptArchive, receipt_id)
        original_text = saved.raw_text
        paid = await db.get(Order, order['id'])
        version = paid.version
    replies = await asyncio.gather(*[
        req('POST', f"/orders/{order['id']}/checkout-print", {'receipt_id': receipt_id}, role=role, key='quick-yes-one')
        for _ in range(8)
    ])
    assert all(r.status_code == 200 for r in replies), [r.text for r in replies]
    assert len({r.json()['job_id'] for r in replies}) == 1
    async with AsyncSessionLocal() as db:
        jobs = list((await db.scalars(select(PrintJob).where(
            PrintJob.order_id == order['id'], PrintJob.ticket_type == 'bill'))).all())
        assert len(jobs) == 1 and jobs[0].raw_text == original_text
        assert jobs[0].printer_name == 'TEST-USB'
        paid = await db.get(Order, order['id'])
        assert paid.version == version and paid.cash_amount == 11000


async def test_missing_printer_does_not_guess_a_name_or_undo_payment(env):
    rid, req, create = env
    order = await create()
    paid = await req('POST', f"/orders/{order['id']}/checkout", {'print_receipt': False})
    assert paid.status_code == 200
    assert (await req('PATCH', f'/restaurants/{rid}/settings', {'printer_customer_name': ''})).status_code == 200
    response = await req('POST', f"/orders/{order['id']}/checkout-print",
                         {'receipt_id': paid.json()['receipt_id']}, key='missing-printer')
    assert response.status_code == 400, response.text
    assert (await req('GET', f"/orders/{order['id']}")).json()['is_paid'] is True
    async with AsyncSessionLocal() as db:
        assert await db.scalar(select(func.count(PrintJob.id)).where(
            PrintJob.order_id == order['id'], PrintJob.ticket_type == 'bill')) == 0


async def test_stale_card_and_waiter_cannot_close_and_waiter_cannot_print_final(env):
    rid, req, create = env
    order = await create()
    payload = {'payment_method': 'cash', 'print_receipt': False, 'expected_version': order['version']}
    changed = await req('POST', f"/orders/{order['id']}/add-items", {'items': [{'menu_item_id': rid, 'quantity': 1}]})
    assert changed.status_code == 200
    assert (await req('POST', f"/orders/{order['id']}/checkout", payload)).status_code == 409
    assert (await req('POST', f"/orders/{order['id']}/checkout", {}, role='waiter')).status_code == 403
    paid = await req('POST', f"/orders/{order['id']}/checkout", {'print_receipt': False})
    assert paid.status_code == 200
    assert (await req('POST', f"/orders/{order['id']}/checkout-print",
                      {'receipt_id': paid.json()['receipt_id']}, role='waiter')).status_code == 403


async def test_checkout_print_rejects_receipts_outside_the_operators_checkout(env):
    rid, req, create = env
    order = await create()
    checkout = await req('POST', f"/orders/{order['id']}/checkout", {'print_receipt': False})
    assert checkout.status_code == 200
    path = f"/orders/{order['id']}/checkout-print"
    result = await req('POST', path, {'receipt_id': checkout.json()['receipt_id']}, role='cashier')
    assert result.status_code == 404
    async with AsyncSessionLocal() as db:
        foreign = ReceiptArchive(restaurant_id=rid + 1, receipt_number='OTHER-CASH',
                                 receipt_type='final_bill', raw_text='PRIVATE OTHER TENANT')
        db.add(foreign)
        await db.commit()
        foreign_id = foreign.id
    response = await req('POST', path, {'receipt_id': foreign_id})
    assert response.status_code == 404, response.text
    assert 'PRIVATE OTHER TENANT' not in response.text
