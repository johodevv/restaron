"""O4: a cut of a dish the kitchen already has, and a cancelled order, need a reason from the admin's list."""
from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import delete, func, select

from test_audit_regressions import env
from app.core.cancel_reasons import DEFAULT_REASONS
from app.core.database import AsyncSessionLocal
from app.models.audit_log import AuditLog
from app.models.cancel_reason import CancelReason

pytestmark = pytest.mark.anyio


async def sent_order(req, create, rid, quantity=2):
    order = await create([{'menu_item_id': rid, 'quantity': quantity}])
    assert (await req('POST', f"/orders/{order['id']}/send-to-kitchen", {})).status_code == 200
    return order, f"/orders/{order['id']}/items/{order['items'][0]['id']}"


async def cut(req, oid, path, operation, role='waiter', **reason):
    if operation == 'delete':
        query = '&'.join(f'{k}={v}' for k, v in reason.items())
        return await req('DELETE', path + ('?' + query if query else ''), role=role, reason=None)
    if operation == 'cancel':
        body = {'status': 'cancelled', 'reason_id': reason.get('reason_id'), 'note': reason.get('reason_comment')}
        return await req('PATCH', f'/orders/{oid}/status', body, role, reason=None)
    if operation == 'quantity':
        version = (await req('GET', f'/orders/{oid}')).json()['version']
        body = {'quantity': 1, 'expected_version': version}
    else:
        body = {'delta': -1}
    return await req('PATCH', f'{path}/{operation}', {**body, **reason}, role, reason=None)


async def test_order_cancel_without_reason_is_refused_and_changes_nothing(env):
    rid, req, create = env
    order, path = await sent_order(req, create, rid)
    before = (await req('GET', f"/orders/{order['id']}")).json()
    response = await cut(req, order['id'], path, 'cancel', 'admin')
    assert response.status_code == 422, response.text
    assert 'sabab' in response.text.lower()
    after = (await req('GET', f"/orders/{order['id']}")).json()
    for key in ('items', 'subtotal', 'total', 'status', 'version'):
        assert after[key] == before[key], key


@pytest.mark.parametrize('operation,role', [('delete', 'waiter'), ('delta', 'waiter'), ('quantity', 'waiter'), ('delta', 'admin')])
async def test_sent_dish_cut_needs_no_reason_and_stays_visible(env, operation, role):
    """Owner, 2026-12-06: the admin is not asked, the waiter's reason and comment are optional; the cut is listed."""
    rid, req, create = env
    order, path = await sent_order(req, create, rid)
    response = await cut(req, order['id'], path, operation, role)
    assert response.status_code == 200, response.text
    listed = await req('GET', f"/orders/{order['id']}/cancelled-items", role='waiter')
    assert listed.status_code == 200, listed.text
    rows = listed.json()
    assert len(rows) == 1 and rows[0]['reason'] is None
    assert rows[0]['quantity'] == (2 if operation == 'delete' else 1)


async def test_unsent_dish_needs_no_reason(env):
    rid, req, create = env
    order = await create([{'menu_item_id': rid, 'quantity': 2}])
    path = f"/orders/{order['id']}/items/{order['items'][0]['id']}"
    assert (await req('PATCH', path + '/delta', {'delta': -1}, 'waiter', reason=None)).status_code == 200
    assert (await req('DELETE', path, role='waiter', reason=None)).status_code == 200


@pytest.mark.parametrize('operation,action', [('delete', 'delete_kitchen_item'), ('delta', 'cancel_kitchen_item_qty'),
                                              ('quantity', 'cancel_kitchen_item_qty'), ('cancel', 'order_cancelled')])
async def test_reason_comment_and_amount_are_kept_in_audit(env, operation, action):
    rid, req, create = env
    created = await req('POST', '/cancel-reasons/', {'name': 'Mehmon ketdi', 'write_off': True, 'comment_required': True})
    assert created.status_code == 201, created.text
    reason_id = created.json()['id']
    order, path = await sent_order(req, create, rid)
    role = 'admin' if operation == 'cancel' else 'waiter'
    if operation == 'cancel':  # a dish cut no longer needs the comment, a whole order still does
        assert (await cut(req, order['id'], path, operation, role, reason_id=reason_id)).status_code == 422
        assert (await cut(req, order['id'], path, operation, role, reason_id=reason_id, reason_comment='ab')).status_code == 422
    response = await cut(req, order['id'], path, operation, role, reason_id=reason_id, reason_comment='Stol 1 ketdi')
    assert response.status_code == 200, response.text
    async with AsyncSessionLocal() as db:
        audit = await db.scalar(select(AuditLog).where(AuditLog.restaurant_id == rid, AuditLog.action == action))
    details = audit.details
    assert details['reason_id'] == reason_id and details['reason'] == 'Mehmon ketdi'
    assert details['write_off'] is True and details['comment'] == 'Stol 1 ketdi'
    expected = {'delete': 20000, 'delta': 10000, 'quantity': 10000, 'cancel': None}[operation]
    if expected is None:
        assert details['amount'] == order['total'] and details['items'][0]['sent_qty'] == 2
    else:
        assert details['amount'] == expected


async def test_switched_off_or_foreign_reason_is_refused(env):
    rid, req, create = env
    async with AsyncSessionLocal() as db:
        db.add(CancelReason(id=rid + 1, restaurant_id=rid + 1, name='Boshqa restoran'))
        db.add(CancelReason(id=rid + 2, restaurant_id=rid, name='Eski sabab', is_active=False))
        await db.commit()
    order, path = await sent_order(req, create, rid)
    for reason_id in (rid + 1, rid + 2, 999999):
        response = await cut(req, order['id'], path, 'delta', reason_id=reason_id)
        assert response.status_code == 422, response.text
    assert (await cut(req, order['id'], path, 'delta', reason_id=rid)).status_code == 200


async def test_defaults_are_seeded_once_for_a_restaurant_without_reasons(env):
    rid, req, _ = env
    async with AsyncSessionLocal() as db:
        await db.execute(delete(CancelReason).where(CancelReason.restaurant_id == rid))
        await db.commit()
    first = await req('GET', '/cancel-reasons/', role='waiter')
    assert first.status_code == 200, first.text
    assert [r['name'] for r in first.json()] == [name for name, _, _ in DEFAULT_REASONS]
    assert (await req('GET', '/cancel-reasons/', role='cashier')).json() == first.json()
    async with AsyncSessionLocal() as db:
        assert await db.scalar(select(func.count(CancelReason.id)).where(CancelReason.restaurant_id == rid)) == len(DEFAULT_REASONS)
    assert (await req('GET', '/cancel-reasons/', role='chef')).status_code == 403


async def test_only_admin_edits_the_list_and_switch_off_keeps_history(env):
    rid, req, _ = env
    body = {'name': '  Mehmon   shoshdi ', 'write_off': False}
    for role in ('waiter', 'cashier', 'chef'):
        assert (await req('POST', '/cancel-reasons/', body, role)).status_code == 403
    created = await req('POST', '/cancel-reasons/', body)
    assert created.status_code == 201, created.text
    reason = created.json()
    assert reason['name'] == 'Mehmon shoshdi' and reason['restaurant_id'] == rid
    assert (await req('POST', '/cancel-reasons/', {'name': 'mehmon shoshdi'})).status_code == 409
    assert (await req('POST', '/cancel-reasons/', {'name': 'x'})).status_code == 422
    assert (await req('POST', '/cancel-reasons/', {'name': 'Yaxshi', 'secret': 1})).status_code == 422
    assert (await req('PATCH', f"/cancel-reasons/{reason['id']}", {'write_off': True}, 'waiter')).status_code == 403
    patched = await req('PATCH', f"/cancel-reasons/{reason['id']}", {'write_off': True, 'comment_required': True})
    assert patched.status_code == 200 and patched.json()['write_off'] and patched.json()['comment_required']
    assert (await req('PATCH', f"/cancel-reasons/{reason['id']}", {'name': 'Sinov sababi'})).status_code == 409
    assert (await req('DELETE', f"/cancel-reasons/{reason['id']}", role='waiter')).status_code == 403
    assert (await req('DELETE', f"/cancel-reasons/{reason['id']}")).status_code == 204
    active = [r['id'] for r in (await req('GET', '/cancel-reasons/', role='waiter')).json()]
    assert reason['id'] not in active
    assert reason['id'] not in [r['id'] for r in (await req('GET', '/cancel-reasons/?include_inactive=true', role='waiter')).json()]
    assert reason['id'] in [r['id'] for r in (await req('GET', '/cancel-reasons/?include_inactive=true')).json()]
    async with AsyncSessionLocal() as db:
        assert await db.get(CancelReason, reason['id']) is not None
        changes = (await db.execute(select(AuditLog.details).where(AuditLog.restaurant_id == rid,
                   AuditLog.action == 'cancel_reason_changed').order_by(AuditLog.id))).scalars().all()
    assert [c['change'] for c in changes] == ['created', 'updated', 'switched_off']


async def test_other_restaurant_reason_cannot_be_edited(env):
    rid, req, _ = env
    async with AsyncSessionLocal() as db:
        db.add(CancelReason(id=rid + 3, restaurant_id=rid + 1, name='Begona'))
        await db.commit()
    assert (await req('PATCH', f'/cancel-reasons/{rid + 3}', {'name': 'Meniki'})).status_code == 404
    assert (await req('DELETE', f'/cancel-reasons/{rid + 3}')).status_code == 404


async def test_cancellations_report_shows_reason_comment_and_amount(env):
    rid, req, create = env
    order, path = await sent_order(req, create, rid)
    assert (await cut(req, order['id'], path, 'delta', reason_id=rid, reason_comment='Sovib qoldi')).status_code == 200
    now = datetime.now(timezone.utc)
    period = f"&from_at={(now - timedelta(hours=1)).strftime('%Y-%m-%dT%H:%M:%SZ')}&to_at={(now + timedelta(hours=1)).strftime('%Y-%m-%dT%H:%M:%SZ')}"
    report = await req('GET', f'/stats/reports/cancellations?restaurant_id={rid}' + period)
    assert report.status_code == 200, report.text
    row = next(r for r in report.json()['rows'] if r.get('reason') == 'Sinov sababi')
    assert row['comment'] == 'Sovib qoldi' and row['write_off'] is False
    assert float(row['amount']) == 10000
