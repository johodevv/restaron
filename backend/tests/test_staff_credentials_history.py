"""Staff access can be removed without rewriting the restaurant's cash history."""
from unittest.mock import AsyncMock

import pytest
from sqlalchemy import create_engine, inspect, select

from app.core.database import AsyncSessionLocal
from app.core.security import create_access_token
from app.core.staff_history_migration import allow_historical_ledger_actors
from app.models import Order, ReceiptArchive, User
from app.models.debt import Debt, DebtPaymentRecord
from app.models.deposit import DepositMovement
from app.models.user import StaffHistory
from test_audit_regressions import env as env


@pytest.mark.anyio
async def test_edit_credentials_revokes_old_session_and_checks_duplicate_first(env):
    from httpx import ASGITransport, AsyncClient
    from app.core.security import get_password_hash
    from app.main import app

    rid, req, _ = env
    staff_id = rid + 1
    async with AsyncSessionLocal() as db:
        user = await db.get(User, staff_id)
        user.hashed_password = get_password_hash('Local-before-834')
        await db.commit()
    old_username = f'audit-{rid}-waiter'
    async with AsyncClient(transport=ASGITransport(app=app), base_url='http://local') as client:
        async def login(username, password):
            return await client.post('/api/v1/auth/login', json={'username': username, 'password': password})

        old = await login(old_username, 'Local-before-834')
        assert old.status_code == 200, old.text
        old_auth = {'Authorization': 'Bearer ' + old.json()['access_token']}
        endpoint = f'/users/{staff_id}/credentials'
        denied = await req('PATCH', endpoint, {'username': 'updated-waiter'}, 'waiter')
        assert denied.status_code == 403
        duplicate = await req('PATCH', endpoint,
                              {'username': f'AUDIT-{rid}-CHEF', 'new_password': 'Local-after-835'})
        assert duplicate.status_code == 409
        assert (await login(old_username, 'Local-before-834')).status_code == 200
        saved = await req('PATCH', endpoint, {'username': 'updated-waiter', 'new_password': 'Local-after-835'})
        assert saved.status_code == 200, saved.text
        assert saved.json()['username'] == 'updated-waiter'
        assert 'password' not in saved.text
        assert (await client.get('/api/v1/auth/me', headers=old_auth)).status_code == 401
        assert (await login(old_username, 'Local-before-834')).status_code == 401
        assert (await login('updated-waiter', 'Local-before-834')).status_code == 401
        assert (await login('updated-waiter', 'Local-after-835')).status_code == 200


@pytest.mark.anyio
async def test_purge_waits_for_handover_then_preserves_sale_actor_and_money(env, monkeypatch):
    rid, req, create = env
    staff_id = rid + 1
    replacement = await req('POST', '/users/', {
        'username': f'receiver-{rid}', 'password': 'Local-receiver-834', 'full_name': 'Receiver',
    })
    assert replacement.status_code == 201, replacement.text
    transferred_to = replacement.json()['id']
    closed = await create()
    await req('POST', f"/orders/{closed['id']}/checkout", {'print_receipt': False})
    active = await create(table=rid + 1)
    async with AsyncSessionLocal() as db:
        debt = Debt(restaurant_id=rid, customer_name='Local customer', customer_phone='0100', amount=900)
        db.add(debt)
        await db.flush()
        db.add(DebtPaymentRecord(debt_id=debt.id, restaurant_id=rid, user_id=staff_id, amount=500))
        db.add(DepositMovement(restaurant_id=rid, table_id=rid, user_id=staff_id,
                               kind='received', amount=300, cash_amount=300))
        (await db.get(User, staff_id)).full_name = 'Changed after sale'
        await db.commit()
    endpoint = f'/users/{staff_id}/account'
    assert (await req('DELETE', endpoint)).status_code == 409
    assert (await req('DELETE', f'/users/{staff_id}')).status_code == 200
    blocked = await req('DELETE', endpoint)
    assert blocked.status_code == 409 and 'topshiring' in blocked.text
    assignment = await req('POST', f'/tables/{rid+1}/assignment', {'waiter_id': transferred_to})
    assert assignment.status_code == 200, assignment.text

    # A failed audit write must roll back both the staff deletion and the links.
    from app.services import staff_history
    real_audit = staff_history.log_audit_event
    monkeypatch.setattr(staff_history, 'log_audit_event', AsyncMock(return_value=None))
    assert (await req('DELETE', endpoint)).status_code == 503
    assert (await req('GET', f'/users/{staff_id}')).status_code == 200
    monkeypatch.setattr(staff_history, 'log_audit_event', real_audit)

    response = await req('DELETE', endpoint)
    assert response.status_code == 200, response.text
    assert (await req('GET', f'/users/{staff_id}')).status_code == 404
    assert (await req('GET', '/users/')).status_code == 200
    assert all(u['id'] != staff_id for u in (await req('GET', '/users/')).json())
    async with AsyncSessionLocal() as db:
        saved = await db.get(Order, closed['id'])
        assert saved.is_paid and saved.total == 11000 and saved.cash_amount == 11000
        assert saved.waiter_id is None and saved.historical_waiter_id == staff_id
        assert saved.waiter_name_snapshot == 'Audit waiter'
        assert (await db.get(Order, active['id'])).waiter_id == transferred_to
        receipt = await db.scalar(select(ReceiptArchive).where(
            ReceiptArchive.order_id == saved.id, ReceiptArchive.receipt_type == 'final_bill',
        ))
        assert receipt.waiter_name == 'Audit waiter'
        assert (await db.get(StaffHistory, staff_id)).full_name == 'Changed after sale'
        deposit = await db.scalar(select(DepositMovement).where(DepositMovement.kind == 'received'))
        debt_payment = await db.scalar(select(DebtPaymentRecord))
        assert (deposit.user_id, deposit.historical_user_id, deposit.cash_amount) == (None, staff_id, 300)
        assert (debt_payment.user_id, debt_payment.historical_user_id, debt_payment.amount) == (None, staff_id, 500)
    report = await req('GET', f'/stats/payments-report?restaurant_id={rid}&waiter_id={staff_id}')
    assert report.status_code == 200, report.text
    row = next(row for row in report.json()['rows'] if row['order_id'] == closed['id'])
    assert row['waiter_name'] == 'Audit waiter' and row['waiter_id'] == staff_id
    from httpx import ASGITransport, AsyncClient
    from app.main import app
    async with AsyncClient(transport=ASGITransport(app=app), base_url='http://local') as client:
        token = create_access_token({'sub': str(transferred_to), 'role': 'waiter'})
        history = await client.get(f"/api/v1/orders/{closed['id']}", headers={'Authorization': 'Bearer ' + token})
        assert history.status_code == 409
    new = await req('POST', '/users/', {
        'username': f'audit-{rid}-waiter', 'password': 'Local-new-person-834', 'full_name': 'New person',
    })
    assert new.status_code == 201 and new.json()['id'] != staff_id
    from datetime import datetime, timedelta, timezone
    now = datetime.now(timezone.utc)
    start = (now - timedelta(hours=1)).isoformat().replace('+00:00', 'Z')
    end = (now + timedelta(minutes=1)).isoformat().replace('+00:00', 'Z')
    params = f'restaurant_id={rid}&from_at={start}&to_at={end}'
    for use_archive in (True, False):
        if not use_archive:
            # Legacy installation still has recorded order identity and name.
            async with AsyncSessionLocal() as db:
                archive = await db.scalar(select(ReceiptArchive).where(
                    ReceiptArchive.order_id == closed['id'], ReceiptArchive.receipt_type == 'final_bill'))
                await db.delete(archive)
                await db.commit()
        result = await req('GET', '/stats/reports/employees?' + params)
        assert result.status_code == 200, result.text
        row = next(row for row in result.json()['rows'] if closed['id'] in row['order_ids'])
        assert row['identity'] == staff_id and row['name'] == 'Audit waiter'
        assert row['sales_amount'] == '11000.00'
        detail = await req('GET', f"/stats/report-orders/{closed['id']}")
        assert detail.status_code == 200 and detail.json()['employee'] == 'Audit waiter'


def test_legacy_ledger_migration_preserves_rows_constraints_and_indexes(tmp_path):
    db = create_engine(f'sqlite:///{(tmp_path / "legacy.db").as_posix()}')
    with db.begin() as connection:
        connection.exec_driver_sql('PRAGMA foreign_keys=ON')
        connection.exec_driver_sql('BEGIN IMMEDIATE')
        connection.exec_driver_sql('CREATE TABLE users (id INTEGER PRIMARY KEY)')
        connection.exec_driver_sql('INSERT INTO users VALUES (1)')
        for table in ('debt_payments', 'deposit_movements'):
            connection.exec_driver_sql(f'CREATE TABLE {table} (id INTEGER PRIMARY KEY, '
                                       'user_id INTEGER NOT NULL REFERENCES users(id), amount FLOAT NOT NULL, historical_user_id INTEGER)')
            connection.exec_driver_sql(f'CREATE INDEX ix_{table}_actor ON {table}(user_id)')
            connection.exec_driver_sql(f'INSERT INTO {table} VALUES (14, 1, 42000, NULL)')
        allow_historical_ledger_actors(connection)
        allow_historical_ledger_actors(connection)
        for table in ('debt_payments', 'deposit_movements'):
            schema = inspect(connection)
            assert 'users' == schema.get_foreign_keys(table)[0]['referred_table']
            assert schema.get_indexes(table)[0]['name'] == f'ix_{table}_actor'
            assert connection.exec_driver_sql(f'SELECT * FROM {table}').one() == (14, 1, 42000, None)
            connection.exec_driver_sql(f'UPDATE {table} SET user_id=NULL, historical_user_id=1')
        connection.exec_driver_sql('DELETE FROM users WHERE id=1')
        assert not connection.exec_driver_sql('PRAGMA foreign_key_check').all()
    db.dispose()
