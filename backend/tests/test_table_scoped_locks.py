"""P1b: waiter and till actions on different tables run side by side without losing money or counts."""
import asyncio

import pytest
from sqlalchemy import select, func, text

from test_audit_regressions import env
from app.core.database import AsyncSessionLocal, engine
from app.core.maintenance import refresh_dish_counts
from app.models import Order, Table, MenuItem, RestaurantSettings

pytestmark = pytest.mark.anyio

TABLES = 8


async def seed_tables(rid, inventory='off'):
    """Five more tables and a third plain dish next to the shared fixture's."""
    async with AsyncSessionLocal() as db:
        settings = await db.scalar(select(RestaurantSettings).where(RestaurantSettings.restaurant_id == rid))
        # 'warn' makes every checkout lock the restaurant row for its stock document.
        settings.inventory_checkout_policy = inventory
        for offset in range(3, TABLES):
            db.add(Table(id=rid+offset, restaurant_id=rid, number=offset+1, qr_token=f'qr-{rid+offset}'))
        db.add(MenuItem(id=rid+4, category_id=rid, name='Choy', price=3000))
        await db.commit()
    return [rid+offset for offset in range(TABLES)]


@pytest.mark.parametrize('inventory', ['off', 'warn'])
async def test_parallel_table_flows_keep_every_sum_and_dish_count(env, inventory):
    rid, req, _ = env
    tables = await seed_tables(rid, inventory)
    dishes = [(rid, 10000), (rid+3, 5000), (rid+4, 3000)]

    async def flow(index, table_id):
        # Odd tables order the same dishes in the opposite order.
        lines = [{'menu_item_id': dish, 'quantity': 1+(n+index) % 3} for n, (dish, _) in enumerate(dishes)]
        if index % 2:
            lines.reverse()
        created = await req('POST', '/orders/waiter-create',
                            {'restaurant_id': rid, 'table_id': table_id, 'items': lines}, 'waiter')
        assert created.status_code == 201, created.text
        order_id = created.json()['id']
        added = await req('POST', f'/orders/{order_id}/add-items',
                          {'items': [{'menu_item_id': rid+4, 'quantity': 2}, {'menu_item_id': rid, 'quantity': 1}]}, 'waiter')
        assert added.status_code == 200, added.text
        sent = await req('POST', f'/orders/{order_id}/send-to-kitchen', {}, 'waiter')
        assert sent.status_code == 200, sent.text
        current = (await req('GET', f'/orders/{order_id}', role='cashier')).json()
        paid = await req('POST', f'/orders/{order_id}/checkout', {'payment_method': 'cash',
            'cash_amount': current['total'], 'print_receipt': False, 'expected_version': current['version']}, 'cashier')
        assert paid.status_code == 200, paid.text
        expected = sum(line['quantity']*dict(dishes)[line['menu_item_id']] for line in lines) + 2*3000 + 10000
        return order_id, lines, expected

    results = await asyncio.gather(*(flow(i, t) for i, t in enumerate(tables)))
    # Orders leave the dish counters alone (P4); the maintenance cycle recounts them.
    assert await refresh_dish_counts() > 0
    ordered = {dish: 0 for dish, _ in dishes}
    async with AsyncSessionLocal() as db:
        for order_id, lines, expected in results:
            order = await db.get(Order, order_id)
            assert order.is_paid and order.subtotal == expected
            assert order.total == order.cash_amount == pytest.approx(expected * 1.1)
            for line in lines:
                ordered[line['menu_item_id']] += line['quantity']
            ordered[rid+4] += 2
            ordered[rid] += 1
        counted = dict((await db.execute(select(MenuItem.id, MenuItem.total_ordered)
                                         .where(MenuItem.id.in_(list(ordered))))).all())
        assert counted == ordered
        open_tables = await db.scalar(select(func.count(Order.id)).where(
            Order.table_id.in_(tables), Order.is_paid == False))
        assert open_tables == 0


async def test_parallel_creates_on_one_table_make_one_account(env):
    rid, req, _ = env
    replies = await asyncio.gather(*(req('POST', '/orders/waiter-create', {'restaurant_id': rid, 'table_id': rid,
        'items': [{'menu_item_id': rid, 'quantity': 1}]}, 'waiter') for _ in range(6)))
    assert all(r.status_code == 201 for r in replies), [r.text for r in replies]
    assert len({r.json()['id'] for r in replies}) == 1
    order = (await req('GET', f"/orders/{replies[0].json()['id']}")).json()
    assert sum(line['quantity'] for line in order['items']) == 6
    async with AsyncSessionLocal() as db:
        assert (await db.get(MenuItem, rid)).total_ordered == 0
    await refresh_dish_counts()
    async with AsyncSessionLocal() as db:
        assert (await db.get(MenuItem, rid)).total_ordered == 6


async def test_dish_counts_are_recounted_from_order_lines_and_only_changes_are_written(env):
    rid, req, create = env
    order = await create()
    added = await req('POST', f"/orders/{order['id']}/add-items",
                      {'items': [{'menu_item_id': rid, 'quantity': 0.5}]}, 'waiter')
    assert added.status_code == 200, added.text
    async with AsyncSessionLocal() as db:
        expected = float(await db.scalar(text('SELECT SUM(quantity) FROM order_items WHERE menu_item_id = :id'),
                                         {'id': rid}))
    assert await refresh_dish_counts() > 0
    async with AsyncSessionLocal() as db:
        assert (await db.get(MenuItem, rid)).total_ordered == pytest.approx(expected)
    # Nothing changed since: the next cycle writes nothing.
    assert await refresh_dish_counts() == 0


@pytest.mark.skipif(engine.dialect.name != 'postgresql', reason='PostgreSQL advisory locks')
async def test_table_actions_share_the_restaurant_but_other_writes_wait(env):
    rid, req, create = env
    order = await create()
    async with engine.connect() as holder:
        # Stand in for a waiter action that is still running on another table.
        await holder.execute(text('SELECT pg_advisory_xact_lock_shared(73411, :rid)'), {'rid': rid})
        # All four table actions still go through; a missed route template would wait here.
        async def table_action(*args):
            reply = await asyncio.wait_for(req(*args), 10)
            assert reply.status_code in (200, 201), reply.text
            return reply.json()
        other = await table_action('POST', '/orders/waiter-create', {'restaurant_id': rid,
            'table_id': rid+1, 'items': [{'menu_item_id': rid, 'quantity': 1}]}, 'waiter')
        await table_action('POST', f"/orders/{other['id']}/add-items", {'items': [{'menu_item_id': rid, 'quantity': 1}]}, 'waiter')
        await table_action('POST', f"/orders/{other['id']}/send-to-kitchen", {}, 'waiter')
        other = await table_action('GET', f"/orders/{other['id']}", None, 'cashier')
        await table_action('POST', f"/orders/{other['id']}/checkout", {'payment_method': 'cash',
            'cash_amount': other['total'], 'print_receipt': False, 'expected_version': other['version']}, 'cashier')
        fee = asyncio.ensure_future(req('PATCH', f"/orders/{order['id']}/service-fee",
                                        {'percent': 5, 'expected_version': order['version']}, 'admin'))
        await asyncio.sleep(.5)
        assert not fee.done()
        await holder.rollback()
        reply = await asyncio.wait_for(fee, 10)
    assert reply.status_code == 200, reply.text
    assert reply.json()['service_fee_percent'] == 5
