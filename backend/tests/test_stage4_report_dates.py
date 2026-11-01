import pytest
from test_audit_regressions import env
from app.core.database import AsyncSessionLocal
from app.models import Order, User

pytestmark = pytest.mark.anyio


@pytest.mark.parametrize('endpoint', ['payments-report', 'waiter-kpi-detail'])
@pytest.mark.parametrize('query', [
    'start_date=2026-02-30',
    'end_date=oops',
    'start_date=2026-11-02&end_date=2026-11-01',
    'start_date=2024-01-01&end_date=2026-01-01',
    'start_date=2026-11-01junk',
])
async def test_invalid_report_dates_are_rejected_instead_of_showing_another_period(env, endpoint, query):
    rid, req, _ = env
    response = await req('GET', f'/stats/{endpoint}?restaurant_id={rid}&{query}')
    assert response.status_code == 400, response.text


async def test_unpaid_served_order_is_not_counted_as_paid_kpi_revenue(env):
    rid, req, create = env
    order = await create()
    async with AsyncSessionLocal() as db:
        saved = await db.get(Order, order['id'])
        saved.status = 'served'
        await db.commit()
    report = (await req('GET', f'/stats/payments-report?restaurant_id={rid}')).json()
    kpi = (await req('GET', f'/stats/waiter-kpi-detail?restaurant_id={rid}')).json()
    assert report['total_revenue'] == 0
    assert kpi[0]['total_sales'] == 0
    assert kpi[0]['orders_count'] == 0


@pytest.mark.parametrize('endpoint', ['waiter-kpi-detail', 'waiter-performance'])
async def test_report_cannot_disclose_foreign_restaurant_staff(env, endpoint):
    rid, req, _ = env
    async with AsyncSessionLocal() as db:
        db.add(User(id=rid+9, restaurant_id=rid+1, username=f'private-{rid}',
                    full_name='Foreign private waiter', hashed_password='unused',
                    role='waiter', is_active=True, is_approved=True))
        await db.commit()
    response = await req('GET', f'/stats/{endpoint}?restaurant_id={rid+1}')
    assert response.status_code == 200, response.text
    assert 'Foreign private waiter' not in response.text
