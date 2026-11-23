import httpx
import pytest

from app.services.network_info import NetworkInfoService
from test_audit_regressions import env

pytestmark = pytest.mark.anyio


@pytest.mark.parametrize('online', [True, False])
async def test_server_internet_probe_is_admin_only_and_cached(env, monkeypatch, online):
    _, req, _ = env
    calls = []

    async def head(_, url):
        calls.append(url)
        if not online or 'google' in url:
            raise httpx.ConnectError('no connection')
        return httpx.Response(200)

    monkeypatch.setattr(httpx.AsyncClient, 'head', head)
    monkeypatch.setattr(NetworkInfoService, '_internet_result', None)
    monkeypatch.setattr(NetworkInfoService, '_internet_checked_at', 0.0)
    assert (await req('GET', '/stats/server-internet', role='waiter')).status_code == 403
    for _ in range(2):
        response = await req('GET', '/stats/server-internet')
        assert response.status_code == 200
        assert response.json() == {'internet': 'reachable' if online else 'unreachable'}
    assert len(calls) == 2
