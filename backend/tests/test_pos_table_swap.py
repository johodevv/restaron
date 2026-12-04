"""Occupied table swaps retain financial evidence and kitchen delta history."""
import asyncio
from unittest.mock import AsyncMock
import pytest
from sqlalchemy import select, func, text
from test_audit_regressions import env
from app.core.database import AsyncSessionLocal
from app.models import Order, Table, PrintJob, ReceiptArchive
from app.models.audit_log import AuditLog
from app.models.deposit import DepositMovement

pytestmark = pytest.mark.anyio


async def pair(env, deposits=False):
    rid, req, create = env
    async with AsyncSessionLocal() as db:
        (await db.get(Table, rid)).room = 'Zal'
        (await db.get(Table, rid+1)).room = 'Xona'
        await db.commit()
    if deposits:
        for identity, amount in ((rid, 3000), (rid+1, 5000)):
            assert (await req('POST', f'/tables/{identity}/reserve', {'deposit_amount': amount})).status_code == 200
    source = await create()
    target = await create([{'menu_item_id': rid, 'quantity': 2}], rid+1)
    response = await req('GET', f'/tables/{rid}/swap-preview/{rid+1}')
    assert response.status_code == 200, response.text
    preview = response.json()
    payload = {name: preview[name] for name in ('source_order_id', 'target_order_id', 'source_version', 'target_version')}
    return source, target, payload


async def test_swap_moves_accounts_and_deposits_once_without_repricing_or_receipts(env):
    rid, req, _ = env
    source, target, payload = await pair(env, deposits=True)
    before = []
    for identity in (source['id'], target['id']):
        before.append((await req('GET', f'/orders/{identity}')).json())
    replies = await asyncio.gather(*[req('POST', f'/tables/{rid}/swap/{rid+1}', payload, key='swap-once') for _ in range(8)])
    assert all(r.status_code == 200 for r in replies), [r.text for r in replies]
    for old, new_table in zip(before, (rid+1, rid)):
        order = (await req('GET', f"/orders/{old['id']}")).json()
        assert order['table_id'] == new_table
        for name in ('subtotal', 'total', 'service_fee_percent', 'service_fee_amount', 'discount', 'waiter_id', 'created_at'):
            assert order[name] == old[name], name
        assert order['version'] > old['version']
        assert order['items'] == old['items']
    cards = (await req('GET', f'/tables/?restaurant_id={rid}')).json()
    assert next(t for t in cards if t['id'] == rid)['deposit_amount'] == 5000
    assert next(t for t in cards if t['id'] == rid+1)['deposit_amount'] == 3000
    async with AsyncSessionLocal() as db:
        for table_id, amount in ((rid, 5000), (rid+1, 3000)):
            assert await db.scalar(select(func.sum(DepositMovement.amount)).where(DepositMovement.table_id == table_id)) == amount
        assert await db.scalar(select(func.sum(DepositMovement.cash_amount))) == 8000
        assert await db.scalar(select(func.count(PrintJob.id))) == 0
        assert await db.scalar(select(func.count(ReceiptArchive.id))) == 0
        assert await db.scalar(select(func.count(AuditLog.id)).where(AuditLog.action == 'table_accounts_swapped')) == 1
    assert (await req('POST', f'/tables/{rid}/swap/{rid+1}', payload, key='new-key-stale-preview')).status_code == 409


async def test_swap_preserves_old_kitchen_tickets_and_next_delta_uses_new_table(env):
    rid, req, _ = env
    source, target, _ = await pair(env)
    for order in (source, target):
        assert (await req('POST', f"/orders/{order['id']}/send-to-kitchen", {})).status_code == 200
    async with AsyncSessionLocal() as db:
        jobs = {j.id: j.raw_text for j in (await db.scalars(select(PrintJob))).all()}
        archives = {r.id: r.raw_text for r in (await db.scalars(select(ReceiptArchive))).all()}
    preview = (await req('GET', f'/tables/{rid}/swap-preview/{rid+1}')).json()
    payload = {name: preview[name] for name in ('source_order_id','target_order_id','source_version','target_version')}
    response = await req('POST', f'/tables/{rid}/swap/{rid+1}', payload)
    assert response.status_code == 200, response.text
    async with AsyncSessionLocal() as db:
        assert {j.id: j.raw_text for j in (await db.scalars(select(PrintJob))).all()} == jobs
        assert {r.id: r.raw_text for r in (await db.scalars(select(ReceiptArchive))).all()} == archives
    assert (await req('POST', f"/orders/{source['id']}/add-items", {'items': [{'menu_item_id': rid,'quantity': 1}]})).status_code == 200
    sent = await req('POST', f"/orders/{source['id']}/send-to-kitchen", {})
    assert sent.status_code == 200, sent.text
    async with AsyncSessionLocal() as db:
        fresh_jobs = list((await db.scalars(select(PrintJob).where(PrintJob.id.notin_(jobs)))).all())
        assert len(fresh_jobs) == 1
        assert 'Хона 2' in fresh_jobs[0].raw_text
    order = (await req('GET', f"/orders/{source['id']}")).json()
    assert sum(item['sent_quantity'] for item in order['items']) == 2


async def test_failed_swap_audit_rolls_back_both_accounts_and_ledger(env, monkeypatch):
    rid, req, _ = env
    source, target, payload = await pair(env, deposits=True)
    import app.services.table_relocation as relocation
    original = relocation.log_audit_event
    monkeypatch.setattr(relocation, 'log_audit_event', AsyncMock(return_value=None))
    response = await req('POST', f'/tables/{rid}/swap/{rid+1}', payload, key='rollback-retry')
    assert response.status_code == 500, response.text
    for order, table in ((source, rid), (target, rid+1)):
        assert (await req('GET', f"/orders/{order['id']}")).json()['table_id'] == table
    async with AsyncSessionLocal() as db:
        assert await db.scalar(select(func.count(DepositMovement.id)).where(DepositMovement.kind.in_(['transfer_in','transfer_out']))) == 0
    monkeypatch.setattr(relocation, 'log_audit_event', original)
    assert (await req('POST', f'/tables/{rid}/swap/{rid+1}', payload, key='rollback-retry')).status_code == 200


async def test_swap_denies_empty_same_table_other_tenant_and_waiter(env):
    rid, req, _ = env
    _, _, payload = await pair(env)
    assert (await req('GET', f'/tables/{rid}/swap-preview/{rid}')).status_code == 400
    assert (await req('GET', f'/tables/{rid}/swap-preview/{rid+2}')).status_code == 409
    assert (await req('GET', f'/tables/{rid}/swap-preview/{rid+1}', role='waiter')).status_code == 403
    assert (await req('POST', f'/tables/{rid}/swap/{rid+1}', payload, role='waiter')).status_code == 403
    async with AsyncSessionLocal() as db:
        db.add(Table(id=rid+99, restaurant_id=rid+1, number=99, qr_token=f'foreign-{rid}'))
        await db.commit()
    assert (await req('GET', f'/tables/{rid}/swap-preview/{rid+99}')).status_code == 404


async def test_concurrent_checkout_and_swap_never_pay_twice_or_lose_an_order(env):
    rid, req, _ = env
    source, target, payload = await pair(env)
    swap, paid = await asyncio.gather(
        req('POST', f'/tables/{rid}/swap/{rid+1}', payload, key='swap-vs-pay'),
        req('POST', f"/orders/{source['id']}/checkout", {'expected_version': source['version'], 'print_receipt': False}, key='pay-vs-swap'))
    assert sorted([swap.status_code, paid.status_code]) == [200, 409], (swap.text, paid.text)
    async with AsyncSessionLocal() as db:
        orders = list((await db.scalars(select(Order).where(Order.id.in_([source['id'],target['id']])))).all())
        assert len(orders) == 2
        assert sorted(order.total for order in orders) == [11000, 22000]
        assert sum(order.is_paid for order in orders) <= 1


async def test_transfer_retries_once_and_old_card_cannot_move_the_next_guests_account(env):
    rid, req, create = env
    source, other, _ = await pair(env, deposits=True)
    payload = {'source_order_id': source['id'], 'source_version': source['version']}
    replies = await asyncio.gather(*[req('POST', f'/tables/{rid}/transfer/{rid+2}', payload, key='move-once') for _ in range(8)])
    assert all(r.status_code == 200 for r in replies), [r.text for r in replies]
    moved = (await req('GET', f"/orders/{source['id']}")).json()
    assert moved['table_id'] == rid+2 and moved['total'] == source['total']
    assert (await req('GET', f'/tables/{rid+2}')).json()['deposit_amount'] == 3000
    async with AsyncSessionLocal() as db:
        assert await db.scalar(select(func.count(AuditLog.id)).where(AuditLog.action == 'table_transfer')) == 1
        assert await db.scalar(select(func.sum(DepositMovement.amount)).where(DepositMovement.table_id == rid+2)) == 3000
    new_guest = await create()
    assert (await req('POST', f"/orders/{other['id']}/checkout", {'print_receipt': False})).status_code == 200
    response = await req('POST', f'/tables/{rid}/transfer/{rid+1}', payload, key='old-card')
    assert response.status_code == 409
    assert (await req('GET', f"/orders/{new_guest['id']}")).json()['table_id'] == rid


async def test_transfer_does_not_reprint_old_kitchen_ticket_but_new_food_uses_destination(env):
    rid, req, create = env
    order = await create()
    assert (await req('POST', f"/orders/{order['id']}/send-to-kitchen", {})).status_code == 200
    current = (await req('GET', f"/orders/{order['id']}")).json()
    async with AsyncSessionLocal() as db:
        jobs = {j.id: j.raw_text for j in (await db.scalars(select(PrintJob))).all()}
        (await db.get(Table, rid+2)).room = 'Balkon'
        await db.commit()
    payload = {'source_order_id': order['id'], 'source_version': current['version']}
    moved = await req('POST', f'/tables/{rid}/transfer/{rid+2}', payload)
    assert moved.status_code == 200, moved.text
    async with AsyncSessionLocal() as db:
        assert {j.id: j.raw_text for j in (await db.scalars(select(PrintJob))).all()} == jobs
    assert (await req('POST', f"/orders/{order['id']}/add-items", {'items': [{'menu_item_id': rid, 'quantity': 1}]})).status_code == 200
    assert (await req('POST', f"/orders/{order['id']}/send-to-kitchen", {})).status_code == 200
    async with AsyncSessionLocal() as db:
        new = list((await db.scalars(select(PrintJob).where(PrintJob.id.notin_(jobs)))).all())
        assert len(new) == 1 and 'Балкон 3' in new[0].raw_text


async def test_swap_with_real_startup_unique_open_table_index(env):
    rid, req, _ = env
    source, target, payload = await pair(env)
    async with AsyncSessionLocal() as db:
        await db.execute(text("CREATE UNIQUE INDEX ux_orders_one_open_per_table ON orders(table_id) "
                              "WHERE table_id IS NOT NULL AND is_paid = FALSE AND status NOT IN ('CANCELLED','PAID')"))
        await db.commit()
    response = await req('POST', f'/tables/{rid}/swap/{rid+1}', payload)
    assert response.status_code == 200, response.text
    assert (await req('GET', f"/orders/{source['id']}")).json()['table_id'] == rid+1
    assert (await req('GET', f"/orders/{target['id']}")).json()['table_id'] == rid
    async with AsyncSessionLocal() as db:  # O8 drops this legacy index at startup; keep other tests free of it
        await db.execute(text("DROP INDEX IF EXISTS ux_orders_one_open_per_table"))
        await db.commit()
