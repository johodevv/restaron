import asyncio

import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.exc import IntegrityError
from test_audit_regressions import env

pytestmark = pytest.mark.anyio


async def test_canonical_username_create_and_login(env):
    rid, req, _ = env
    body=dict(username='AuditTwin', full_name='Test account',password='SafeTest123!',role='waiter',restaurant_id=rid)
    assert (await req('POST','/users/',body)).status_code==201
    for equivalent in ('audittwin',' AUDITTWIN ', 'ＡｕｄｉｔＴｗｉｎ'):
        assert (await req('POST','/users/',{**body,'username':equivalent})).status_code==409
        login=await req('POST','/auth/login',{'username':equivalent,'password':body['password']},role=None)
        assert login.status_code==200,login.text
    parallel=await asyncio.gather(*(req('POST','/users/',{**body,'username':'ParallelLogin'}) for _ in range(5)))
    assert [r.status_code for r in parallel].count(201)==1
    assert [r.status_code for r in parallel].count(409)==4
    for invalid in ('   ', ' a '):
        assert (await req('POST','/users/',{**body,'username':invalid})).status_code==422


@pytest.mark.parametrize('endpoint',['notifications','debts'])
@pytest.mark.parametrize('query',['limit=-1','limit=0','limit=201','offset=-1'])
async def test_invalid_pagination_is_rejected(env, endpoint, query):
    rid, req, _ = env
    assert (await req('GET',f'/{endpoint}/?restaurant_id={rid}&{query}')).status_code==422


async def test_username_migration_preserves_ids_and_refuses_collisions(tmp_path):
    from app.core.usernames import migrate_username_keys
    engine=create_engine('sqlite:///'+str(tmp_path/'migration.db'))
    try:
        with engine.begin() as conn:
            conn.execute(text('CREATE TABLE users(id INTEGER PRIMARY KEY, username TEXT, hashed_password TEXT)'))
            conn.execute(text("INSERT INTO users VALUES(1,'AuditTwin','unchanged'),(2,'audittwin','other')"))
        with pytest.raises(RuntimeError,match='collision'):
            with engine.begin() as conn:
                migrate_username_keys(conn)
        with engine.begin() as conn:
            assert len(conn.execute(text('PRAGMA table_info(users)')).all())==3
            conn.execute(text("UPDATE users SET username='OtherName' WHERE id=2"))
            migrate_username_keys(conn)
            migrate_username_keys(conn)  # restart is harmless
            assert conn.execute(text('SELECT id,username,hashed_password,username_key FROM users ORDER BY id')).all()==[
                (1,'AuditTwin','unchanged','audittwin'),(2,'OtherName','other','othername')]
        with pytest.raises(IntegrityError):
            with engine.begin() as conn:
                conn.execute(text("INSERT INTO users VALUES(3,'AUDITTWIN','unused','audittwin')"))
    finally:
        engine.dispose()


async def test_pages_with_equal_timestamps_have_stable_order_and_full_debt_totals(env):
    from datetime import datetime, timezone
    from app.core.database import AsyncSessionLocal
    from app.models.debt import Debt
    from app.models.notification import Notification, NotificationTarget, NotificationType
    rid, req, _ = env
    now=datetime.now(timezone.utc)
    async with AsyncSessionLocal() as db:
        for i in range(5):
            db.add(Debt(restaurant_id=rid,customer_name=f'Test {i}',customer_phone='+998900000001',
                amount=100,paid_amount=0,remaining_amount=100,status='unpaid',created_at=now))
            db.add(Notification(restaurant_id=rid,target=NotificationTarget.ALL_STAFF,
                title='Test',message='Test',type=NotificationType.SYSTEM_ALERT,created_at=now))
        await db.commit()
    for endpoint in ('debts','notifications'):
        pages=[]
        for offset in (0,2,4):
            result=await req('GET',f'/{endpoint}/?restaurant_id={rid}&limit=2&offset={offset}')
            assert result.status_code==200
            pages.extend(row['id'] for row in result.json())
        assert len(pages)==len(set(pages))==5
        assert pages==sorted(pages,reverse=True)
    stats=(await req('GET',f'/debts/stats?restaurant_id={rid}')).json()
    assert stats['total_debt_amount']==500 and stats['total_remaining_amount']==500


async def test_unicode_casefold_is_consistent():
    from app.core.usernames import canonical_username
    assert canonical_username(' Straße ') == canonical_username('STRASSE')
    assert canonical_username('Cafe\u0301') == canonical_username('Café')


async def test_unicode_expansion_is_validated_before_database_write(env):
    rid, req, _ = env
    # NFKC expands this single Arabic presentation character to 18 codepoints.
    # The input fits username(50), but its key exceeds portable VARCHAR(150).
    body=dict(username='\ufdfa'*10,full_name='Test account',password='SafeTest123!',
              role='waiter',restaurant_id=rid)
    result=await req('POST','/users/',body)
    assert result.status_code==422


async def test_username_migration_rejects_oversized_keys_before_ddl(tmp_path):
    from app.core.usernames import migrate_username_keys
    engine=create_engine('sqlite:///'+str(tmp_path/'long_key.db'))
    try:
        with engine.begin() as conn:
            conn.execute(text('CREATE TABLE users(id INTEGER PRIMARY KEY, username TEXT)'))
            conn.execute(text('INSERT INTO users VALUES(1,:name)'),{'name':'\ufdfa'*10})
        with pytest.raises(RuntimeError,match='too long'):
            with engine.begin() as conn:
                migrate_username_keys(conn)
        with engine.connect() as conn:
            assert len(conn.execute(text('PRAGMA table_info(users)')).all())==2
    finally:
        engine.dispose()
