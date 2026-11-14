import asyncio
import csv
import io
from datetime import datetime, timezone
import pytest
from sqlalchemy.ext.asyncio import AsyncSession
from app.core.database import AsyncSessionLocal
from app.models import Order, OrderItem, User
from test_audit_regressions import env

pytestmark = pytest.mark.anyio


async def history(rid, count=121):
    async with AsyncSessionLocal() as db:
        waiter = await db.get(User, rid+1)
        waiter.full_name = 'ЎЗБЕК ОФИТСИАНТ'
        orders = [Order(restaurant_id=rid, table_id=rid, waiter_id=rid+1,
            order_number=f'PAGE-{i:03}', hall_name='ЗАЛ_%' if i % 2 == 0 else 'ЗАЛAB',
            status='paid', is_paid=True, subtotal=100, total=100, cash_amount=100,
            closed_at=datetime.now(timezone.utc)) for i in range(count)]
        db.add_all(orders)
        await db.flush()
        db.add_all([OrderItem(order_id=o.id, menu_item_id=rid, name_snapshot='Historic dish',
                              quantity=1, unit_price=100, total_price=100) for o in orders])
        await db.commit()


async def test_pages_are_bounded_and_full_filtered_totals_do_not_become_page_totals(env):
    rid, req, _ = env
    await history(rid)
    seen = []
    cursor = None
    while True:
        path = f'/stats/payments-report?restaurant_id={rid}&limit=7'
        if cursor is not None:
            path += f'&before_id={cursor}'
        response = await req('GET', path)
        assert response.status_code == 200, response.text
        data = response.json()
        assert len(data['rows']) <= 7
        assert data['orders_count'] == 121
        assert data['total_revenue'] == data['total_cash'] == 12100
        seen.extend(data['rows'])
        cursor = data['next_cursor']
        if cursor is None:
            break
    assert len(seen) == len({r['order_id'] for r in seen}) == 121
    assert sum(r['total'] for r in seen) == 12100


async def test_default_report_page_and_unicode_literal_search(env):
    rid, req, _ = env
    await history(rid)
    data = (await req('GET', f'/stats/payments-report?restaurant_id={rid}')).json()
    assert len(data['rows']) == 50
    response = await req('GET', f'/stats/payments-report?restaurant_id={rid}&waiter_search=офитсиант&search=зал_%25_&limit=200')
    assert response.status_code == 200, response.text
    # Explicit literal search below avoids treating % and _ as SQL wildcards.
    response = await req('GET', f'/stats/payments-report?restaurant_id={rid}&waiter_search=офитсиант&search=зал_%25&limit=200')
    data = response.json()
    assert data['orders_count'] == 61 and len(data['rows']) == 61
    assert data['total_revenue'] == 6100


async def test_corrupt_legacy_waiter_reference_does_not_disclose_foreign_staff(env):
    rid, req, _ = env
    await history(rid, 1)
    async with AsyncSessionLocal() as db:
        db.add(User(id=rid+9, restaurant_id=rid+1, username=f'private-{rid}', full_name='Foreign secret staff',
                    role='waiter', hashed_password='unused', is_active=True, is_approved=True))
        await db.flush()
        order = await db.get(Order, 1)
        order.waiter_id = rid+9
        await db.commit()
    response = await req('GET', f'/stats/payments-report?restaurant_id={rid}')
    assert response.status_code == 200
    assert 'Foreign secret staff' not in response.text


async def test_aggregate_and_rows_share_one_sqlite_read_snapshot_during_checkout(env, monkeypatch):
    rid, req, create = env
    order = await create()
    aggregate_read, checkout_done = asyncio.Event(), asyncio.Event()
    original = AsyncSession.execute
    captured = False
    async def intercept(session, statement, *args, **kwargs):
        nonlocal captured
        result = await original(session, statement, *args, **kwargs)
        if not captured and 'AS total_revenue' in str(statement) and 'AS orders_count' in str(statement):
            captured = True
            aggregate_read.set()
            await asyncio.wait_for(checkout_done.wait(), 10)
        return result
    monkeypatch.setattr(AsyncSession, 'execute', intercept)
    reading = asyncio.create_task(req('GET', f'/stats/payments-report?restaurant_id={rid}'))
    await asyncio.wait_for(aggregate_read.wait(), 10)
    try:
        paid = await req('POST', f"/orders/{order['id']}/checkout", {'print_receipt': False})
        assert paid.status_code == 200, paid.text
    finally:
        checkout_done.set()
    report = (await reading).json()
    assert report['orders_count'] == len(report['rows']) == 0
    assert report['total_revenue'] == 0


async def test_csv_exports_every_filtered_row_and_neutralizes_spreadsheet_formulas(env):
    rid, req, _ = env
    await history(rid)
    async with AsyncSessionLocal() as db:
        waiter = await db.get(User, rid+1)
        waiter.full_name = '=SUM(1,2)'
        await db.commit()
    response = await req('GET', f'/stats/payments-export?restaurant_id={rid}')
    assert response.status_code == 200, response.text
    assert 'attachment' in response.headers['content-disposition']
    rows = list(csv.DictReader(io.StringIO(response.content.decode('utf-8-sig'))))
    assert len(rows) == 121
    assert sum(float(r['Jami']) for r in rows) == 12100
    assert all(r['Ofitsiant'] == "'=SUM(1,2)" for r in rows)


@pytest.mark.parametrize('query', ['limit=201', 'limit=0', 'before_id=0'])
async def test_pagination_rejects_invalid_limits_and_cursors(env, query):
    rid, req, _ = env
    assert (await req('GET', f'/stats/payments-report?restaurant_id={rid}&{query}')).status_code == 422
