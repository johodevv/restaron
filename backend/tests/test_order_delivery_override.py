"""Per-customer tariffs never change another account or restaurant defaults."""
from unittest.mock import AsyncMock
import asyncio

import pytest
from sqlalchemy import select
from app.core.database import AsyncSessionLocal, engine, _sync_schema_migrations
from app.models import Order, ReceiptArchive, Restaurant
from test_audit_regressions import env

pytestmark = pytest.mark.anyio


async def delivery(req, rid, override=None, *, role='admin', draft=False):
    body = dict(restaurant_id=rid, order_type='delivery', customer_name='Sinov',
                customer_phone='9990000', delivery_address='Sinov manzil', draft=draft,
                items=[] if draft else [dict(menu_item_id=rid, quantity=1)])
    if override is not None:
        body['delivery_fee'] = override
    return await req('POST', '/orders/waiter-create', body, role=role)


async def test_override_isolated_persisted_and_checkout_uses_selected_fee(env):
    rid, req, _ = env
    settings = f'/restaurants/{rid}/settings'
    assert (await req('PATCH', settings, dict(delivery_fee_mode='fixed', delivery_fee_value=3000))).status_code == 200
    first = await delivery(req, rid, dict(mode='percent', value=7.25))
    assert first.status_code == 201, first.text
    first = first.json()
    second = (await delivery(req, rid)).json()
    assert (first['total'], second['total']) == (10725, 13000)
    path = f"/orders/{first['id']}"
    version = first['version']
    for mode, value, fee in [('fixed', 5000, 5000), ('percent', 12.5, 1250), ('none', 0, 0)]:
        changed = await req('PATCH', path + '/delivery-fee', dict(mode=mode, value=value, expected_version=version))
        assert changed.status_code == 200, changed.text
        order = changed.json()
        assert order['delivery_fee_mode'] == mode
        assert order['service_fee_amount'] == fee and order['total'] == 10000 + fee
        assert order['version'] > version
        assert (await req('PATCH', path + '/delivery-fee', dict(mode='fixed', value=999, expected_version=version))).status_code == 409
        version = order['version']
    added = await req('POST', path + '/add-items', dict(items=[dict(menu_item_id=rid, quantity=1)]))
    assert added.status_code == 200, added.text
    assert added.json()['total'] == 20000
    assert (await req('GET', f"/orders/{second['id']}")).json()['total'] == 13000
    defaults = (await req('GET', f'/restaurants/{rid}')).json()['settings']
    assert (defaults['delivery_fee_mode'], defaults['delivery_fee_value']) == ('fixed', 3000)
    paid = await req('POST', path + '/checkout', dict(print_receipt=False))
    assert paid.status_code == 200, paid.text
    assert paid.json()['total'] == 20000
    closed = await req('PATCH', path + '/delivery-fee', dict(mode='fixed', value=123, expected_version=version))
    assert closed.status_code == 409
    async with AsyncSessionLocal() as db:
        receipt = await db.scalar(select(ReceiptArchive).where(ReceiptArchive.order_id == first['id'], ReceiptArchive.receipt_type == 'final_bill'))
        assert (receipt.total_amount, receipt.service_fee_amount) == (20000, 0)


async def test_draft_fixed_override_applies_only_when_items_added(env):
    rid, req, _ = env
    created = await delivery(req, rid, dict(mode='fixed', value=3500), role='cashier', draft=True)
    assert created.status_code == 201, created.text
    order = created.json()
    assert order['total'] == 0 and order['service_fee_amount'] == 0
    result = await req('POST', f"/orders/{order['id']}/add-items", dict(items=[dict(menu_item_id=rid, quantity=1)]))
    assert result.status_code == 200, result.text
    assert result.json()['total'] == 13500


async def test_two_concurrent_fee_edits_do_not_overwrite_each_other(env):
    rid, req, _ = env
    order = (await delivery(req, rid)).json()
    path = f"/orders/{order['id']}/delivery-fee"
    responses = await asyncio.gather(*[
        req('PATCH', path, dict(mode='fixed', value=value, expected_version=order['version']))
        for value in (1000, 2000)
    ])
    assert sorted(result.status_code for result in responses) == [200, 409]
    saved = next(result.json() for result in responses if result.status_code == 200)
    fresh = (await req('GET', f"/orders/{order['id']}")).json()
    assert (fresh['version'], fresh['total'], fresh['service_fee_fixed']) == (saved['version'], saved['total'], saved['service_fee_fixed'])


async def test_fee_permissions_tenant_and_audit_failure_rollback(env, monkeypatch):
    rid, req, create = env
    rejected = await delivery(req, rid, dict(mode='none', value=0), role='waiter')
    assert rejected.status_code == 403
    order = (await delivery(req, rid)).json()
    path = f"/orders/{order['id']}/delivery-fee"
    payload = dict(mode='fixed', value=4000, expected_version=order['version'])
    denied = await req('PATCH', path, payload, role='waiter')
    assert denied.status_code == 409, denied.text
    own = (await delivery(req, rid, role='waiter')).json()
    assert (await req('PATCH', f"/orders/{own['id']}/delivery-fee", {**payload, 'expected_version': own['version']}, role='waiter')).status_code == 403
    assert (await req('PATCH', path, payload, role=None)).status_code in (401, 403)
    async with AsyncSessionLocal() as db:
        foreign = Order(restaurant_id=rid + 1, order_number='FOREIGN', order_type='delivery', subtotal=0, total=0)
        db.add(foreign)
        await db.commit()
        foreign_id = foreign.id
    assert (await req('PATCH', f'/orders/{foreign_id}/delivery-fee', payload)).status_code in (403, 404)
    dine = await create()
    assert (await req('PATCH', f"/orders/{dine['id']}/delivery-fee", {**payload, 'expected_version': dine['version']})).status_code == 422
    monkeypatch.setattr('app.core.audit.log_audit_event', AsyncMock(return_value=None))
    failed = await req('PATCH', path, payload)
    assert failed.status_code == 500, failed.text
    fresh = (await req('GET', f"/orders/{order['id']}")).json()
    assert (fresh['total'], fresh['version']) == (order['total'], order['version'])


@pytest.mark.parametrize('override', [dict(mode='percent', value=101), dict(mode='fixed', value=-1), dict(mode='none', value=5), dict(mode='other', value=0)])
async def test_invalid_override_rejected(env, override):
    rid, req, _ = env
    assert (await delivery(req, rid, override)).status_code == 422


async def test_sample_description_cleanup_preserves_custom_text_and_can_clear(env):
    rid, req, _ = env
    async with AsyncSessionLocal() as db:
        (await db.get(Restaurant, rid)).description = "RestAron tizimini sinab ko'rish uchun namuna restoran"
        (await db.get(Restaurant, rid + 1)).description = 'Bizning choyxonamiz'
        await db.commit()
    async with engine.begin() as conn:
        await conn.run_sync(_sync_schema_migrations)
    async with AsyncSessionLocal() as db:
        assert (await db.get(Restaurant, rid)).description == ''
        assert (await db.get(Restaurant, rid + 1)).description == 'Bizning choyxonamiz'
    result = await req('PATCH', f'/restaurants/{rid}', dict(description='Yangi tavsif'))
    assert result.status_code == 200, result.text
    result = await req('PATCH', f'/restaurants/{rid}', dict(description=''))
    assert result.status_code == 200, result.text
    assert (await req('GET', f'/restaurants/{rid}')).json()['description'] == ''
