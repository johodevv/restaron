"""Authentication query budget with persistent revocation and user changes."""
import time
import pytest
from httpx import AsyncClient, ASGITransport
from sqlalchemy import event
from fastapi.security import HTTPAuthorizationCredentials

from app.main import app
from app.core.database import AsyncSessionLocal, engine
from app.core import security
from app.models import User
from app.models.token_revocation import TokenRevocation
from test_audit_regressions import env

pytestmark = pytest.mark.anyio


async def test_current_user_and_revocation_require_one_read(env):
    rid, req, _ = env
    statements = []
    def capture(conn, cursor, statement, parameters, context, executemany):
        if statement.lstrip().upper().startswith('SELECT'):
            statements.append(1)
    event.listen(engine.sync_engine, 'before_cursor_execute', capture)
    try:
        response = await req('GET', '/auth/me')
    finally:
        event.remove(engine.sync_engine, 'before_cursor_execute', capture)
    assert response.status_code == 200 and response.json()['id'] == rid
    assert len(statements) == 1


@pytest.mark.parametrize('change,expected', [('revoked', 401), ('auth_version', 401),
    ('disabled', 403), ('role', 401), ('unapproved', 403)])
async def test_next_request_observes_database_security_change(env, monkeypatch, change, expected):
    rid, _, _ = env
    monkeypatch.setattr(security, '_blacklisted_jtis', {})
    monkeypatch.setattr(security, '_user_revocation_timestamps', {})
    token = security.create_access_token({'sub': str(rid+1), 'role': 'waiter'})
    payload = security.decode_token(token)
    async with AsyncClient(transport=ASGITransport(app=app), base_url='http://auth-test',
            headers={'Authorization': 'Bearer '+token}) as client:
        assert (await client.get('/api/v1/auth/me')).status_code == 200
        async with AsyncSessionLocal() as db:
            user = await db.get(User, rid+1)
            if change == 'revoked':
                db.add(TokenRevocation(jti=payload['jti'], expires_at=time.time()+3600))
            elif change == 'auth_version':
                user.tokens_valid_after = time.time()+1
            elif change == 'disabled':
                user.is_active = False
            elif change == 'role':
                user.role = 'cashier'
            else:
                user.is_approved = False
            await db.commit()
        result = await client.get('/api/v1/auth/me')
        assert result.status_code == expected, (change, result.text)
    # Optional auth must apply the same database-backed policy.
    async with AsyncSessionLocal() as db:
        result = await security.get_optional_current_user(request=None,
            credentials=HTTPAuthorizationCredentials(scheme='Bearer', credentials=token), db=db)
        assert result is None


async def test_revoked_token_does_not_block_another_session_for_same_user(env):
    rid, _, _ = env
    revoked = security.create_access_token({'sub': str(rid), 'role': 'admin'})
    valid = security.create_access_token({'sub': str(rid), 'role': 'admin'})
    async with AsyncSessionLocal() as db:
        db.add(TokenRevocation(jti=security.decode_token(revoked)['jti'], expires_at=time.time()+3600))
        await db.commit()
    async with AsyncClient(transport=ASGITransport(app=app), base_url='http://auth-test') as client:
        for token, status in [(valid, 200), (revoked, 401), (valid, 200)]:
            result = await client.get('/api/v1/auth/me', headers={'Authorization': 'Bearer '+token})
            assert result.status_code == status, result.text


async def test_existing_token_without_jti_keeps_user_checks(env):
    from datetime import datetime, timezone, timedelta
    import jwt
    from app.core.config import settings
    rid, _, _ = env
    token = jwt.encode({'sub': str(rid), 'role': 'admin', 'iat': time.time(),
        'exp': datetime.now(timezone.utc)+timedelta(minutes=5)},
        settings.SECRET_KEY, algorithm=settings.ALGORITHM)
    async with AsyncClient(transport=ASGITransport(app=app), base_url='http://auth-test',
            headers={'Authorization': 'Bearer '+token}) as client:
        assert (await client.get('/api/v1/auth/me')).status_code == 200
        async with AsyncSessionLocal() as db:
            user = await db.get(User, rid)
            user.is_active = False
            await db.commit()
        assert (await client.get('/api/v1/auth/me')).status_code == 403


async def test_missing_user_cannot_authenticate_with_signed_token(env):
    rid, _, _ = env
    token = security.create_access_token({'sub': str(rid+999), 'role': 'admin'})
    async with AsyncClient(transport=ASGITransport(app=app), base_url='http://auth-test') as client:
        response = await client.get('/api/v1/auth/me', headers={'Authorization': 'Bearer '+token})
        assert response.status_code == 401
    async with AsyncSessionLocal() as db:
        assert await security.get_optional_current_user(request=None,
            credentials=HTTPAuthorizationCredentials(scheme='Bearer', credentials=token), db=db) is None
