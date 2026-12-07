from unittest.mock import AsyncMock

import pytest
from app.core.database import AsyncSessionLocal
from app.models import Category, MenuItem
from app.websockets.manager import ConnectionManager
from test_audit_regressions import env


pytestmark = pytest.mark.anyio


async def test_legacy_public_menu_routes_cannot_bypass_customer_visibility(env):
    rid,request,_=env
    async with AsyncSessionLocal() as db:
        (await db.get(Category,rid)).show_on_landing=True
        (await db.get(MenuItem,rid+2)).show_on_customer_menu=False
        await db.commit()
    full=await request('GET',f'/menu/full/{rid}',role=None)
    assert full.status_code==200
    assert rid+2 not in {item['id'] for category in full.json() for item in category['items']}
    category=await request('GET',f'/menu/categories/{rid}',role=None)
    assert rid+2 not in {item['id'] for item in category.json()['items']}
    hidden=await request('GET',f'/menu/categories/{rid+1}',role=None)
    assert hidden.status_code==404
    assert not (await request('GET',f'/menu/categories?restaurant_id={rid+1}',role=None)).json()
    staff=await request('GET',f'/menu/full/{rid}',role='waiter')
    assert rid+2 in {item['id'] for category in staff.json() for item in category['items']}


async def test_public_menu_hides_categories_and_dishes_but_staff_can_order_them(env):
    rid, request, create = env
    async with AsyncSessionLocal() as db:
        category = await db.get(Category, rid)
        category.show_on_landing = True
        hidden_category = await db.get(Category, rid + 1)
        hidden_category.restaurant_id = rid
        hidden_category.show_on_landing = False
        (await db.get(MenuItem, rid + 2)).show_on_customer_menu = False
        (await db.get(MenuItem, rid + 3)).is_stop_list = True
        await db.commit()

    public = await request('GET', f'/menu/customer/{rid}', role=None)
    assert public.status_code == 200, public.text
    assert [category['id'] for category in public.json()] == [rid]
    assert [item['id'] for item in public.json()[0]['items']] == [rid]
    staff = await request('GET', f'/menu/full/{rid}', role='waiter')
    assert {category['id'] for category in staff.json()} == {rid, rid + 1}
    assert any(item['id'] == rid + 2 for category in staff.json() for item in category['items'])
    order = await create([{'menu_item_id': rid + 2, 'quantity': 1}])
    assert order['items'][0]['menu_item_id'] == rid + 2


async def test_visibility_toggle_persists_and_notifies_after_commit(env, monkeypatch):
    from app.websockets.manager import manager

    rid, request, _ = env
    notified = []

    async def receive(restaurant_id):
        async with AsyncSessionLocal() as db:
            item = await db.get(MenuItem, rid)
            notified.append((restaurant_id, item.show_on_customer_menu))

    monkeypatch.setattr(manager, 'broadcast_menu_updated', receive)
    changed = await request('PATCH', f'/menu/categories/{rid}', {'show_on_landing': True})
    assert changed.status_code == 200, changed.text
    for role in (None, 'waiter', 'cashier', 'chef'):
        response = await request('PATCH', f'/menu/items/{rid}', {'show_on_customer_menu': False}, role=role)
        assert response.status_code in (401, 403), response.text
    hidden = await request('PATCH', f'/menu/items/{rid}', {'show_on_customer_menu': False})
    assert hidden.status_code == 200 and not hidden.json()['show_on_customer_menu']
    assert notified[-1] == (rid, False)
    public = (await request('GET', f'/menu/customer/{rid}', role=None)).json()
    assert all(item['id'] != rid for category in public for item in category['items'])
    assert (await request('PATCH', f'/menu/items/{rid}', {'show_on_customer_menu': None})).status_code == 422
    shown = await request('PATCH', f'/menu/items/{rid}', {'show_on_customer_menu': True})
    assert shown.status_code == 200, shown.text
    assert notified[-1] == (rid, True)
    assert (await request('PATCH', f'/menu/categories/{rid}', {'show_on_landing': False})).status_code == 200
    assert (await request('GET', f'/menu/customer/{rid}', role=None)).json() == []
    assert any(category['id'] == rid for category in (await request('GET', f'/menu/full/{rid}')).json())


async def test_new_dish_visibility_and_other_restaurant_do_not_mix(env):
    rid, request, _ = env
    await request('PATCH', f'/menu/categories/{rid}', {'show_on_landing': True})
    result = await request('POST', '/menu/items', {
        'category_id': rid, 'name': 'Staff-only plate', 'price': 1000,
        'show_on_customer_menu': False,
    })
    assert result.status_code == 201, result.text
    hidden_id = result.json()['id']
    assert not result.json()['show_on_customer_menu']
    public = (await request('GET', f'/menu/customer/{rid}', role=None)).json()
    assert all(item['id'] != hidden_id for category in public for item in category['items'])
    assert (await request('GET', f'/menu/customer/{rid + 1}', role=None)).json() == []


async def test_public_menu_refresh_contains_only_event_type_and_correct_tenant(monkeypatch):
    manager = ConnectionManager()
    guest, staff, another_restaurant = object(), object(), object()
    manager._restaurant_connections = {1: {guest, staff}, 2: {another_restaurant}}
    send = AsyncMock()
    monkeypatch.setattr(manager, '_broadcast_to_sockets', send)
    await manager.broadcast_menu_updated(1)
    recipients, message = send.await_args.args
    assert set(recipients) == {guest, staff}
    assert message == {'type': 'menu_updated'}


def test_menu_visibility_migration_preserves_legacy_names_prices_and_categories(tmp_path):
    from sqlalchemy import create_engine
    from sqlalchemy.orm import Session
    from app.core.database import Base, _sync_schema_migrations
    from app.models import Restaurant

    engine = create_engine('sqlite:///' + str(tmp_path / 'old.db'))
    try:
        Base.metadata.create_all(engine)
        with Session(engine) as db:
            db.add(Restaurant(id=1, name='Existing restaurant', slug='existing-restaurant'))
            db.flush()
            db.add(Category(id=1, restaurant_id=1, name='Existing category', show_on_landing=False))
            db.flush()
            db.add(MenuItem(id=1, category_id=1, name='Existing dish', price=17000))
            db.commit()
        with engine.begin() as connection:
            # Older import tools omit the new field. Its database default must
            # also match the SQL predicate used by the public menu.
            connection.exec_driver_sql("""
                INSERT INTO menu_items(id, category_id, name, price, kitchen_station, is_weighted, unit, is_deleted)
                VALUES(2, 1, 'Legacy import', 15000, 'hot_kitchen', 0, 'dona', 0)
            """)
            assert connection.exec_driver_sql(
                'SELECT show_on_customer_menu FROM menu_items WHERE id=2 AND show_on_customer_menu=TRUE').scalar() == 1
            connection.exec_driver_sql('DELETE FROM menu_items WHERE id=2')
            connection.exec_driver_sql('ALTER TABLE menu_items DROP COLUMN show_on_customer_menu')
            connection.exec_driver_sql('ALTER TABLE menu_items DROP COLUMN show_in_recommendations')
            _sync_schema_migrations(connection)
            _sync_schema_migrations(connection)
            assert connection.exec_driver_sql(
                'SELECT name, price, show_on_customer_menu FROM menu_items').one() == ('Existing dish', 17000, 1)
            assert connection.exec_driver_sql('SELECT show_on_landing FROM categories').scalar() == 0
            assert connection.exec_driver_sql('SELECT show_in_recommendations FROM menu_items').scalar() == 0
            connection.exec_driver_sql('UPDATE menu_items SET show_in_recommendations=TRUE WHERE id=1')
            _sync_schema_migrations(connection)
            assert connection.exec_driver_sql('SELECT show_in_recommendations FROM menu_items').scalar() == 1
            assert connection.exec_driver_sql('PRAGMA integrity_check').scalar() == 'ok'
            assert not connection.exec_driver_sql('PRAGMA foreign_key_check').all()
    finally:
        engine.dispose()
