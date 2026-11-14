import pytest
from sqlalchemy import event
from test_audit_regressions import env
from app.core.database import engine

pytestmark = pytest.mark.anyio


async def test_pos_snapshot_matches_existing_views_with_fewer_queries(env):
    rid, req, create = env
    await create()
    counts = []
    def capture(*args): counts.append(1)
    event.listen(engine.sync_engine, 'before_cursor_execute', capture)
    try:
        expected = {}
        for key, path in (
            ('tables', f'/tables/?restaurant_id={rid}'),
            ('orders', f'/orders/?restaurant_id={rid}&active_only=true&limit=300&include_items=true'),
            ('ready_orders', f'/orders/?restaurant_id={rid}&ready_for_delivery=true&limit=300&include_items=true'),
            ('calls', f'/orders/calls?restaurant_id={rid}'),
        ):
            response = await req('GET', path, role='waiter')
            assert response.status_code == 200, response.text
            expected[key] = response.json()
        original_queries = len(counts)
        counts.clear()
        response = await req('GET', f'/pos/state?restaurant_id={rid}', role='waiter')
        assert response.status_code == 200, response.text
        for key, value in expected.items():
            assert response.json()[key] == value
        # Auth now uses one read instead of two for each standalone endpoint;
        # compare to those improved views, retaining the shared POS snapshot.
        assert len(counts) <= original_queries - 2, (len(counts), original_queries)
    finally:
        event.remove(engine.sync_engine, 'before_cursor_execute', capture)


async def test_pos_snapshot_keeps_role_and_restaurant_boundaries(env):
    rid, req, create = env
    order = await create()
    denied = await req('GET', f'/pos/state?restaurant_id={rid}', role='chef')
    assert denied.status_code == 403
    response = await req('GET', f'/pos/state?restaurant_id={rid+1}', role='waiter')
    assert response.status_code == 200, response.text
    data = response.json()
    assert {t['restaurant_id'] for t in data['tables']} == {rid}
    assert [o['id'] for o in data['orders']] == [order['id']]
    cashier = await req('GET', f'/pos/state?restaurant_id={rid}', role='cashier')
    assert cashier.status_code == 200
    assert cashier.json()['calls'] == []


async def test_pos_uses_schema_serializer_without_recursive_python_encoding(env, monkeypatch):
    import fastapi.routing
    rid, req, create = env
    await create()
    original = fastapi.routing.jsonable_encoder
    encodings = []
    def capture(value, *args, **kwargs):
        encodings.append(1)
        return original(value, *args, **kwargs)
    monkeypatch.setattr(fastapi.routing, 'jsonable_encoder', capture)
    response = await req('GET', f'/pos/state?restaurant_id={rid}', role='waiter')
    assert response.status_code == 200, response.text
    assert response.json()['orders'][0]['items'][0]['menu_item_name'] == 'Osh'
    assert response.json()['tables'][0]['qr_token']
    assert not encodings
