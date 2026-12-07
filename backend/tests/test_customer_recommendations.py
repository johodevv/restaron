import pytest
from app.core.database import AsyncSessionLocal
from app.models import Category, MenuItem
from test_audit_regressions import env

pytestmark = pytest.mark.anyio


async def test_recommendations_move_only_the_customer_view_and_can_be_reversed(env):
    rid, request, _ = env
    await request('PATCH', f'/menu/categories/{rid}', {'show_on_landing': True, 'name': 'Asosiy taomlar'})
    before = (await request('GET', f'/menu/full/{rid}')).json()
    assert [item['id'] for item in before[0]['items']] == [rid, rid+2, rid+3]
    changed = await request('PATCH', f'/menu/items/{rid+2}', {'show_in_recommendations': True})
    assert changed.status_code == 200, changed.text
    assert changed.json()['show_in_recommendations'] is True
    assert changed.json()['category_id'] == rid
    for endpoint in (f'/menu/customer/{rid}', f'/menu/full/{rid}'):
        public = (await request('GET', endpoint, role=None)).json()
        assert [group['name'] for group in public] == ['Tavsiya etamiz', 'Asosiy taomlar']
        assert [item['id'] for item in public[0]['items']] == [rid+2]
        assert {item['id'] for item in public[1]['items']} == {rid, rid+3}
        assert public[0]['id'] == -rid
    direct = await request('GET', f'/menu/categories/{-rid}', role=None)
    assert direct.status_code == 200 and direct.json()['items'][0]['id'] == rid+2
    normal = (await request('GET', f'/menu/categories/{rid}', role=None)).json()
    assert rid+2 not in {item['id'] for item in normal['items']}
    listed = (await request('GET', f'/menu/categories?restaurant_id={rid}', role=None)).json()
    assert [group['id'] for group in listed] == [-rid, rid]
    staff = (await request('GET', f'/menu/full/{rid}', role='waiter')).json()
    assert [item['id'] for item in staff[0]['items']] == [rid, rid+2, rid+3]
    assert [group['id'] for group in staff] == [group['id'] for group in before]
    assert [group['name'] for group in staff] == [group['name'] for group in before]
    for old, new in zip(before[0]['items'], staff[0]['items']):
        for field in ('id', 'category_id', 'price', 'kitchen_station', 'is_featured'):
            assert old[field] == new[field]
    await request('PATCH', f'/menu/items/{rid+2}', {'show_in_recommendations': False})
    restored = (await request('GET', f'/menu/customer/{rid}', role=None)).json()
    assert [group['id'] for group in restored] == [rid]
    assert len(restored[0]['items']) == 3
    assert (await request('GET', f'/menu/categories/{-rid}', role=None)).status_code == 404


async def test_recommendations_obey_visibility_stop_list_deletion_and_restaurant(env):
    rid, request, _ = env
    async with AsyncSessionLocal() as db:
        (await db.get(Category, rid)).show_on_landing = True
        item = await db.get(MenuItem, rid)
        item.show_in_recommendations = True
        hidden = await db.get(Category, rid+1)
        hidden.restaurant_id = rid
        hidden.show_on_landing = False
        (await db.get(MenuItem, rid+1)).show_in_recommendations = True
        await db.commit()
    for flag in ('show_on_customer_menu', 'is_available', 'is_stop_list', 'is_deleted'):
        hidden_value = flag in ('is_stop_list', 'is_deleted')
        async with AsyncSessionLocal() as db:
            setattr(await db.get(MenuItem, rid), flag, hidden_value)
            await db.commit()
        public = (await request('GET', f'/menu/customer/{rid}', role=None)).json()
        assert all(group['id'] != -rid for group in public)
        assert all(item['id'] != rid+1 for group in public for item in group['items'])
        async with AsyncSessionLocal() as db:
            setattr(await db.get(MenuItem, rid), flag, not hidden_value)
            await db.commit()
    assert (await request('GET', f'/menu/customer/{rid+1}', role=None)).json() == []
    await request('PATCH', f'/menu/categories/{rid}', {'show_on_landing': False})
    assert (await request('GET', f'/menu/customer/{rid}', role=None)).json() == []


async def test_only_admin_can_set_recommendations_and_null_is_rejected(env):
    rid, request, _ = env
    for role in (None, 'waiter', 'cashier', 'chef'):
        response = await request('PATCH', f'/menu/items/{rid}', {'show_in_recommendations': True}, role=role)
        assert response.status_code in (401, 403)
    assert (await request('PATCH', f'/menu/items/{rid}', {'show_in_recommendations': None})).status_code == 422
    result = await request('POST', '/menu/items', {
        'name': 'Recommended dish', 'category_id': rid, 'price': 1000, 'show_in_recommendations': True,
    })
    assert result.status_code == 201 and result.json()['show_in_recommendations'] is True
