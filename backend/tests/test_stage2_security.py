"""Bound request resources and authenticate table event streams before registration."""
import importlib
import logging
import pytest
from httpx import AsyncClient, ASGITransport
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect
from test_audit_regressions import env
from app.main import app
from app.core.logging import RedactTokenFilter

pytestmark = pytest.mark.anyio


async def test_large_declared_body_rejected_with_cors_before_auth(env):
    async with AsyncClient(transport=ASGITransport(app=app), base_url='http://test') as c:
        r = await c.post('/api/v1/auth/login', content=b'{}', headers={
            'Content-Type': 'application/json', 'Content-Length': str(9*1024*1024),
            'Origin': 'http://localhost:5173'})
    assert r.status_code == 413
    assert r.headers['access-control-allow-origin'] == 'http://localhost:5173'


async def test_chunked_body_stops_reading_at_limit(env):
    consumed = 0
    async def body():
        nonlocal consumed
        yield b'{"username":"'
        for _ in range(160):
            consumed += 1
            yield b'x' * 65536
        yield b'","password":"wrong"}'
    async with AsyncClient(transport=ASGITransport(app=app), base_url='http://test') as c:
        r = await c.post('/api/v1/auth/login', content=body(), headers={'Content-Type': 'application/json'})
    assert r.status_code == 413
    assert consumed < 160


async def test_large_multipart_text_rejected_before_auth(env):
    rid, _, _ = env
    async with AsyncClient(transport=ASGITransport(app=app), base_url='http://test') as c:
        r = await c.post(f'/api/v1/menu/items/{rid}/image', files={
            'file': ('test.png', b'not-an-image', 'image/png'), 'extra': (None, 'x'*(2*1024*1024))})
    assert r.status_code == 400
    assert 'maximum size' in r.text.lower()


async def test_guest_websocket_requires_matching_qr_token(env):
    rid, _, _ = env
    client = TestClient(app)
    for query in ('', '&qr_token=incorrect', f'&qr_token=qr-{rid+1}'):
        with pytest.raises(WebSocketDisconnect) as error:
            with client.websocket_connect(f'/api/v1/ws/{rid}?table_id={rid}{query}') as ws:
                ws.receive_json()
        assert error.value.code == 4403
    with client.websocket_connect(f'/api/v1/ws/{rid}?table_id={rid}&qr_token=qr-{rid}') as ws:
        welcome = ws.receive_json()
        assert welcome['type'] == 'connection_established' and welcome['role'] == 'guest'
        ws.send_json({'type': 'ping'})
        assert ws.receive_json()['type'] == 'pong'


async def test_aggregate_login_limit_allows_thirty_distinct_staff_names(env, monkeypatch):
    rate = importlib.import_module('app.core.rate_limit')
    monkeypatch.setattr(rate, 'rate_limiter_storage', rate.InMemoryRateLimiter())
    async with AsyncClient(transport=ASGITransport(app=app), base_url='http://test') as c:
        statuses = [(await c.post('/api/v1/auth/login', json={
            'username': f'nonexistent-{i}', 'password': 'incorrect-password'})).status_code for i in range(121)]
    assert statuses[:30] == [401]*30
    assert statuses[:120] == [401]*120
    assert statuses[120] == 429


async def test_qr_and_landing_tokens_are_redacted_in_logs():
    for url in ['/ws/1?table_id=1&qr_token=private-qr', '/?table=private-qr']:
        record = logging.LogRecord('uvicorn.error', logging.INFO, '', 0, url, (), None)
        RedactTokenFilter().filter(record)
        assert 'private-qr' not in record.getMessage()


async def test_existing_hs256_token_format_still_authenticates(env):
    import base64
    import hashlib
    import hmac
    import json
    import time
    from app.core.config import settings
    rid, _, _ = env
    def segment(value):
        return base64.urlsafe_b64encode(json.dumps(value, separators=(',', ':')).encode()).rstrip(b'=')
    header = segment({'alg': 'HS256', 'typ': 'JWT'})
    payload = segment({'sub': str(rid), 'role': 'admin', 'iat': time.time(), 'exp': time.time()+300,
                       'jti': 'legacy-jose-compatible-token'})
    message = header+b'.'+payload
    signature = base64.urlsafe_b64encode(hmac.new(settings.SECRET_KEY.encode(), message, hashlib.sha256).digest()).rstrip(b'=')
    async with AsyncClient(transport=ASGITransport(app=app), base_url='http://test') as c:
        r = await c.get('/api/v1/auth/me', headers={'Authorization': 'Bearer '+(message+b'.'+signature).decode()})
    assert r.status_code == 200 and r.json()['id'] == rid


async def test_deferred_database_commit_precedes_response_headers(env):
    from app.core.database import AsyncSessionLocal
    from app.models import Order
    from app.core.security import create_access_token
    rid, _, create = env
    order = await create()
    observed = []
    async def checked_app(scope, receive, send):
        async def checked_send(message):
            if message['type'] == 'http.response.start':
                async with AsyncSessionLocal() as db:
                    observed.append((await db.get(Order, order['id'])).kitchen_note)
            await send(message)
        await app(scope, receive, checked_send)
    async with AsyncClient(transport=ASGITransport(app=checked_app), base_url='http://test') as c:
        r = await c.patch(f"/api/v1/orders/{order['id']}/notes", json={'kitchen_note': 'committed-before-headers'},
            headers={'Authorization': 'Bearer '+create_access_token({'sub': str(rid), 'role': 'admin'})})
    assert r.status_code == 200
    assert observed == ['committed-before-headers']
