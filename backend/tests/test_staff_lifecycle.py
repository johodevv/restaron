import asyncio
from unittest.mock import AsyncMock

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import create_engine, select, text

from app.core.database import AsyncSessionLocal, _sync_schema_migrations
from app.main import app
from app.models import Order, User
from app.models.audit_log import AuditLog
from app.models.order import OrderStatus
from test_audit_regressions import env

pytestmark = pytest.mark.anyio


async def test_pause_reserves_login_and_reactivation_requires_fresh_login(env):
    rid, req, _ = env
    payload = {'username': 'Navbatchi', 'password': 'test-password', 'full_name': 'Birinchi xodim'}
    created = await req('POST', '/users/', payload)
    assert created.status_code == 201, created.text
    uid = created.json()['id']
    login = {'username': 'navbatchi', 'password': payload['password']}
    original = await req('POST', '/auth/login', login, role=None)
    token = original.json()['access_token']
    paused = await req('PATCH', f'/users/{uid}', {'is_active': False})
    assert paused.json()['employment_status'] == 'paused'
    assert (await req('POST', '/auth/login', login, role=None)).status_code == 403
    assert (await req('POST', '/users/', {**payload, 'reuse_dismissed_user_id': uid})).status_code == 409
    assert [u['id'] for u in (await req('GET', '/users/?staff_status=paused')).json()] == [uid]
    kpi = f'/stats/waiter-kpi-detail?restaurant_id={rid}'
    assert uid not in [u['waiter_id'] for u in (await req('GET', kpi)).json()]
    assert [u['waiter_id'] for u in (await req('GET', kpi + '&staff_status=paused')).json()] == [uid]
    activated = await req('PATCH', f'/users/{uid}', {'is_active': True})
    assert activated.json()['employment_status'] == 'active'
    async with AsyncClient(transport=ASGITransport(app=app), base_url='http://test') as client:
        assert (await client.get('/api/v1/auth/me', headers={'Authorization': 'Bearer ' + token})).status_code == 401
    assert (await req('POST', '/auth/login', login, role=None)).json()['user']['id'] == uid


async def test_explicit_login_reassignment_preserves_finances_and_allows_original_to_return(env):
    rid, req, _ = env
    uid = rid + 1
    username = f'audit-{rid}-waiter'
    async with AsyncSessionLocal() as db:
        db.add(Order(order_number=f'KPI-{rid}', restaurant_id=rid, waiter_id=uid,
                     status=OrderStatus.PAID, is_paid=True, total=12000, waiter_share_amount=450))
        await db.commit()
    assert (await req('PATCH', f'/users/{uid}', {'is_active': False})).status_code == 200
    assert (await req('DELETE', f'/users/{uid}')).status_code == 200
    payload = {'username': username.upper(), 'password': 'new-password', 'full_name': 'Yangi ofitsiant'}
    assert (await req('POST', '/users/', payload)).status_code == 409
    assert (await req('POST', '/users/', {**payload, 'reuse_dismissed_user_id': uid + 1})).status_code == 409
    transfer = {**payload, 'reuse_dismissed_user_id': uid}
    results = await asyncio.gather(req('POST', '/users/', transfer), req('POST', '/users/', transfer))
    assert sorted(r.status_code for r in results) == [201, 409]
    replacement = next(r.json()['id'] for r in results if r.status_code == 201)
    assert replacement != uid
    kpi = f'/stats/waiter-kpi-detail?restaurant_id={rid}'
    active = (await req('GET', kpi)).json()
    assert [(u['waiter_id'], u['total_sales']) for u in active] == [(replacement, 0)]
    all_staff = (await req('GET', kpi + '&staff_status=all')).json()
    assert {u['waiter_id'] for u in all_staff} == {replacement, uid}
    dismissed = (await req('GET', kpi + '&staff_status=dismissed')).json()
    assert [(u['waiter_id'], u['username'], u['total_sales'], u['earned_share']) for u in dismissed] == [
        (uid, username, 12000, 450)]
    for body in ({'is_active': True}, {'is_active': True, 'reactivation_username': username}):
        assert (await req('PATCH', f'/users/{uid}', body)).status_code == 409
    restored = await req('PATCH', f'/users/{uid}', {'is_active': True, 'reactivation_username': 'Qaytgan'})
    assert restored.json()['id'] == uid and restored.json()['username'] == 'Qaytgan'
    async with AsyncSessionLocal() as db:
        assert await db.scalar(select(Order.waiter_id).where(Order.order_number == f'KPI-{rid}')) == uid
        audit = await db.scalar(select(AuditLog).where(AuditLog.action == 'staff_login_reassigned'))
        assert audit.entity_id == str(uid) and audit.details['new_user_id'] == replacement


async def test_login_reassignment_requires_same_restaurant_and_committed_audit(env, monkeypatch):
    from importlib import import_module
    rid, req, _ = env
    async with AsyncSessionLocal() as db:
        other = User(restaurant_id=rid+1, username='outside-staff', hashed_password='unused',
                     full_name='Outside waiter', is_active=False, is_dismissed=True)
        db.add(other)
        await db.commit()
        outside_id = other.id
    payload = {'username': 'outside-staff', 'password': 'new-password', 'full_name': 'Yangi',
               'reuse_dismissed_user_id': outside_id, 'restaurant_id': rid+1}
    assert (await req('POST', '/users/', payload)).status_code == 409
    assert (await req('DELETE', f'/users/{rid+1}')).status_code == 200
    monkeypatch.setattr(import_module('app.services.staff'), 'log_audit_event', AsyncMock(return_value=None))
    username = f'audit-{rid}-waiter'
    attempted = await req('POST', '/users/', {**payload, 'username': username, 'reuse_dismissed_user_id': rid+1})
    assert attempted.status_code == 503
    async with AsyncSessionLocal() as db:
        for user_id, login in [(outside_id, 'outside-staff'), (rid+1, username)]:
            user = await db.get(User, user_id)
            assert user.username == login and user.released_username is None
            assert user.employment_status == 'dismissed'


def test_upgrade_classifies_only_dismissals_with_current_audit_evidence():
    engine = create_engine('sqlite://')
    with engine.begin() as conn:
        conn.exec_driver_sql('CREATE TABLE users(id INTEGER PRIMARY KEY, username TEXT, restaurant_id INTEGER, is_active BOOLEAN)')
        conn.exec_driver_sql('CREATE TABLE audit_logs(id INTEGER PRIMARY KEY, entity_type TEXT, entity_id TEXT, restaurant_id INTEGER, action TEXT, details TEXT)')
        for uid in range(1, 6):
            conn.execute(text('INSERT INTO users VALUES (:id, :name, 1, :active)'),
                         {'id': uid, 'name': f'user{uid}', 'active': uid == 4})
        for uid in [1, 2, 4]:
            conn.execute(text("INSERT INTO audit_logs(entity_type, entity_id, restaurant_id, action) VALUES('user', :id, 1, 'user_deactivated')"), {'id': str(uid)})
        for uid, fields in [(1, '["phone"]'), (2, '["is_active"]')]:
            conn.execute(text("INSERT INTO audit_logs(entity_type, entity_id, restaurant_id, action, details) VALUES ('user', :id, 1, 'user_updated', :details)"),
                         {'id': str(uid), 'details': '{"updated_fields":' + fields + '}'})
        conn.exec_driver_sql("INSERT INTO audit_logs(entity_type, entity_id, restaurant_id, action) VALUES ('user', '5', 2, 'user_deactivated')")
        _sync_schema_migrations(conn)
        assert conn.exec_driver_sql('SELECT id FROM users WHERE is_dismissed').scalars().all() == [1]
        # Later product actions are authoritative across subsequent startups.
        conn.exec_driver_sql('UPDATE users SET is_dismissed = FALSE WHERE id = 1')
        _sync_schema_migrations(conn)
        assert conn.exec_driver_sql('SELECT count(*) FROM users WHERE is_dismissed').scalar() == 0
