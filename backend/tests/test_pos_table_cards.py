"""Local, synthetic POS cards: real bills, historical exclusions and batching."""
import pytest
from sqlalchemy import event, select
from test_audit_regressions import env
from app.core.database import AsyncSessionLocal, engine
from app.models import Order, Table
from app.services.tables_support import table_responses_with_accounts

pytestmark = pytest.mark.anyio


async def test_card_matches_open_bill_including_fee_and_deposit_then_clears_on_payment(env):
    rid, req, create = env
    assert (await req('POST', f'/tables/{rid}/reserve', {'deposit_amount': 5000})).status_code == 200
    order = await create([{'menu_item_id': rid, 'quantity': 2}])
    card = (await req('GET', f'/tables/{rid}')).json()
    bill = (await req('GET', f'/tables/{rid}/bill')).json()
    assert card['open_bill_total'] == bill['grand_total'] == 22000
    assert card['open_bill_due'] == bill['amount_due'] == 17000
    assert card['serving_waiter_names'] == ['Audit waiter']
    assert card['occupied_since'] == order['created_at']
    pos = await req('GET', f'/pos/state?restaurant_id={rid}')
    assert pos.status_code == 200, pos.text
    assert next(t for t in pos.json()['tables'] if t['id'] == rid)['open_bill_total'] == 22000
    paid = await req('POST', f"/orders/{order['id']}/checkout", {'payment_method': 'cash', 'print_receipt': False})
    assert paid.status_code == 200, paid.text
    cleared = (await req('GET', f'/tables/{rid}')).json()
    assert cleared['open_bill_total'] is None
    assert cleared['open_bill_due'] is None
    assert cleared['occupied_since'] is None
    assert cleared['serving_waiter_names'] == []


async def test_cards_do_not_include_closed_cancelled_or_other_restaurant_accounts(env):
    rid, req, create = env
    order = await create()
    async with AsyncSessionLocal() as db:
        db.add_all([
            Order(restaurant_id=rid, table_id=rid, order_number='HISTORY-PAID',
                  is_paid=True, status='paid', total=999999),
            Order(restaurant_id=rid, table_id=rid, order_number='HISTORY-CANCELLED',
                  is_paid=False, status='cancelled', total=888888),
            Order(restaurant_id=rid + 1, order_number='OTHER-TENANT', total=777777),
        ])
        await db.commit()
    response = await req('GET', f'/tables/?restaurant_id={rid}')
    assert response.status_code == 200, response.text
    card = next(t for t in response.json() if t['id'] == rid)
    assert card['open_bill_total'] == order['total'] == 11000
    assert card['open_orders_count'] == 1
    async with AsyncSessionLocal() as db:
        (await db.get(Order, order['id'])).status = 'cancelled'
        table = await db.get(Table, rid)
        table.status = 'occupied'  # A manual marker is not evidence of a bill or start time.
        await db.commit()
    card = (await req('GET', f'/tables/{rid}')).json()
    assert card['is_occupied'] is False
    assert card['status'] == 'available'
    assert card['open_bill_total'] is None
    assert card['open_bill_due'] is None
    assert card['occupied_since'] is None


async def test_multiple_legacy_accounts_include_discount_and_all_servers_without_repricing(env):
    rid, req, create = env
    order = await create()
    async with AsyncSessionLocal() as db:
        db.add(Order(restaurant_id=rid, table_id=rid, waiter_id=rid,
                     order_number='LEGACY-SECOND', status='served', is_paid=False,
                     subtotal=10000, service_fee_amount=1000, discount=2000, total=9000))
        await db.commit()
    card = (await req('GET', f'/tables/{rid}')).json()
    assert card['open_orders_count'] == 2
    assert card['active_order_id'] is None
    assert card['open_bill_total'] == order['total'] + 9000
    assert card['serving_waiter_names'] == ['Audit admin', 'Audit waiter']


async def test_thirty_table_cards_use_one_account_query_and_never_write(env):
    rid, _, create = env
    await create()
    async with AsyncSessionLocal() as db:
        for offset in range(3, 30):
            db.add(Table(id=rid + offset, restaurant_id=rid, number=offset + 1,
                         qr_token=f'card-{rid}-{offset}'))
        await db.commit()
        tables = list((await db.scalars(select(Table).where(Table.restaurant_id == rid))).all())
        statements = []

        def capture(conn, cursor, statement, parameters, context, executemany):
            statements.append(statement.lstrip().lower())

        event.listen(engine.sync_engine, 'before_cursor_execute', capture)
        try:
            cards = await table_responses_with_accounts(db, tables)
        finally:
            event.remove(engine.sync_engine, 'before_cursor_execute', capture)
        assert len(cards) == 30
        assert len(statements) == 1, statements
        assert all(statement.startswith('select') for statement in statements)
        assert not db.dirty and not db.new and not db.deleted
