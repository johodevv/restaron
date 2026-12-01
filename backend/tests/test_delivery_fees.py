"""Exercise real order and checkout APIs against isolated fixtures and synthetic printers."""
from types import SimpleNamespace
import pytest
from sqlalchemy import select, create_engine, text
from test_audit_regressions import env
from app.core.database import AsyncSessionLocal, Base, _sync_schema_migrations
from app.core.order_fees import combined_fees
from app.core.printer_service import format_pre_check
from app.core.receipt_styles import ReceiptAppearance
from app.models import ReceiptArchive, Table, Order

pytestmark = pytest.mark.anyio


@pytest.mark.parametrize('endpoint,role', [('/orders/', None), ('/orders/waiter-create', 'waiter')])
@pytest.mark.parametrize('kind,mode,value,fee_before,fee_after', [
    ('takeaway', 'percent', 15, 0, 0),
    ('delivery', 'none', 0, 0, 0),
    ('delivery', 'percent', 7.25, 725, 1450),
    ('delivery', 'fixed', 3500, 3500, 3500),
])
async def test_tariff_from_order_to_payment(env, endpoint, role, kind, mode, value, fee_before, fee_after):
    rid, req, _ = env
    settings = f'/restaurants/{rid}/settings'
    result = await req('PATCH', settings, {'allow_orders': True, 'delivery_fee_mode': mode, 'delivery_fee_value': value})
    assert result.status_code == 200, result.text
    public = (await req('GET', f'/restaurants/{rid}', role=None)).json()['settings']
    assert (public['delivery_fee_mode'], public['delivery_fee_value']) == (mode, value)
    payload = {'restaurant_id': rid, 'order_type': kind, 'customer_phone': '9990000', 'delivery_address': 'Test',
               'items': [{'menu_item_id': rid, 'quantity': 1}]}
    response = await req('POST', endpoint, payload, role=role)
    assert response.status_code == 201, response.text
    order = response.json()
    assert (order['subtotal'], order['total']) == (10000, 10000 + fee_before)
    path = f"/orders/{order['id']}"
    change = await req('PATCH', path + '/service-fee', {'percent': 77, 'expected_version': order['version']})
    assert change.status_code == 409
    response = await req('POST', path + '/checkout', {'service_fee_percent': 77, 'print_receipt': False})
    assert response.status_code == 409
    assert (await req('PATCH', settings, {'delivery_fee_mode': 'fixed', 'delivery_fee_value': 9999})).status_code == 200
    updated = await req('PATCH', path + f"/items/{order['items'][0]['id']}/delta", {'delta': 1})
    assert updated.status_code == 200, updated.text
    assert updated.json()['service_fee_amount'] == fee_after
    assert updated.json()['total'] == 20000 + fee_after
    listing = await req('GET', f'/orders/?restaurant_id={rid}&order_type={kind}&active_only=true')
    assert listing.status_code == 200, listing.text
    pos_order = next(item for item in listing.json() if item['id'] == order['id'])
    for field in ('total', 'subtotal', 'service_fee_amount', 'service_fee_percent', 'service_fee_fixed', 'advance_amount', 'discount'):
        assert pos_order[field] == updated.json()[field]
    paid = await req('POST', path + '/checkout', {'discount': 100, 'print_receipt': False})
    assert paid.status_code == 200, paid.text
    assert paid.json()['total'] == 19900 + fee_after
    async with AsyncSessionLocal() as db:
        saved = await db.scalar(select(ReceiptArchive).where(ReceiptArchive.order_id == order['id'],
                                                              ReceiptArchive.receipt_type == 'final_bill'))
        assert saved.total_amount == paid.json()['total']
        assert saved.service_fee_amount == fee_after
        assert 'Таомлар ҳисоби:' not in saved.raw_text
        if kind == 'delivery' and fee_after:
            assert 'Доставка' in saved.raw_text
            assert f'{fee_after:,.0f}'.replace(',', ' ') in saved.raw_text
    shift = (await req('GET', f'/receipts/shift-report/current?restaurant_id={rid}')).json()
    assert shift['total_service_fee'] == 0
    assert shift['total_delivery_fee'] == fee_after
    if role == 'waiter':
        kpi = (await req('GET', f'/stats/waiter-kpi-detail?restaurant_id={rid}')).json()
        assert kpi[0]['total_service_fee'] == 0
        assert kpi[0]['total_delivery_fee'] == fee_after


async def test_partial_settings_update_validates_tariff(env):
    rid, req, _ = env
    url = f'/restaurants/{rid}/settings'
    assert (await req('PATCH', url, {'delivery_fee_mode': 'fixed', 'delivery_fee_value': 3000})).status_code == 200
    assert (await req('PATCH', url, {'delivery_fee_mode': 'percent'})).status_code == 422
    assert (await req('PATCH', url, {'delivery_fee_value': -1})).status_code == 422
    current = (await req('GET', f'/restaurants/{rid}')).json()['settings']
    assert (current['delivery_fee_mode'], current['delivery_fee_value']) == ('fixed', 3000)


def test_mixed_rates_rounded_per_order():
    def account(rate, amount):
        return SimpleNamespace(service_fee_percent=rate, order_type='dine_in', is_paid=False,
                               items=[SimpleNamespace(total_price=amount)])
    assert combined_fees([account(0, 30000), account(7.5, 21000.2)], 12) == (0, 1575.02, True)


@pytest.mark.parametrize('width', [58, 80])
def test_fixed_delivery_receipt_has_no_subtotal(width):
    args = dict(restaurant_name='Test', address='Test', phone='1', table_name='Dastavka',
                waiter_name='Test', order_number='1', items=[], subtotal=10000, service_fee_percent=0,
                service_fee_amount=3500, discount=0, total=13500, order_type='delivery', paper_width=width)
    result = format_pre_check(**args, layout=ReceiptAppearance().model_dump())
    rows = [block.get('cells') for block in result.print_document['blocks']]
    assert 'Таомлар' not in str(result) and 'Подытог' not in str(rows)
    assert ['Доставка', '3 500'] in rows and ['Итого', '13 500'] in rows


def test_upgrade_changes_only_open_takeaway(tmp_path):
    engine = create_engine(f"sqlite:///{tmp_path / 'legacy.sqlite'}")
    with engine.begin() as conn:
        Base.metadata.create_all(conn)
        conn.execute(text('ALTER TABLE orders DROP COLUMN service_fee_fixed'))
        for i, (kind, paid, status) in enumerate([('takeaway', 0, 'PENDING'), ('takeaway', 1, 'PAID'),
                                                 ('delivery', 0, 'PENDING'), ('takeaway', 0, 'CANCELLED')], 1):
            conn.execute(text("""INSERT INTO orders(id, restaurant_id, order_number, order_type, is_paid, status,
                advance_amount, version, subtotal, discount, service_fee_percent, service_fee_amount, total)
                VALUES (:i,1,:number,:kind,:paid,:status,0,4,10000,150,10,1000,10850)"""),
                dict(i=i, number=str(i), kind=kind, paid=paid, status=status))
        for _ in range(2):
            _sync_schema_migrations(conn)
        rows = conn.execute(text('SELECT version,total,service_fee_percent FROM orders ORDER BY id')).all()
        assert rows == [(5, 9850, 0)] + [(4, 10850, 10)] * 3
    engine.dispose()


async def test_table_precheck_uses_discount_and_advance(env):
    rid, req, create = env
    order = await create()
    async with AsyncSessionLocal() as db:
        table = await db.get(Table, rid)
        table.deposit_amount = 2000
        saved = await db.get(Order, order['id'])
        saved.discount = 1000
        saved.total = 10000
        await db.commit()
    listing = (await req('GET', f'/orders/?restaurant_id={rid}&active_only=true')).json()
    assert (listing[0]['discount'], listing[0]['advance_amount']) == (1000, 2000)
    bill = (await req('GET', f'/tables/{rid}/bill')).json()
    assert (bill['service_fee_amount'], bill['discount'], bill['grand_total'], bill['amount_due']) == (1000, 1000, 10000, 8000)
    response = await req('POST', f'/tables/{rid}/print-bill', {})
    assert response.status_code == 200, response.text
    assert response.json()['total'] == bill['grand_total']
    async with AsyncSessionLocal() as db:
        archive = await db.scalar(select(ReceiptArchive).where(ReceiptArchive.order_id == order['id']))
        assert archive.advance_amount == 2000
        assert '8 000' in archive.raw_text
    paid = await req('POST', f"/orders/{order['id']}/checkout", {'print_receipt': False})
    assert paid.status_code == 200, paid.text
    assert (paid.json()['total'], paid.json()['advance_amount']) == (10000, 2000)


def test_pdf_draws_fixed_delivery_without_intermediate_total(monkeypatch, tmp_path):
    from app.core import pdf_generator
    from reportlab.pdfgen.canvas import Canvas
    original = Canvas.drawString
    labels = []
    def capture(self, x, y, value, *args, **kwargs):
        labels.append(value)
        return original(self, x, y, value, *args, **kwargs)
    monkeypatch.setattr(Canvas, 'drawString', capture)
    monkeypatch.setattr(pdf_generator, 'PDF_ARCHIVE_BASE', str(tmp_path))
    path = pdf_generator.generate_checkout_receipt_pdf_sync(
        dict(order_number='DEMO', order_type='delivery', subtotal=10000, service_fee_amount=3500, total=13500))
    from pathlib import Path
    assert Path(path).read_bytes().startswith(b'%PDF')
    assert 'Dastavka:' in labels and 'Oraliq jami:' not in labels
