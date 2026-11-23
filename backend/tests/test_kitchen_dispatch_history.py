"""Physical output is stubbed; exercise the same worker, history and HTTP routes as service mode."""
import asyncio
from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import create_engine, delete, select

from app.core.database import AsyncSessionLocal, Base, _sync_schema_migrations
from app.core.kitchen_history import RETRY_HEADER
from app.core.printer_queue import _execute_print_job
from app.models import AuditLog, MenuItem, OrderItem, PrintJob, ReceiptArchive
from test_audit_regressions import env
from test_stage1_print_reprints import kitchen_ticket

pytestmark = pytest.mark.anyio


async def test_driver_signature_legacy_metadata_and_archived_copy_after_retention(env, monkeypatch):
    rid, req, order, ticket = await kitchen_ticket(env)
    delivered = []

    def fake_driver(**kwargs):
        delivered.append(kwargs)
        return {'success': True}

    monkeypatch.setattr('app.core.printer_service.print_to_windows_printer', fake_driver)
    await _execute_print_job(ticket['job_id'])
    async with AsyncSessionLocal() as db:
        archive = await db.scalar(select(ReceiptArchive).where(ReceiptArchive.order_id == order['id']))
        assert archive.kitchen_dispatch['delivered']
        archive_id = archive.id
        await db.execute(delete(PrintJob).where(PrintJob.id == ticket['job_id']))
        await db.commit()
    copied = await req('POST', f'/receipts/{archive_id}/print-usb', {}, key='copy-retained-ticket')
    assert copied.status_code == 200, copied.text
    copied_id = copied.json()['job_id']
    async with AsyncSessionLocal() as db:
        job = await db.get(PrintJob, copied_id)
        assert job.options['source_print_job_id'] == ticket['job_id']
        job.options = {**job.options, 'old_unrecognized_tracking_key': 12}
        await db.commit()
    await _execute_print_job(copied_id)
    async with AsyncSessionLocal() as db:
        assert (await db.get(PrintJob, copied_id)).status == 'done'
    assert [call['printer_name'] for call in delivered] == ['192.0.2.10', '192.0.2.10']
    assert ticket['raw_text'] == delivered[0]['raw_text']
    assert delivered[1]['raw_text'].endswith(ticket['raw_text']) and 'TAKROR' in delivered[1]['raw_text']
    assert delivered[1]['print_document'] == delivered[0]['print_document'] or (
        delivered[1]['print_document']['blocks'][1:] == delivered[0]['print_document']['blocks'])


async def test_partial_decrease_reprint_and_final_cancel_keep_dispatched_routes(env):
    rid, req, create = env
    order = await create([{'menu_item_id': rid, 'quantity': 4}])
    path = f"/orders/{order['id']}"
    item = path + f"/items/{order['items'][0]['id']}"
    async with AsyncSessionLocal() as db:
        (await db.get(MenuItem, rid)).kitchen_station = 'all'
        await db.commit()
    first = await req('POST', path+'/send-to-kitchen', {})
    assert {t['printer_name'] for t in first.json()['tickets']} == {'192.0.2.10', '192.0.2.11'}
    async with AsyncSessionLocal() as db:
        (await db.get(MenuItem, rid)).kitchen_station = 'bar'
        await db.commit()
    assert (await req('PATCH', item+'/delta', {'delta': 2})).status_code == 200
    assert (await req('POST', path+'/send-to-kitchen?reprint=true', {})).status_code == 409
    second = await req('POST', path+'/send-to-kitchen', {})
    assert [t['printer_name'] for t in second.json()['tickets']] == ['TEST-USB']
    kitchen = (await req('GET', '/kitchen/orders', role='chef')).json()
    assert set(kitchen[0]['items'][0]['kitchen_stations']) == {'hot_kitchen', 'cold_kitchen', 'bar'}
    await req('PATCH', f'/restaurants/{rid}/settings', {'printer_kitchen1_name': 'NEW-HOT', 'printer_bar_name': 'NEW-BAR'})
    assert (await req('PATCH', item+'/delta', {'delta': -3})).status_code == 200
    kitchen = (await req('GET', '/kitchen/orders', role='chef')).json()
    assert set(kitchen[0]['items'][0]['kitchen_stations']) == {'hot_kitchen', 'cold_kitchen'}
    async with AsyncSessionLocal() as db:
        jobs = (await db.scalars(select(PrintJob).where(PrintJob.order_id == order['id']))).all()
        assert len(jobs) == 3 and all(j.ticket_type != 'cancel' for j in jobs)
        for job in jobs:
            job.status = 'done'
        await db.commit()
    repeated = await req('POST', path+'/send-to-kitchen?reprint=true', {})
    assert repeated.status_code == 200, repeated.text
    assert {(t['printer_name'], t['items'][0]['quantity']) for t in repeated.json()['tickets']} == {
        ('192.0.2.10', 3), ('192.0.2.11', 3)}
    assert (await req('DELETE', item)).status_code == 200
    async with AsyncSessionLocal() as db:
        assert await db.scalar(select(PrintJob.id).where(PrintJob.order_id == order['id'], PrintJob.ticket_type == 'cancel')) is None


@pytest.mark.parametrize('has_source', [True, False])
async def test_legacy_kitchen_line_uses_exact_archive_or_preserves_order(env, has_source):
    rid, req, order, ticket = await kitchen_ticket(env)
    item_id = order['items'][0]['id']
    async with AsyncSessionLocal() as db:
        (await db.get(OrderItem, item_id)).kitchen_dispatches = None
        (await db.get(MenuItem, rid)).kitchen_station = 'bar'
        archive = await db.scalar(select(ReceiptArchive).where(ReceiptArchive.order_id == order['id']))
        archive.kitchen_dispatch = None
        source = await db.get(PrintJob, ticket['job_id'])
        if has_source:
            source.raw_text = RETRY_HEADER + source.raw_text
            source.status = 'done'
            source.options = {}
        else:
            await db.delete(source)
        await db.commit()
    response = await req('DELETE', f"/orders/{order['id']}/items/{item_id}")
    async with AsyncSessionLocal() as db:
        cancel = await db.scalar(select(PrintJob).where(PrintJob.order_id == order['id'], PrintJob.ticket_type == 'cancel'))
        assert response.status_code == 200, response.text
        assert cancel is None and await db.get(OrderItem, item_id) is None


async def test_queue_details_manual_resolution_and_scopes(env):
    rid, req, order, ticket = await kitchen_ticket(env)
    jid = ticket['job_id']
    async with AsyncSessionLocal() as db:
        foreign = PrintJob(restaurant_id=rid+1, printer_name='Other', ticket_type='kitchen', raw_text='OTHER',
                           status='uncertain')
        db.add(foreign)
        await db.commit()
        foreign_id = foreign.id
    assert (await req('GET', f'/receipts/print-jobs/summary?restaurant_id={rid+1}')).status_code == 403
    assert (await req('GET', f'/receipts/print-jobs?ids={foreign_id}')).json() == []
    assert (await req('POST', f'/receipts/print-jobs/{foreign_id}/resolve?action=printed')).status_code == 404
    summary = (await req('GET', '/receipts/print-jobs/summary')).json()
    row = next(row for group in summary for row in group['jobs'] if row['id'] == jid)
    assert (row['order_number'], row['station'], row['status']) == (order['order_number'], 'hot_kitchen', 'pending')
    assert not any(group['jobs'] for group in (await req('GET', '/receipts/print-jobs/summary', role='waiter')).json())
    path = f'/receipts/print-jobs/{jid}/resolve?action=fulfilled'
    assert (await req('POST', path)).status_code == 400
    results = await asyncio.gather(req('POST', path+'&reason=manually-delivered'), req('POST', path+'&reason=duplicate'))
    assert sorted(resp.status_code for resp in results) == [200, 409]
    async with AsyncSessionLocal() as db:
        job = await db.get(PrintJob, jid)
        assert job.status == 'cancelled' and job.printed_at is None
        audit = await db.scalar(select(AuditLog).where(AuditLog.action == 'print_delivery_resolved'))
        assert audit.details['previous_status'] == 'pending' and audit.details['reason'] in ('manually-delivered', 'duplicate')


async def test_upgrade_holds_only_old_pending_once_and_keeps_evidence():
    engine = create_engine('sqlite:///:memory:')
    with engine.begin() as conn:
        Base.metadata.create_all(conn)
        conn.exec_driver_sql('ALTER TABLE receipt_archives DROP COLUMN kitchen_dispatch')
        for status in ('pending', 'printing', 'uncertain', 'paused', 'cancelled', 'done'):
            conn.execute(PrintJob.__table__.insert().values(restaurant_id=1, printer_name='OLD', raw_text=status,
                         status=status, last_error='existing', attempts=3))
        _sync_schema_migrations(conn)
        conn.execute(PrintJob.__table__.insert().values(restaurant_id=1, printer_name='NEW', raw_text='new', status='pending'))
        _sync_schema_migrations(conn)
        states = dict(conn.execute(select(PrintJob.raw_text, PrintJob.status)).all())
        assert states == {'pending':'paused', 'printing':'printing', 'uncertain':'uncertain', 'paused':'paused',
                          'cancelled':'cancelled', 'done':'done', 'new':'pending'}
        entries = conn.execute(select(AuditLog.details).where(AuditLog.action == 'print_upgrade_hold')).scalars().all()
        assert len(entries) == 1 and entries[0]['previous_error'] == 'existing' and entries[0]['attempts'] == 3
    engine.dispose()


async def test_menu_writes_canonical_stations_and_preserves_unknown_historical_value(env):
    from app.core.kitchen_stations import STATION_ALIASES
    rid, req, _ = env
    create = {'name': 'Somsa', 'price': 9000, 'category_id': rid}
    new = await req('POST', '/menu/items', {**create, 'kitchen_station': ' MANGAL '})
    assert new.status_code == 201 and new.json()['kitchen_station'] == 'cold_kitchen'
    default = await req('POST', '/menu/items', {**create, 'name': 'Default'})
    assert default.status_code == 201 and default.json()['kitchen_station'] == 'hot_kitchen'
    for bad in (None, '', 'ozgarib-qolgan'):
        assert (await req('POST', '/menu/items', {**create, 'kitchen_station': bad})).status_code == 422
    item = f"/menu/items/{new.json()['id']}"
    for canonical, aliases in STATION_ALIASES.items():
        for alias in aliases:
            result = await req('PATCH', item, {'kitchen_station': ' ' + alias.upper() + ' '})
            assert result.status_code == 200 and result.json()['kitchen_station'] == canonical, result.text
    async with AsyncSessionLocal() as db:
        (await db.get(MenuItem, new.json()['id'])).kitchen_station = 'old-custom-station'
        await db.commit()
    for body in ({'name': 'Somsa 2'}, {'name': 'Somsa 3', 'kitchen_station': 'old-custom-station'}):
        result = await req('PATCH', item, body)
        assert result.status_code == 200 and result.json()['kitchen_station'] == 'old-custom-station'
    assert (await req('PATCH', item, {'kitchen_station': 'unknown-printer'})).status_code == 422
    result = await req('PATCH', item, {'kitchen_station': 'customer'})
    assert result.status_code == 200 and result.json()['kitchen_station'] == 'customer_only'


@pytest.mark.parametrize('portion', [0.25, 0.5, 0.6, 0.75])
async def test_fractional_portion_price_dispatch_and_sales_history(env, portion):
    rid, req, create = env
    order = await create([{'menu_item_id': rid, 'quantity': 1 + portion}])
    assert order['subtotal'] == 10000 * (1 + portion)
    path = f"/orders/{order['id']}"
    delta_path = path + f"/items/{order['items'][0]['id']}/delta"
    assert (await req('PATCH', delta_path, {'delta': -0.0000000001})).status_code == 422
    assert (await req('PATCH', delta_path, {'delta': -portion})).json()['subtotal'] == 10000
    line = await req('PATCH', delta_path, {'delta': portion - 1})
    assert line.status_code == 200, line.text
    assert line.json()['subtotal'] == 10000 * portion
    assert line.json()['items'][0]['quantity'] == portion
    for additional in [False, True]:
        if additional:
            assert (await req('PATCH', delta_path, {'delta': 1})).status_code == 200
        sent = await req('POST', path + '/send-to-kitchen', {})
        assert sent.status_code == 200, sent.text
        ticket, = sent.json()['tickets']
        assert ticket['items'][0]['quantity'] == (1 if additional else portion)
        if not additional:
            assert str(portion) in ticket['raw_text']
    saved = (await req('GET', path)).json()
    assert saved['items'][0]['sent_quantity'] == 1 + portion and saved['subtotal'] == 10000 * (1 + portion)
    paid = await req('POST', path + '/checkout', {'payment_method': 'cash', 'print_receipt': False})
    assert paid.status_code == 200, paid.text
    async with AsyncSessionLocal() as db:
        receipt = await db.scalar(select(ReceiptArchive).where(
            ReceiptArchive.order_id == order['id'], ReceiptArchive.receipt_type == 'final_bill'))
        assert receipt.items_json[0]['quantity'] == 1 + portion
    today = datetime.now(timezone.utc).date()
    result = await req('GET', f'/stats/report-overview?restaurant_id={rid}'
                       f'&from_at={today - timedelta(days=1)}T00:00:00Z&to_at={today + timedelta(days=2)}T00:00:00Z')
    assert result.status_code == 200, result.text
    assert float(result.json()['top_dishes'][0]['quantity']) == 1 + portion


@pytest.mark.parametrize('quantity,amount', [(0.25, 1250), (0.5, 2500), (0.6, 3000)])
async def test_portion_editor_replaces_label_and_bills_actual_quantity(env, quantity, amount):
    rid, req, create = env
    async with AsyncSessionLocal() as db:
        (await db.get(MenuItem, rid)).price = 5000
        await db.commit()
    order = await create([{'menu_item_id': rid, 'quantity': 1, 'portion_size': '0.5'}])
    path = f"/orders/{order['id']}"
    endpoint = path + f"/items/{order['items'][0]['id']}/quantity"
    await req('POST', path + '/send-to-kitchen', {})
    version = (await req('GET', path)).json()['version']
    body = {'quantity': quantity, 'expected_amount': amount, 'expected_version': version}
    assert (await req('PATCH', endpoint, {**body, 'expected_amount': 5000})).status_code == 409
    result = await req('PATCH', endpoint, body)
    assert result.status_code == 200, result.text
    line, = result.json()['items']
    assert line['portion_size'] is None and line['quantity'] == line['sent_quantity'] == quantity
    assert result.json()['subtotal'] == line['total_price'] == amount
    assert (await req('PATCH', endpoint, body)).status_code == 409
    assert (await req('POST', path + '/send-to-kitchen', {})).json()['nothing_new']
    assert (await req('POST', path + '/checkout', {'payment_method': 'cash', 'print_receipt': False})).status_code == 200
    async with AsyncSessionLocal() as db:
        receipt = await db.scalar(select(ReceiptArchive).where(
            ReceiptArchive.order_id == order['id'], ReceiptArchive.receipt_type == 'final_bill'))
        assert receipt.items_json[0]['quantity'] == quantity and receipt.items_json[0]['total_price'] == amount
