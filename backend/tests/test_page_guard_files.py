"""The page guard (frontend/public/sw.js) and its message page are served so that phones
always get the current version: JavaScript type, never cached by the browser or Cloudflare."""
import pytest
from fastapi.testclient import TestClient

import app.main as main

ROUTES = {getattr(route, 'path', None) for route in main.app.routes}
pytestmark = pytest.mark.skipif('/sw.js' not in ROUTES, reason='frontend/dist is missing: the app serves no pages')


@pytest.fixture
def client(tmp_path, monkeypatch):
    (tmp_path / 'index.html').write_text('<html>app</html>', encoding='utf-8')
    (tmp_path / 'sw.js').write_text("self.addEventListener('fetch', () => {});", encoding='utf-8')
    (tmp_path / 'offline.html').write_text('<html data-reason="">x</html>', encoding='utf-8')
    monkeypatch.setattr(main, 'frontend_dist', str(tmp_path))
    return TestClient(main.app), tmp_path


def test_service_worker_is_javascript_and_never_cached(client):
    http, _ = client
    response = http.get('/sw.js')
    assert response.status_code == 200
    assert response.headers['content-type'].startswith('text/javascript')
    assert 'no-store' in response.headers['cache-control']
    assert "addEventListener('fetch'" in response.text


def test_offline_page_is_html_and_never_cached(client):
    http, _ = client
    response = http.get('/offline.html')
    assert response.status_code == 200
    assert response.headers['content-type'].startswith('text/html')
    assert 'no-store' in response.headers['cache-control']
    assert 'data-reason=""' in response.text


def test_missing_guard_files_are_404_not_the_app_page(client):
    http, folder = client
    (folder / 'sw.js').unlink()
    (folder / 'offline.html').unlink()
    assert http.get('/sw.js').status_code == 404
    assert http.get('/offline.html').status_code == 404
