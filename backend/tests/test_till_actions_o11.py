"""O11: till actions under the AliPos design — edit the comment of a dish the kitchen does not have yet,
and refuse to cancel an account that already holds money."""
import pytest
from httpx import AsyncClient, ASGITransport

from test_audit_regressions import env
from app.main import app
from app.core.database import AsyncSessionLocal
from app.core.security import create_access_token
from app.models import Order, User

pytestmark = pytest.mark.anyio


def line(order, item_id):
    return next(item for item in order['items'] if item['id'] == item_id)


async def test_note_of_an_unsent_dish_is_edited_cleaned_and_cleared(env):
    rid, req, create = env
    order = await create([{'menu_item_id': rid, 'quantity': 1, 'special_note': 'Piyozsiz'}])
    item = order['items'][0]
    path = f"/orders/{order['id']}/items/{item['id']}/note"
    assert (await req('PATCH', path, {'special_note': 'x'}, 'chef')).status_code == 403
    assert (await req('PATCH', path, {'special_note': 'x', 'extra': 1}, 'waiter')).status_code == 422
    assert (await req('PATCH', path, {'special_note': 'x' * 256}, 'waiter')).status_code == 422
    edited = await req('PATCH', path, {'special_note': '  Piyozsiz,   achchiq  '}, 'waiter')
    assert edited.status_code == 200, edited.text
    assert line(edited.json(), item['id'])['special_note'] == 'Piyozsiz, achchiq'
    assert edited.json()['version'] > order['version']
    same = await req('PATCH', path, {'special_note': 'Piyozsiz, achchiq'}, 'cashier')
    assert same.status_code == 200 and same.json()['version'] == edited.json()['version']
    cleared = await req('PATCH', path, {'special_note': '   '}, 'admin')
    assert cleared.status_code == 200 and line(cleared.json(), item['id'])['special_note'] is None
    assert (await req('PATCH', f"/orders/{order['id']}/items/999999/note", {'special_note': 'x'}, 'waiter')).status_code == 404


async def test_edited_note_keeps_lines_apart_and_reaches_the_kitchen(env):
    rid, req, create = env
    order = await create([{'menu_item_id': rid, 'quantity': 1}, {'menu_item_id': rid, 'quantity': 1, 'special_note': 'Achchiq'}])
    plain = next(item for item in order['items'] if not item['special_note'])
    edited = await req('PATCH', f"/orders/{order['id']}/items/{plain['id']}/note", {'special_note': 'Achchiq'}, 'waiter')
    assert edited.status_code == 200, edited.text
    assert [item['special_note'] for item in edited.json()['items']] == ['Achchiq', 'Achchiq']  # not merged
    assert edited.json()['subtotal'] == order['subtotal']
    sent = await req('POST', f"/orders/{order['id']}/send-to-kitchen", {})
    assert sent.status_code == 200, sent.text
    locked = await req('PATCH', f"/orders/{order['id']}/items/{plain['id']}/note", {'special_note': 'Boshqa'}, 'admin')
    assert locked.status_code == 409, locked.text
    after = (await req('GET', f"/orders/{order['id']}")).json()
    assert line(after, plain['id'])['special_note'] == 'Achchiq'


async def test_note_is_refused_after_the_precheck_and_on_a_closed_bill(env):
    rid, req, create = env
    order = await create()
    path = f"/orders/{order['id']}/items/{order['items'][0]['id']}/note"
    assert (await req('POST', f"/orders/{order['id']}/send-to-kitchen", {})).status_code == 200
    added = (await req('POST', f"/orders/{order['id']}/add-items", {'items': [{'menu_item_id': rid + 3, 'quantity': 1}]}, 'waiter')).json()
    fresh = next(item for item in added['items'] if item['menu_item_id'] == rid + 3)
    fresh_path = f"/orders/{order['id']}/items/{fresh['id']}/note"
    assert (await req('POST', f"/orders/{order['id']}/send-to-kitchen", {})).status_code == 200
    assert (await req('POST', f"/orders/{order['id']}/print-bill", {})).status_code == 200
    assert (await req('PATCH', fresh_path, {'special_note': 'Muzsiz'}, 'admin')).status_code == 409
    cancelled = await req('PATCH', f"/orders/{order['id']}/status", {'status': 'cancelled'}, 'admin')
    assert cancelled.status_code == 200, cancelled.text
    assert (await req('PATCH', path, {'special_note': 'x'}, 'admin')).status_code == 400


async def test_helper_waiter_may_edit_a_note_at_another_waiters_table(env):
    rid, req, create = env
    order = await create([{'menu_item_id': rid, 'quantity': 1}])
    async with AsyncSessionLocal() as db:
        db.add(User(id=rid + 91, restaurant_id=rid, username=f'helper-{rid}', full_name='Yordamchi',
                    hashed_password='unused', role='waiter', is_active=True, is_approved=True))
        await db.commit()
    token = create_access_token({'sub': str(rid + 91), 'role': 'waiter'})
    async with AsyncClient(transport=ASGITransport(app=app), base_url='http://regression') as client:
        result = await client.patch(f"/api/v1/orders/{order['id']}/items/{order['items'][0]['id']}/note",
                                    json={'special_note': 'Yordamchi izohi'}, headers={'Authorization': 'Bearer ' + token})
    assert result.status_code == 200, result.text
    assert result.json()['items'][0]['special_note'] == 'Yordamchi izohi'


async def test_account_holding_money_cannot_be_cancelled(env):
    rid, req, create = env
    order = await create()
    async with AsyncSessionLocal() as db:
        (await db.get(Order, order['id'])).advance_amount = 5000
        await db.commit()
    before = (await req('GET', f"/orders/{order['id']}")).json()
    refused = await req('PATCH', f"/orders/{order['id']}/status", {'status': 'cancelled'}, 'admin')
    assert refused.status_code == 409, refused.text
    assert 'to‘lov' in refused.json()['detail']
    after = (await req('GET', f"/orders/{order['id']}")).json()
    assert after['status'] != 'cancelled' and after['version'] == before['version']


async def test_till_cancel_frees_the_table(env):
    rid, req, create = env
    order = await create()
    cancelled = await req('PATCH', f"/orders/{order['id']}/status", {'status': 'cancelled', 'note': 'Mehmon ketdi'}, 'cashier')
    assert cancelled.status_code == 200, cancelled.text
    table = next(t for t in (await req('GET', f'/tables/?restaurant_id={rid}')).json() if t['id'] == rid)
    assert not table.get('active_order_id') and table['status'] == 'available'
