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
        assert len(counts) <= original_queries - 4, (len(counts), original_queries)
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
