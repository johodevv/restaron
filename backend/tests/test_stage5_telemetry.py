import asyncio
import sys
import pytest
from httpx import AsyncClient, ASGITransport
from test_audit_regressions import env
from app.main import app
from app.core import telemetry
from app.core.telemetry import RequestTimingMiddleware
from app.core.database import AsyncSessionLocal, is_sqlite
from app.core.security import create_access_token
from app.models import User

pytestmark = pytest.mark.anyio


@pytest.mark.parametrize('detailed_headers', [False, True])
async def test_origin_clock_is_available_without_performance_headers(monkeypatch, detailed_headers):
    from app.core import telemetry
    monkeypatch.setattr(telemetry, 'time', lambda: 1796558863.125)

    async def endpoint(scope, receive, send):
        await send({'type': 'http.response.start', 'status': 200, 'headers': []})
        await send({'type': 'http.response.body', 'body': b'[]'})

    middleware = RequestTimingMiddleware(endpoint, detailed_headers=detailed_headers)
    async with AsyncClient(transport=ASGITransport(app=middleware), base_url='http://test') as client:
        response = await client.get('/api/v1/tables/')
    assert response.headers['x-restaron-time'] == '1796558863125'


async def test_missing_system_probe_never_returns_fabricated_cpu(env, monkeypatch):
    rid, req, _ = env
    monkeypatch.setitem(sys.modules, 'psutil', None)
    response = await req('GET', '/stats/server-health')
    assert response.status_code == 200
    assert response.json()['cpu_usage_percent'] is None
    assert response.json()['measurement_available'] is False


async def test_parallel_requests_get_distinct_ids_and_isolated_timings(env):
    rid, req, _ = env
    telemetry.samples.clear()
    payload = {'restaurant_id': rid, 'order_type': 'takeaway',
               'items': [{'menu_item_id': rid, 'quantity': 1}]}
    results = await asyncio.gather(*(req('POST', '/orders/waiter-create', payload) for _ in range(5)))
    assert all(r.status_code == 201 for r in results)
    assert len({r.headers['x-request-id'] for r in results}) == 5
    assert all('server-timing' not in r.headers for r in results)
    rows = [r for r in telemetry.samples if r['route'] == '/orders/waiter-create']
    assert len(rows) == 5, [r['route'] for r in telemetry.samples]
    assert all(r['sql_count'] > 5 and r['sql_ms'] > 0 and r['session_ms'] > 0 for r in rows)
    assert all(r['commit_ms'] > 0 for r in rows)
    # Parallel writers wait in SQLite's writer queue, or for the restaurant lock on PostgreSQL.
    wait = 'gate_ms' if is_sqlite else 'tenant_lock_ms'
    assert max(r[wait] for r in rows) > 0
    assert all(r['elapsed_ms'] >= r[wait] for r in rows)
    assert telemetry.current.get() is None


async def test_samples_are_bounded_and_do_not_store_unknown_urls_or_secrets():
    async def endpoint(scope, receive, send):
        await send({'type': 'http.response.start', 'status': 404, 'headers': []})
        await send({'type': 'http.response.body', 'body': b'no'})
    middleware = RequestTimingMiddleware(endpoint, detailed_headers=True)
    telemetry.samples.clear()
    async with AsyncClient(transport=ASGITransport(app=middleware), base_url='http://test') as client:
        for i in range(520):
            response = await client.get(f'/api/private-{i}?token=secret-value')
    assert 'sql_ms;dur=' in response.headers['server-timing']
    assert len(telemetry.samples) == 512
    snapshot = telemetry.timing_snapshot()
    assert len(snapshot['groups']) == 1
    assert 'secret-value' not in str(snapshot)
    assert 'private-' not in str(snapshot)
    assert telemetry.current.get() is None


async def test_telemetry_requires_developer_access(env):
    rid, req, _ = env
    for role in ('waiter', 'cashier', 'chef', 'admin'):
        assert (await req('GET', '/stats/request-timings', role=role)).status_code == 403


async def test_developer_can_read_diagnostics_and_log_tail_is_bounded_and_redacted(env, monkeypatch, tmp_path):
    rid, req, _ = env
    async with AsyncSessionLocal() as db:
        db.add(User(id=rid+8, username=f'dev-{rid}', full_name='Test developer', role='developer',
                    hashed_password='unused', is_active=True, is_approved=True))
        await db.commit()
    token = create_access_token({'sub': str(rid+8), 'role': 'developer'})
    async with AsyncClient(transport=ASGITransport(app=app), base_url='http://test') as client:
        response = await client.get('/api/v1/stats/request-timings', headers={'Authorization': 'Bearer '+token})
    assert response.status_code == 200
    assert response.json()['capacity'] == 512
    monkeypatch.chdir(tmp_path)
    (tmp_path/'error.log').write_text('x'*1_000_000+'\n'+'GET /?token=private-token\n'*30, encoding='utf-8')
    health = (await req('GET', '/stats/server-health')).json()
    assert len(health['recent_errors']) == 20
    assert 'private-token' not in str(health['recent_errors'])
    assert all('[redacted]' in line for line in health['recent_errors'])


async def test_failed_request_cannot_leak_timing_context_to_the_next_request():
    async def failure(scope, receive, send):
        raise RuntimeError('Controlled telemetry failure')
    middleware = RequestTimingMiddleware(failure)
    async with AsyncClient(transport=ASGITransport(app=middleware), base_url='http://test') as client:
        with pytest.raises(RuntimeError, match='Controlled telemetry failure'):
            await client.get('/api/failure')
    assert telemetry.samples[-1]['status'] == 500
    assert telemetry.current.get() is None
