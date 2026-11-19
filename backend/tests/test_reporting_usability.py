"""Evidence-based report summaries, snapshots, exact periods and counted cash."""
import asyncio
from datetime import datetime, timezone
from unittest.mock import AsyncMock

import pytest
from sqlalchemy import select, create_engine, text, inspect
from app.core.database import AsyncSessionLocal, Base, _sync_schema_migrations
from app.models import Category, Order, OrderItem, ReceiptArchive
from app.models.receipt import ShiftReport
from app.models.audit_log import AuditLog
from test_audit_regressions import env
from test_report_catalog import history, PERIOD

pytestmark = pytest.mark.anyio
START='2026-11-15T19:00:00Z'
END='2026-11-16T19:00:00Z'


async def test_overview_ranks_dishes_by_quantity_before_limiting_to_ten(env):
    rid, req, _ = env
    order_id = await history(rid)
    async with AsyncSessionLocal() as db:
        receipt = await db.scalar(select(ReceiptArchive).where(ReceiptArchive.order_id == order_id))
        def line(name, quantity, total):
            return dict(name=name, quantity=quantity, total_price=total, unit='dona', is_weighted=False)
        receipt.items_json = [line('Somsa', 2, 30000), line('Somsa', 4, 60000), line('Stek', 1, 190000),
                              *(line(f'Taom {i}', 2, 100000) for i in range(9))]
        await db.commit()
    response = await req('GET', f'/stats/report-overview?restaurant_id={rid}' + PERIOD)
    assert response.status_code == 200, response.text
    rows = response.json()['top_dishes']
    assert len(rows) == 10
    assert (rows[0]['name'], rows[0]['quantity'], rows[0]['sales_amount']) == ('Somsa', '6', '90000.00')
    assert 'Stek' not in [row['name'] for row in rows]


async def test_new_category_history_survives_menu_edits_and_legacy_is_unknown(env):
    rid,req,create=env
    before=await create()
    async with AsyncSessionLocal() as db:
        item=await db.scalar(select(OrderItem).where(OrderItem.order_id==before['id']))
        assert item.category_name_snapshot=='Taomlar'
        (await db.get(Category,rid)).name='Yangi kategoriya'
        await db.commit()
    # A new item in a different category also captures its own category.
    assert (await req('POST',f"/orders/{before['id']}/add-items",{'items':[{'menu_item_id':rid+3,'quantity':1}]})).status_code==200
    paid=await req('POST',f"/orders/{before['id']}/checkout",{'print_receipt':False})
    assert paid.status_code==200,paid.text
    async with AsyncSessionLocal() as db:
        receipt=await db.scalar(select(ReceiptArchive).where(ReceiptArchive.order_id==before['id'],ReceiptArchive.receipt_type=='final_bill'))
        assert [item['category_name'] for item in receipt.items_json]==['Taomlar','Yangi kategoriya']
        receipt.created_at=datetime(2026,11,16,tzinfo=timezone.utc)
        (await db.get(Order,before['id'])).closed_at=datetime(2026,11,16,tzinfo=timezone.utc)
        await db.commit()
    legacy=await history(rid)
    result=await req('GET',f'/stats/reports/categories?restaurant_id={rid}'+PERIOD)
    assert result.status_code==200,result.text
    rows={row['name']:row for row in result.json()['rows']}
    assert rows['Taomlar']['sales_amount']=='10000.00'
    assert rows['Yangi kategoriya']['sales_amount']=='5000.00'
    assert rows[None]['sales_amount']=='300.00'
    assert rows[None]['order_ids']==[legacy]
    assert rows['Taomlar']['orders_count']==1
    assert 'hozirgi kategoriya' in str(result.json()['warnings'])
    response=await req('GET',f'/stats/reports/categories/export?restaurant_id={rid}&format=csv'+PERIOD)
    assert response.status_code==200 and 'Taomlar' in response.text


async def test_overview_comparison_tenant_scope_and_exact_boundaries(env):
    rid,req,create=env
    oid=await history(rid)
    async with AsyncSessionLocal() as db:
        current=await db.get(Order,oid)
        current.discount=5
        previous=Order(restaurant_id=rid,order_number='PREVIOUS',is_paid=True,status='paid',
            subtotal=100,total=110,cash_amount=110,service_fee_amount=10,
            closed_at=datetime(2026,11,15,tzinfo=timezone.utc))
        excluded=Order(restaurant_id=rid,order_number='END-EXCLUDED',is_paid=True,status='paid',
            total=999,cash_amount=999,closed_at=datetime(2026,11,16,19,tzinfo=timezone.utc))
        other=Order(restaurant_id=rid+1,order_number='OTHER-TENANT',is_paid=True,status='paid',
            total=9999,cash_amount=9999,closed_at=datetime(2026,11,16,tzinfo=timezone.utc))
        db.add_all([previous,excluded,other]);await db.commit()
    opened=await create()
    result=await req('GET',f'/stats/report-overview?restaurant_id={rid+1}&from_at={START}&to_at={END}&compare_from=2026-11-14T19:00:00Z&compare_to={START}')
    assert result.status_code==200,result.text
    data=result.json()
    assert data['current']['totals']['sales_amount']=='330.00'
    assert data['previous']['totals']['sales_amount']=='110.00'
    assert data['current']['totals']['cash_received']=='330.00'
    assert data['current']['totals']['discount_amount']=='5.00'
    assert data['current']['totals']['orders_count']==1
    discounts=await req('GET',f'/stats/reports/discounts?restaurant_id={rid}&from_at={START}&to_at={END}')
    assert discounts.status_code==200,discounts.text
    assert discounts.json()['rows'][0]['discount_amount']=='5.00'
    assert discounts.json()['rows'][0]['order_ids']==[oid]
    assert data['top_dishes'][0]['orders_count']==1
    assert data['open_accounts']['order_ids']==[opened['id']]
    assert data['open_accounts']['amount']=='11000.00'
    assert (await req('GET',f'/stats/report-overview?restaurant_id={rid}&from_at={START}&to_at={END}&compare_from={START}')).status_code==422
    assert (await req('GET',f'/stats/report-overview?restaurant_id={rid}&from_at={START}&to_at={END}',role='waiter')).status_code==403


async def test_receipts_kpi_and_cancellation_feed_use_same_half_open_period(env):
    rid,req,_=env
    oid=await history(rid)
    async with AsyncSessionLocal() as db:
        saved=await db.scalar(select(ReceiptArchive).where(ReceiptArchive.order_id==oid))
        saved.created_at=datetime(2026,11,16,tzinfo=timezone.utc)
        db.add(ReceiptArchive(restaurant_id=rid,receipt_type='kitchen',receipt_number='AT-END',created_at=datetime(2026,11,16,19,tzinfo=timezone.utc)))
        for dt in (datetime(2026,11,16,tzinfo=timezone.utc),datetime(2026,11,16,19,tzinfo=timezone.utc)):
            db.add(AuditLog(restaurant_id=rid,user_id=rid+1,user_name='Audit waiter',user_role='waiter',
                action='cancel_kitchen_item_qty',created_at=dt))
        await db.commit()
    query=f'restaurant_id={rid}&from_at={START}&to_at={END}'
    receipts=(await req('GET','/receipts/?'+query)).json()
    assert len(receipts)==1 and receipts[0]['order_id']==oid
    kpi=await req('GET','/stats/waiter-kpi-detail?'+query)
    assert kpi.status_code==200,kpi.text
    assert kpi.json()[0]['total_sales']==330
    assert kpi.json()[0]['cancellation_events']==1
    feed=await req('GET','/audit-logs/kitchen-cancellations?'+query)
    assert feed.status_code==200 and len(feed.json())==1


async def shift(rid,**extra):
    async with AsyncSessionLocal() as db:
        record=ShiftReport(restaurant_id=rid,total_cash=1000,is_closed=True,report_type='z_report',
            created_at=datetime(2026,11,16,tzinfo=timezone.utc),**extra)
        db.add(record);await db.commit();return record.id


async def test_cash_count_is_atomic_audited_once_and_can_report_export_snapshot(env):
    rid,req,_=env
    sid=await shift(rid)
    payload=dict(opening_cash=100,counted_cash=1145,other_cash_in=70,other_cash_out=20)
    results=await asyncio.gather(*[req('POST',f'/stats/shifts/{sid}/cash-count',payload,role='cashier') for _ in range(2)])
    assert sorted(r.status_code for r in results)==[200,409]
    counted=next(r.json() for r in results if r.status_code==200)
    assert counted['expected_cash']=='1150.00' and counted['cash_difference']=='-5.00'
    assert counted['counted_by']=='Audit cashier'
    data=(await req('GET',f'/stats/reports/shifts?restaurant_id={rid}'+PERIOD)).json()
    assert data['rows'][0]['cash_difference']=='-5.00'
    async with AsyncSessionLocal() as db:
        events=(await db.scalars(select(AuditLog).where(AuditLog.action=='shift_cash_counted'))).all()
        assert len(events)==1 and events[0].details['expected_cash']==1150
    saved=await req('POST','/stats/report-snapshots',dict(restaurant_id=rid,report_type='shifts',from_at=START,to_at=END))
    assert saved.status_code==201,saved.text
    assert saved.json()['result']['rows'][0]['counted_cash']=='1145.00'
    exported=await req('GET',f'/stats/reports/shifts/export?restaurant_id={rid}&format=xlsx'+PERIOD)
    assert exported.status_code==200 and exported.content.startswith(b'PK')


async def test_cash_count_rejections_and_audit_failure_leave_record_unchanged(env,monkeypatch):
    rid,req,_=env
    sid=await shift(rid)
    body=dict(opening_cash=0,counted_cash=1000)
    assert (await req('POST',f'/stats/shifts/{sid}/cash-count',body,role='waiter')).status_code==403
    assert (await req('POST',f'/stats/shifts/{sid}/cash-count',{**body,'counted_cash':-1})).status_code==422
    foreign=await shift(rid+1)
    assert (await req('POST',f'/stats/shifts/{foreign}/cash-count',body)).status_code==404
    assert (await req('POST',f'/stats/shifts/{sid}/cash-count',{**body,'other_cash_out':5000})).status_code==422
    monkeypatch.setattr('app.core.audit.log_audit_event',AsyncMock(return_value=None))
    assert (await req('POST',f'/stats/shifts/{sid}/cash-count',body)).status_code==500
    async with AsyncSessionLocal() as db:
        assert (await db.get(ShiftReport,sid)).counted_cash is None


def test_reporting_migration_preserves_existing_rows_and_unknown_history(tmp_path):
    engine=create_engine('sqlite:///'+(tmp_path/'legacy.db').as_posix())
    with engine.begin() as conn:
        Base.metadata.create_all(conn)
        conn.execute(text('ALTER TABLE order_items DROP COLUMN category_name_snapshot'))
        for field in ('counted_cash','opening_cash','other_cash_in','other_cash_out','expected_cash','cash_difference','counted_at','counted_by_name','total_delivery_fee'):
            conn.execute(text('ALTER TABLE shift_reports DROP COLUMN '+field))
        conn.execute(text("INSERT INTO shift_reports(id,restaurant_id,total_cash) VALUES (1,1,12345)"))
        for _ in range(2):_sync_schema_migrations(conn)
        assert conn.execute(text('SELECT total_cash,counted_cash,cash_difference,total_delivery_fee FROM shift_reports WHERE id=1')).one()==(12345,None,None,0)
        assert 'category_name_snapshot' in {c['name'] for c in inspect(conn).get_columns('order_items')}
    engine.dispose()


def test_report_range_index_migrates_and_is_used_without_rewriting_orders(tmp_path):
    from app.core.database import _sync_database_indexes
    engine=create_engine('sqlite:///'+(tmp_path/'report-index.db').as_posix())
    with engine.begin() as conn:
        Base.metadata.create_all(conn)
        conn.execute(text('DROP INDEX ix_orders_restaurant_paid_closed'))
        conn.execute(Order.__table__.insert().values(id=1,restaurant_id=1,order_number='OLD',status='PAID',
            is_paid=True,closed_at=datetime(2026,11,16,12),total=123,version=1))
        for _ in range(2):_sync_database_indexes(conn)
        plan=conn.execute(text("EXPLAIN QUERY PLAN SELECT total FROM orders WHERE restaurant_id=1 AND is_paid=1 AND closed_at>='2026-11-16' AND closed_at<'2026-11-17'")).all()
        assert 'ix_orders_restaurant_paid_closed' in str(plan)
        assert conn.execute(text('SELECT total,version FROM orders WHERE id=1')).one()==(123,1)
    engine.dispose()
