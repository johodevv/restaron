import httpx
import pytest

from app.services.network_info import NetworkInfoService
from test_audit_regressions import env

pytestmark = pytest.mark.anyio


@pytest.mark.parametrize('online,site,public_url,expected_site', [
    (True, True, 'https://choyxona.example', 'reachable'),
    (True, False, 'https://choyxona.example', 'unreachable'),
    (False, False, 'https://choyxona.example', 'unreachable'),
    (True, True, None, 'not_configured'),
    (True, 'starting', 'https://choyxona.example', 'unreachable'),  # answers, but not ready
])
async def test_server_internet_probe_is_admin_only_cached_and_checks_public_site(
        env, monkeypatch, online, site, public_url, expected_site):
    _, req, _ = env
    calls = []

    async def head(_, url):
        calls.append(url)
        if not online or 'google' in url:
            raise httpx.ConnectError('no connection')
        return httpx.Response(200)

    async def get(_, url, follow_redirects=False):
        calls.append(url)
        assert follow_redirects  # an http address redirected to https is still the site
        if not site:
            raise httpx.ConnectError('tunnel down')
        return httpx.Response(200, json={'ready': site is True})

    async def lan_info(self):
        return {'public_url': public_url}

    monkeypatch.setattr(httpx.AsyncClient, 'head', head)
    monkeypatch.setattr(httpx.AsyncClient, 'get', get)
    monkeypatch.setattr(NetworkInfoService, 'get_lan_info', lan_info)
    monkeypatch.setattr(NetworkInfoService, '_internet_result', None)
    monkeypatch.setattr(NetworkInfoService, '_internet_checked_at', 0.0)
    assert (await req('GET', '/stats/server-internet', role='waiter')).status_code == 403
    for _ in range(2):
        response = await req('GET', '/stats/server-internet')
        assert response.status_code == 200
        assert response.json() == {'internet': 'reachable' if online else 'unreachable',
                                   'public_site': expected_site, 'public_url': public_url}
    assert len(calls) == (3 if public_url else 2)
    if public_url:
        assert f'{public_url}/health' in calls
