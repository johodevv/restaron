"""O10: dish comments from the waiter's phone, the admin's ready-comment list and the waiter's «Пречек»."""
import pytest
from sqlalchemy import func, select

from test_audit_regressions import env
from app.core.database import AsyncSessionLocal
from app.core.dish_comments import DEFAULT_COMMENTS
from app.models.audit_log import AuditLog
from app.models.dish_comment import DishComment
from app.models.print_job import PrintJob

pytestmark = pytest.mark.anyio


async def test_same_dish_with_another_comment_is_its_own_line(env):
    rid, req, create = env
    order = await create([{'menu_item_id': rid, 'quantity': 1}])
    oid = order['id']
    for note in ('Piyozsiz', 'Piyozsiz', None):
        body = {'items': [{'menu_item_id': rid, 'quantity': 1, 'special_note': note}]}
        assert (await req('POST', f'/orders/{oid}/add-items', body, 'waiter')).status_code == 200
    lines = (await req('GET', f'/orders/{oid}')).json()['items']
    assert sorted((line['special_note'] or '', line['quantity']) for line in lines) == [('', 2), ('Piyozsiz', 2)]


async def test_a_new_order_keeps_the_comment(env):
    rid, req, create = env
    order = await create([{'menu_item_id': rid, 'quantity': 1, 'special_note': 'Achchiq qilmang'}])
    assert order['items'][0]['special_note'] == 'Achchiq qilmang'


async def test_defaults_are_seeded_once_and_waiters_read_the_list(env):
    rid, req, _ = env
    first = await req('GET', '/dish-comments/', role='waiter')
    assert first.status_code == 200, first.text
    assert [c['text'] for c in first.json()] == list(DEFAULT_COMMENTS)
    again = await req('GET', '/dish-comments/', role='cashier')
    assert [c['id'] for c in again.json()] == [c['id'] for c in first.json()]
    async with AsyncSessionLocal() as db:
        count = len((await db.execute(select(DishComment).where(DishComment.restaurant_id == rid))).scalars().all())
    assert count == len(DEFAULT_COMMENTS)


async def test_only_admin_edits_and_switch_off_hides_the_comment(env):
    rid, req, _ = env
    for role in ('waiter', 'cashier', 'chef'):
        assert (await req('POST', '/dish-comments/', {'text': 'Sovuq'}, role)).status_code == 403
    created = await req('POST', '/dish-comments/', {'text': '  Sovuq   bo‘lsin '})
    assert created.status_code == 201, created.text
    comment = created.json()
    assert comment['text'] == 'Sovuq bo‘lsin'
    assert (await req('POST', '/dish-comments/', {'text': 'sovuq BO‘LSIN'})).status_code == 409
    assert (await req('PATCH', f"/dish-comments/{comment['id']}", {'text': 'Juda sovuq'}, 'waiter')).status_code == 403
    assert (await req('PATCH', f"/dish-comments/{comment['id']}", {'text': 'Juda sovuq'})).json()['text'] == 'Juda sovuq'
    assert (await req('DELETE', f"/dish-comments/{comment['id']}")).status_code == 204
    listed = [c['text'] for c in (await req('GET', '/dish-comments/', role='waiter')).json()]
    assert 'Juda sovuq' not in listed
    everything = [c['text'] for c in (await req('GET', '/dish-comments/?include_inactive=true')).json()]
    assert 'Juda sovuq' in everything
    async with AsyncSessionLocal() as db:
        actions = (await db.execute(select(AuditLog.details).where(
            AuditLog.restaurant_id == rid, AuditLog.action == 'dish_comment_changed'))).scalars().all()
    assert [a['change'] for a in actions] == ['created', 'updated', 'switched_off']


async def test_comment_for_one_category_and_foreign_category_is_refused(env):
    rid, req, _ = env
    for_category = await req('POST', '/dish-comments/', {'text': 'Muzsiz emas', 'category_id': rid})
    assert for_category.status_code == 201, for_category.text
    assert for_category.json()['category_id'] == rid
    # Another restaurant's category (the fixture made one for rid + 1).
    assert (await req('POST', '/dish-comments/', {'text': 'Boshqa', 'category_id': rid + 1})).status_code == 422
    assert (await req('POST', '/dish-comments/', {'text': 'x'})).status_code == 422
    assert (await req('POST', '/dish-comments/', {'text': 'y' * 61})).status_code == 422


async def test_other_restaurant_comment_cannot_be_edited(env):
    rid, req, _ = env
    async with AsyncSessionLocal() as db:
        foreign = DishComment(restaurant_id=rid + 1, text='Begona', sort_order=0)
        db.add(foreign)
        await db.commit()
        foreign_id = foreign.id
    assert (await req('PATCH', f'/dish-comments/{foreign_id}', {'text': 'Meniki'})).status_code == 404
    assert (await req('DELETE', f'/dish-comments/{foreign_id}')).status_code == 404


async def test_waiter_precheck_locks_the_bill(env):
    rid, req, create = env
    order = await create([{'menu_item_id': rid, 'quantity': 1, 'special_note': 'Piyozsiz'}])
    oid = order['id']
    assert (await req('POST', f'/orders/{oid}/send-to-kitchen', {}, 'waiter')).status_code == 200
    printed = await req('POST', f'/orders/{oid}/print-bill', {}, 'waiter', key='precheck-once')
    assert printed.status_code == 200, printed.text
    again = await req('POST', f'/orders/{oid}/print-bill', {}, 'waiter', key='precheck-once')
    assert again.status_code == 200
    async with AsyncSessionLocal() as db:
        jobs = (await db.execute(select(func.count(PrintJob.id)).where(
            PrintJob.order_id == oid, PrintJob.ticket_type == 'bill'))).scalar()
    assert jobs == 1  # a repeated tap with the same key prints once
    body = {'items': [{'menu_item_id': rid, 'quantity': 1}]}
    assert (await req('POST', f'/orders/{oid}/add-items', body, 'waiter')).status_code == 409
