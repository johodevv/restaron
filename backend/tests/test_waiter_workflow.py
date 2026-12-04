"""Table ownership, shared occupied tables and waiter preferences use only isolated test data."""
import asyncio
from datetime import datetime, timedelta, timezone
import pytest
from httpx import AsyncClient, ASGITransport
from sqlalchemy import func, select
from test_audit_regressions import env
from app.main import app
from app.core.database import AsyncSessionLocal
from app.core.security import create_access_token
from app.models import User, Table, Order, MenuItem

pytestmark = pytest.mark.anyio


@pytest.fixture
async def second_waiter(env):
    rid, _, _ = env
    async with AsyncSessionLocal() as db:
        db.add(User(id=rid+90, restaurant_id=rid, username=f'second-{rid}', full_name='Ikkinchi ofitsiant',
            hashed_password='unused', role='waiter', is_active=True, is_approved=True))
        await db.commit()
    token = create_access_token({'sub':str(rid+90), 'role':'waiter'})
    async with AsyncClient(transport=ASGITransport(app=app), base_url='http://regression') as client:
        async def request(method, path, body=None):
            if method == 'DELETE' and '/items/' in path:
                path += f'?reason_id={rid}'
            elif method == 'PATCH' and isinstance(body, dict) and path.endswith(('/delta', '/quantity')):
                body = {'reason_id': rid, **body}
            return await client.request(method, '/api/v1'+path, json=body,
                headers={'Authorization':'Bearer '+token})
        yield request


async def test_two_waiters_at_one_empty_table_share_a_single_account(env, second_waiter):
    rid, req, _ = env
    results = await asyncio.gather(req('POST',f'/tables/{rid}/claim',role='waiter'),
                                   second_waiter('POST',f'/tables/{rid}/claim'))
    assert [response.status_code for response in results] == [200,200]
    listing = await req('GET',f'/tables/?restaurant_id={rid}')
    assert listing.json()[0]['assigned_waiter_id'] in (rid+1, rid+90)
    body = lambda item: {'restaurant_id':rid,'table_id':rid,'items':[{'menu_item_id':item,'quantity':1}]}
    created = await asyncio.gather(req('POST','/orders/waiter-create',body(rid),'waiter'),
                                   second_waiter('POST','/orders/waiter-create',body(rid+3)))
    assert [response.status_code for response in created] == [201,201], [r.text for r in created]
    assert created[0].json()['id'] == created[1].json()['id']
    async with AsyncSessionLocal() as db:
        assert await db.scalar(select(func.count(Order.id)).where(Order.table_id==rid)) == 1
        saved = await db.get(Order,created[0].json()['id'])
        table = await db.get(Table,rid)
        # Whoever ordered first serves the table; the other waiter's dish is in the same account.
        assert saved.waiter_id in (rid+1, rid+90) and table.assigned_waiter_id == saved.waiter_id
        assert saved.subtotal == 15000


@pytest.mark.parametrize('operation', ['read', 'active', 'open', 'add', 'create'])
async def test_any_waiter_may_view_and_add_to_an_occupied_table(env, second_waiter, operation):
    rid, _, create = env
    order = await create()
    method, path, payload = {
        'read':('GET',f'/orders/{order["id"]}',None),
        'active':('GET',f'/orders/table/{rid}/active',None),
        'open':('POST',f'/tables/{rid}/open',{}),
        'add':('POST',f'/orders/{order["id"]}/add-items',{'items':[{'menu_item_id':rid+3,'quantity':1}]}),
        'create':('POST','/orders/waiter-create',{'restaurant_id':rid,'table_id':rid,'items':[{'menu_item_id':rid+3,'quantity':1}]}),
    }[operation]
    result = await second_waiter(method,path,payload)
    assert result.status_code in (200, 201), result.text
    async with AsyncSessionLocal() as db:
        saved = await db.get(Order,order['id'])
        table = await db.get(Table,rid)
        # The account keeps its waiter; the helper's dish is recorded as theirs.
        assert saved.waiter_id == rid+1 and table.assigned_waiter_id == rid+1
        from app.models import OrderItem
        lines = (await db.scalars(select(OrderItem).where(OrderItem.order_id==order['id']))).all()
        assert await db.scalar(select(func.count(Order.id)).where(Order.table_id==rid)) == 1
    added = {line.menu_item_id:line.added_by_user_id for line in lines}
    if operation in ('add', 'create'):
        assert added == {rid:rid+1, rid+3:rid+90}
        assert saved.subtotal == order['subtotal'] + 5000
    else:
        assert added == {rid:rid+1} and saved.subtotal == order['subtotal']


@pytest.mark.parametrize('operation', ['delta', 'quantity', 'delete'])
async def test_any_waiter_may_change_or_remove_another_waiters_dish(env, second_waiter, operation):
    rid, _, create = env
    order = await create([{'menu_item_id':rid,'quantity':2},{'menu_item_id':rid+3,'quantity':1}])
    item = next(line for line in order['items'] if line['menu_item_id'] == rid)
    method, path, payload, subtotal = {
        'delta':('PATCH',f'/orders/{order["id"]}/items/{item["id"]}/delta',{'delta':-1},15000),
        'quantity':('PATCH',f'/orders/{order["id"]}/items/{item["id"]}/quantity',
                     {'quantity':3,'expected_version':order['version']},35000),
        'delete':('DELETE',f'/orders/{order["id"]}/items/{item["id"]}',None,5000),
    }[operation]
    result = await second_waiter(method,path,payload)
    assert result.status_code == 200, result.text
    async with AsyncSessionLocal() as db:
        saved = await db.get(Order,order['id'])
        # The dish changes; the account stays with its waiter.
        assert saved.waiter_id == rid+1 and saved.subtotal == subtotal


@pytest.mark.parametrize('operation', ['notes', 'checkout', 'print-bill',
                                       'table-patch', 'table-checkout', 'service-fee'])
async def test_other_waiter_cannot_close_print_or_move_the_owners_account(env, second_waiter, operation):
    rid, _, create = env
    order = await create()
    method, path, payload = {
        'notes':('PATCH',f'/orders/{order["id"]}/notes',{'kitchen_note':'other waiter'}),
        'checkout':('POST',f'/orders/{order["id"]}/checkout',{'payment_method':'cash','print_receipt':False}),
        'print-bill':('POST',f'/orders/{order["id"]}/print-bill',{}),
        'table-patch':('PATCH',f'/tables/{rid}',{'name':'other waiter'}),
        'table-checkout':('POST',f'/tables/{rid}/checkout',{'payment_method':'cash'}),
        'service-fee':('PATCH',f'/orders/{order["id"]}/service-fee',{'service_fee_percent':0}),
    }[operation]
    result = await second_waiter(method,path,payload)
    assert result.status_code in (403, 409), result.text
    async with AsyncSessionLocal() as db:
        saved = await db.get(Order,order['id'])
        assert saved.waiter_id == rid+1 and saved.subtotal == order['subtotal'] and not saved.is_paid
        assert saved.kitchen_note is None


async def test_helper_sends_only_the_dishes_they_added(env, second_waiter):
    rid, req, create = env
    order = await create([{'menu_item_id':rid,'quantity':2}])
    added = await second_waiter('POST',f'/orders/{order["id"]}/add-items',{'items':[{'menu_item_id':rid+3,'quantity':2}]})
    assert added.status_code == 200, added.text
    own = next(line for line in added.json()['items'] if line['added_by_user_id'] == rid+90)
    owners = next(line for line in added.json()['items'] if line['added_by_user_id'] == rid+1)
    delta = await second_waiter('PATCH',f'/orders/{order["id"]}/items/{own["id"]}/delta',{'delta':1})
    assert delta.status_code == 200, delta.text
    reduced = await second_waiter('PATCH',f'/orders/{order["id"]}/items/{owners["id"]}/delta',{'delta':1})
    assert reduced.status_code == 200, reduced.text
    reduced = await second_waiter('PATCH',f'/orders/{order["id"]}/items/{owners["id"]}/delta',{'delta':-1})
    assert reduced.status_code == 200, reduced.text
    # "+" on the owner's dish from a helper is a new line of their own, never the owner's.
    plus = await second_waiter('POST',f'/orders/{order["id"]}/add-items',{'items':[{'menu_item_id':rid,'quantity':1}]})
    assert plus.status_code == 200, plus.text
    lines = {(line['menu_item_id'], line['added_by_user_id']):line for line in plus.json()['items']}
    assert lines[(rid,rid+1)]['quantity'] == 2 and lines[(rid,rid+90)]['quantity'] == 1
    assert lines[(rid+3,rid+90)]['quantity'] == 3
    sent = await second_waiter('POST',f'/orders/{order["id"]}/send-to-kitchen',{})
    assert sent.status_code == 200, sent.text
    current = (await req('GET',f'/orders/{order["id"]}',role='waiter')).json()
    by_author = {(line['menu_item_id'], line['added_by_user_id']):line['sent_quantity'] for line in current['items']}
    # The helper's dishes went to the kitchen; the owner's unsent dishes wait for the owner.
    assert by_author == {(rid,rid+1):0, (rid,rid+90):1, (rid+3,rid+90):3}
    assert (await second_waiter('POST',f'/orders/{order["id"]}/send-to-kitchen?reprint=true',{})).status_code == 409
    nothing = await second_waiter('POST',f'/orders/{order["id"]}/send-to-kitchen',{})
    assert nothing.status_code == 200 and nothing.json()['nothing_new']
    removed = await second_waiter('DELETE',f'/orders/{order["id"]}/items/{lines[(rid,rid+90)]["id"]}')
    assert removed.status_code == 200, removed.text
    owner_send = await req('POST',f'/orders/{order["id"]}/send-to-kitchen',{},role='waiter')
    assert owner_send.status_code == 200 and not owner_send.json().get('nothing_new')
    async with AsyncSessionLocal() as db:
        saved = await db.get(Order,order['id'])
        assert saved.waiter_id == rid+1


async def test_an_empty_table_being_opened_stays_open_to_other_waiters(env, second_waiter):
    rid, req, _ = env
    assert (await req('POST',f'/tables/{rid}/claim',role='waiter')).status_code == 200
    for method, path in (('POST',f'/tables/{rid}/open'), ('POST',f'/tables/{rid}/claim'),
                         ('POST',f'/tables/{rid}/release-claim'), ('GET',f'/orders/table/{rid}/active')):
        response = await second_waiter(method,path,{} if method == 'POST' else None)
        assert response.status_code == 200, response.text
    async with AsyncSessionLocal() as db:
        # Opening, renewing or leaving never takes over or drops the first waiter's claim.
        assert (await db.get(Table,rid)).assigned_waiter_id == rid+1
    created = await second_waiter('POST','/orders/waiter-create',
        {'restaurant_id':rid,'table_id':rid,'items':[{'menu_item_id':rid,'quantity':1}]})
    assert created.status_code == 201 and created.json()['waiter_id'] == rid+90, created.text
    joined = await req('POST','/orders/waiter-create',
        {'restaurant_id':rid,'table_id':rid,'items':[{'menu_item_id':rid+3,'quantity':1}]},'waiter')
    assert joined.status_code == 201 and joined.json()['id'] == created.json()['id'], joined.text
    assert joined.json()['waiter_id'] == rid+90


async def test_open_account_retains_owner_and_admin_can_reassign(env, second_waiter):
    rid, req, create = env
    order = await create()
    result = await req('POST',f'/tables/{rid}/release-claim',role='waiter')
    assert result.status_code == 200 and result.json()['assigned_waiter_id'] == rid+1
    result = await req('POST',f'/tables/{rid}/assignment',{'waiter_id':rid+90})
    assert result.status_code == 200 and result.json()['assigned_waiter_id'] == rid+90
    # The previous waiter may still look and add, but the account is no longer theirs to change.
    assert (await req('GET',f'/orders/{order["id"]}',role='waiter')).status_code == 200
    assert (await req('PATCH',f'/orders/{order["id"]}/notes',{'kitchen_note':'x'},role='waiter')).status_code == 409
    assert (await second_waiter('GET',f'/orders/{order["id"]}')).status_code == 200
    async with AsyncSessionLocal() as db:
        assert (await db.get(Order,order['id'])).waiter_id == rid+90


async def test_empty_claim_release_expiry_and_closed_account_do_not_trap_tables(env, second_waiter):
    rid, req, create = env
    assert (await req('POST',f'/tables/{rid}/claim',role='waiter')).status_code == 200
    assert (await req('POST',f'/tables/{rid}/release-claim',role='waiter')).status_code == 200
    assert (await second_waiter('POST',f'/tables/{rid}/claim')).status_code == 200
    async with AsyncSessionLocal() as db:
        table = await db.get(Table,rid)
        table.assignment_expires_at = datetime.now(timezone.utc)-timedelta(seconds=1)
        await db.commit()
    assert (await req('POST',f'/tables/{rid}/claim',role='waiter')).status_code == 200
    order = await create()
    async with AsyncSessionLocal() as db:
        saved = await db.get(Order,order['id'])
        saved.status = 'cancelled'
        await db.commit()
    assert (await second_waiter('POST',f'/tables/{rid}/claim')).status_code == 200


async def test_legacy_account_owner_is_enforced_without_rewriting_qr(env, second_waiter):
    rid, req, create = env
    await create()
    async with AsyncSessionLocal() as db:
        table = await db.get(Table,rid)
        qr = table.qr_token
        table.assigned_waiter_id = table.assigned_order_id = table.assignment_expires_at = None
        await db.commit()
    helper = await second_waiter('POST',f'/tables/{rid}/claim')
    assert helper.status_code == 200 and helper.json()['assigned_waiter_id'] == rid+1, helper.text
    assert (await second_waiter('PATCH',f'/tables/{rid}',{'name':'x'})).status_code in (403, 409)
    result = await req('POST',f'/tables/{rid}/claim',role='waiter')
    assert result.status_code == 200 and result.json()['qr_token'] == qr


async def test_preferences_are_personal_bounded_and_tenant_scoped(env, second_waiter):
    rid, req, _ = env
    path = '/users/me/pos-preferences'
    result = await req('PUT',path,{'favorite_menu_ids':[rid,rid+2],'menu_quantities':False},'waiter')
    assert result.status_code == 200, result.text
    assert result.json() == {'favorite_menu_ids':[rid,rid+2], 'menu_quantities':False}
    assert (await second_waiter('GET',path)).json() == {'favorite_menu_ids':[], 'menu_quantities':True}
    assert (await req('PUT',path,{'favorite_menu_ids':[rid+1]},'waiter')).status_code == 422
    assert (await req('PUT',path,{'favorite_menu_ids':list(range(9))},'waiter')).status_code == 422
    assert (await req('GET',path,role='waiter')).json()['favorite_menu_ids'] == [rid,rid+2]


async def test_assignment_cannot_use_foreign_or_non_waiter_accounts(env):
    rid, req, _ = env
    for target in (rid, rid+3, rid+99999):
        response = await req('POST',f'/tables/{rid}/assignment',{'waiter_id':target})
        assert response.status_code == 422, response.text


async def test_menu_minus_cannot_cancel_a_sent_portion_even_after_a_race(env):
    rid, req, create = env
    order = await create([{'menu_item_id':rid,'quantity':3}])
    async with AsyncSessionLocal() as db:
        from app.models import OrderItem
        item = await db.get(OrderItem,order['items'][0]['id'])
        item.sent_quantity = 2
        item.sent_to_kitchen = True
        await db.commit()
    path = f'/orders/{order["id"]}/items/{order["items"][0]["id"]}/delta'
    assert (await req('PATCH',path,{'delta':-1,'unsent_only':True},'waiter')).status_code == 200
    response = await req('PATCH',path,{'delta':-1,'unsent_only':True},'waiter')
    assert response.status_code == 409, response.text
    saved = await req('GET',f'/orders/{order["id"]}',role='waiter')
    assert saved.json()['items'][0]['quantity'] == 2
    assert saved.json()['items'][0]['sent_quantity'] == 2


async def test_cannot_transfer_into_another_waiters_table(env, second_waiter):
    rid, req, create = env
    await create()
    created = await second_waiter('POST','/orders/waiter-create',
        {'restaurant_id':rid,'table_id':rid+1,'items':[{'menu_item_id':rid,'quantity':1}]})
    assert created.status_code == 201, created.text
    response = await req('POST',f'/tables/{rid}/transfer/{rid+1}',role='waiter')
    assert response.status_code == 409, response.text


async def test_identifier_coercion_cannot_bypass_ownership(env, second_waiter):
    rid, req, create = env
    order = await create()
    # FastAPI/Pydantic accepts these forms as the same integer. The auth guard
    # must use exactly the same conversion as the endpoint, including path IDs.
    result = await second_waiter('PATCH',f'/orders/{order["id"]}.0/notes',{'kitchen_note':'x'})
    assert result.status_code == 409, result.text
    result = await second_waiter('POST',f'/orders/{order["id"]}.0/print-bill',{})
    assert result.status_code == 409, result.text
    # The same table read as "N.0" joins the existing account as a helper; no second account.
    result = await second_waiter('POST','/orders/waiter-create',{
        'restaurant_id':rid,'table_id':f'{rid}.0','items':[{'menu_item_id':rid,'quantity':1}]})
    assert result.status_code == 201 and result.json()['id'] == order['id'], result.text
    assert result.json()['waiter_id'] == rid+1
    async with AsyncSessionLocal() as db:
        db.add(Table(id=1,restaurant_id=rid,number=90,qr_token='boolean-id-test'))
        await db.commit()
    first = await create(table=1)
    result = await second_waiter('POST','/orders/waiter-create',{
        'restaurant_id':rid,'table_id':True,'items':[{'menu_item_id':rid,'quantity':1}]})
    assert result.status_code == 201 and result.json()['id'] == first['id'], result.text
    assert (await second_waiter('POST',f'/orders/{first["id"]}.0/print-bill',{})).status_code == 409


@pytest.mark.parametrize('creator', ['admin', 'cashier'])
@pytest.mark.parametrize('claim_first', [True, False])
async def test_waiter_continues_admin_account_without_duplicate_or_lost_items(env, second_waiter, creator, claim_first):
    rid, req, _ = env
    response = await req('POST','/orders/waiter-create',{
        'restaurant_id':rid,'table_id':rid,'items':[{'menu_item_id':rid,'quantity':2}]},role=creator)
    assert response.status_code == 201, response.text
    original = response.json()
    listing = await req('GET',f'/tables/?restaurant_id={rid}',role='waiter')
    table = next(row for row in listing.json() if row['id']==rid)
    assert table['is_occupied'] and table['assigned_waiter_id'] is None
    if claim_first:
        claim = await req('POST',f'/tables/{rid}/claim',role='waiter')
        assert claim.status_code == 200, claim.text
        assert claim.json()['assigned_waiter_id'] == rid+1
    # Admin's original portions must be preserved; the waiter adds to that account.
    added = await req('POST','/orders/waiter-create',{
        'restaurant_id':rid,'table_id':rid,'items':[{'menu_item_id':rid+3,'quantity':1}]},role='waiter')
    assert added.status_code == 201, added.text
    current = added.json()
    assert current['id'] == original['id']
    assert current['waiter_id'] == rid+1
    assert current['subtotal'] == original['subtotal'] + 5000
    quantities = {item['menu_item_id']:item['quantity'] for item in current['items']}
    assert quantities == {rid:2,rid+3:1}
    async with AsyncSessionLocal() as db:
        from sqlalchemy import func
        assert await db.scalar(select(func.count(Order.id)).where(Order.table_id==rid)) == 1
    helper = await second_waiter('POST',f'/tables/{rid}/claim')
    assert helper.status_code == 200 and helper.json()['assigned_waiter_id'] == rid+1, helper.text
    # Admin retains access after a waiter takes responsibility for the table.
    assert (await req('GET',f'/orders/{original["id"]}',role=creator)).status_code == 200
