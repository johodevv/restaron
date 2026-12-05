from datetime import datetime, timezone
import pytest
from app.core.database import AsyncSessionLocal
from app.models import Order, OrderItem, ReceiptArchive, MenuItem
from test_audit_regressions import env

pytestmark = pytest.mark.anyio
PERIOD = '&from_at=2026-11-15T19:00:00Z&to_at=2026-11-16T19:00:00Z'

def test_report_money_uses_project_half_up_rounding():
    from app.services.report_catalog import amount
    assert amount('1.005')=='1.01'
    assert amount('-1.005')=='-1.01'
    from app.services.report_catalog import stamp
    assert stamp(datetime(2026,11,16))=='2026-11-16T00:00:00+00:00'
    assert stamp(None) is None

async def history(rid):
    async with AsyncSessionLocal() as db:
        order = Order(restaurant_id=rid, order_number=f'REPORT-{rid}', waiter_id=rid+1,
            status='paid', is_paid=True, total=330, subtotal=300, cash_amount=330,
            service_fee_amount=30, closed_at=datetime(2026,11,16,tzinfo=timezone.utc))
        db.add(order)
        await db.flush()
        for count in (1,2):
            db.add(OrderItem(order_id=order.id, menu_item_id=rid, name_snapshot='OLD somsa',
                quantity=count, unit_price=100,total_price=count*100))
        db.add(ReceiptArchive(restaurant_id=rid,order_id=order.id,receipt_number=f'R-{rid}',receipt_type='final_bill',
            waiter_name='OLD waiter',table_name='OLD table',items_json=[
                {'name':'OLD somsa','quantity':1,'total_price':100,'unit':'dona','is_weighted':False},
                {'name':'OLD somsa','quantity':2,'total_price':200,'unit':'dona','is_weighted':False}]))
        await db.commit()
        return order.id

async def test_dishes_history_distinct_orders_and_tenant(env):
    rid, req, _ = env
    order_id = await history(rid)
    overview = await req('GET', f'/stats/report-overview?restaurant_id={rid}' + PERIOD)
    assert overview.status_code == 200, overview.text
    summary = overview.json()
    series = summary['timeline']
    assert series['unit'] == 'hour' and len(series['rows']) == 24
    sold, = (row for row in series['rows'] if row['orders_count'])
    assert sold == {'start': '2026-11-16T05:00:00+05:00', 'orders_count': 1, 'sales_amount': '330.00'}
    assert sold['sales_amount'] == summary['current']['totals']['sales_amount']
    async with AsyncSessionLocal() as db:
        (await db.get(MenuItem,rid)).name='NEW name'
        await db.commit()
    result=await req('GET',f'/stats/reports/dishes?restaurant_id={rid+1}'+PERIOD)
    assert result.status_code==200, result.text
    data=result.json()
    assert len(data['rows'])==1
    row=data['rows'][0]
    assert row['name']=='OLD somsa' and row['quantity']=='3'
    assert row['orders_count']==1 and row['sales_amount']=='300.00'
    assert row['unit']=='dona'
    assert row['order_ids']==[order_id]
    assert 'NEW name' not in result.text
    staff=(await req('GET',f'/stats/reports/employees?restaurant_id={rid}'+PERIOD)).json()
    assert staff['rows'][0]['name']=='OLD waiter'
    detail=(await req('GET',f'/stats/report-orders/{order_id}')).json()
    assert detail['items'][0]['name']=='OLD somsa'

async def test_catalog_missing_data_and_exports(env):
    rid, req, _ = env
    await history(rid)
    catalog=(await req('GET','/stats/report-catalog')).json()
    assert len(catalog)==25  # O9: weekdays and abc-xyz; O14: weekday-dishes
    assert {'categories','zones','discounts'} <= {item['type'] for item in catalog}
    for kind in ('ingredients','receipts','ingredient-movements','couriers','preorders','preorder-times'):
        data=(await req('GET',f'/stats/reports/{kind}?restaurant_id={rid}'+PERIOD)).json()
        expected='not_used' if kind in ('couriers','preorders','preorder-times') else 'not_recorded'
        assert data['data_status']==expected and data['totals'] is None
    for fmt,magic in [('csv',b'\xef\xbb\xbf'),('xlsx',b'PK'),('pdf',b'%PDF')]:
        response=await req('GET',f'/stats/reports/dishes/export?restaurant_id={rid}&format={fmt}'+PERIOD)
        assert response.status_code==200,response.text[:200]
        assert response.content.startswith(magic)
    assert (await req('GET',f'/stats/reports/unknown?restaurant_id={rid}'+PERIOD)).status_code==404
    for role,code in [(None,401),('chef',403),('waiter',403)]:
        assert (await req('GET',f'/stats/reports/dishes?restaurant_id={rid}'+PERIOD,role=role)).status_code==code

async def test_snapshot_is_immutable_revision_scoped_and_reopenable(env):
    rid,req,_=env
    await history(rid)
    payload={'restaurant_id':rid,'report_type':'dishes','from_at':'2026-11-15T19:00:00Z','to_at':'2026-11-16T19:00:00Z'}
    saved=await req('POST','/stats/report-snapshots',payload)
    assert saved.status_code==201,saved.text
    sid=saved.json()['id']
    async with AsyncSessionLocal() as db:
        order=await db.get(Order,saved.json()['result']['rows'][0]['order_ids'][0])
        order.total=999
        from sqlalchemy import select
        receipt=await db.scalar(select(ReceiptArchive).where(ReceiptArchive.order_id==order.id))
        receipt.items_json=[{'name':'CHANGED receipt','quantity':1,'total_price':600,'unit':'dona','is_weighted':False}]
        await db.commit()
    reopened=await req('GET',f'/stats/report-snapshots/{sid}')
    assert reopened.json()==saved.json()
    revised=await req('POST','/stats/report-snapshots',{**payload,'supersedes_id':sid})
    assert revised.status_code==201 and revised.json()['id']!=sid
    assert saved.json()['result']['rows'][0]['name']=='OLD somsa'
    assert revised.json()['result']['rows'][0]['name']=='CHANGED receipt'
    assert (await req('GET',f'/stats/report-snapshots/{sid}',role='waiter')).status_code==403
    warehouse=await req('POST','/stats/report-snapshots',{**payload,'report_type':'ingredients'})
    assert warehouse.status_code==201,warehouse.text
    wid=warehouse.json()['id']
    assert (await req('GET',f'/stats/report-snapshots/{wid}',role='cashier')).status_code==403
    assert (await req('GET',f'/stats/report-snapshots/{wid}/export',role='cashier')).status_code==403
    listed=(await req('GET',f'/stats/report-snapshots?restaurant_id={rid}',role='cashier')).json()
    assert all(row['id']!=wid for row in listed)

async def test_sales_receipts_debt_collections_and_grouped_reports(env):
    from app.models.debt import Debt,DebtPaymentRecord
    from app.models.deposit import DepositMovement
    from app.models.audit_log import AuditLog
    from app.models.receipt import ShiftReport
    from sqlalchemy import select
    rid,req,_=env
    await history(rid)
    instant=datetime(2026,11,16,tzinfo=timezone.utc)
    async with AsyncSessionLocal() as db:
        debt=Debt(restaurant_id=rid,customer_name='Recorded debt',customer_phone='9980000000',
            amount=100,paid_amount=20,remaining_amount=80,created_at=datetime(2026,11,10,tzinfo=timezone.utc))
        legacy=Debt(restaurant_id=rid,customer_name='Legacy debt',customer_phone='9980000001',
            amount=50,paid_amount=10,remaining_amount=40,created_at=datetime(2026,11,10,tzinfo=timezone.utc))
        db.add_all([debt,legacy]);await db.flush()
        db.add(DebtPaymentRecord(debt_id=debt.id,restaurant_id=rid,user_id=rid,amount=20,created_at=instant))
        db.add(DepositMovement(restaurant_id=rid,table_id=rid,user_id=rid,kind='deposit',amount=15,cash_amount=15,created_at=instant))
        db.add(AuditLog(restaurant_id=rid,user_name='OLD user',action='cancel_kitchen_item_qty',entity_type='order',entity_id='1',details={'quantity':2,'reason':'Sinov'},created_at=instant))
        db.add(ShiftReport(restaurant_id=rid,shift_number=1,total_sales=330,total_cash=330,created_at=instant))
        await db.commit()
    async def report(kind,extra=''):
        r=await req('GET',f'/stats/reports/{kind}?restaurant_id={rid}'+PERIOD+extra)
        assert r.status_code==200,r.text
        return r.json()
    summary=await report('summary')
    assert summary['totals']['sales_amount']=='330.00'
    assert summary['totals']['received_amount']=='365.00'
    payments=await report('payments','&limit=1')
    assert len(payments['rows'])==1 and payments['pagination']['total']==3
    assert payments['totals']['received_amount']=='365.00'
    assert (await report('payment-types'))['rows'][0]['received_amount']=='365.00'
    for kind in ('days','tables','order-types','orders','services','cancellations','shifts'):
        assert (await report(kind))['rows']
    assert (await report('days'))['rows'][0]['received_amount']=='365.00'
    debts=(await report('debts'))['rows']
    normal=next(row for row in debts if row['name']=='Recorded debt')
    old=next(row for row in debts if row['name']=='Legacy debt')
    assert normal['opening_amount']=='100.00' and normal['closing_amount']=='80.00'
    assert old['opening_amount'] is None and old['closing_amount'] is None

async def test_weighted_units_and_unknown_history_never_use_live_menu(env):
    from sqlalchemy import select
    rid,req,_=env
    oid=await history(rid)
    async with AsyncSessionLocal() as db:
        receipt=await db.scalar(select(ReceiptArchive).where(ReceiptArchive.order_id==oid))
        receipt.items_json=[{'name':'Weighted','quantity':2,'weight':0.25,'unit':'kg','is_weighted':True,'total_price':100},
            {'name':'Weighted','quantity':1,'weight':1.5,'unit':'l','is_weighted':True,'total_price':200},
            {'name':None,'quantity':1,'is_weighted':True,'unit':'kg','total_price':30}]
        await db.commit()
    data=(await req('GET',f'/stats/reports/dishes?restaurant_id={rid}'+PERIOD+'&sort=-quantity')).json()
    assert data['data_status']=='partial'
    quantities={row['unit']:row['quantity'] for row in data['rows'] if row['name']=='Weighted'}
    assert quantities=={'kg':'0.50','l':'1.5'}
    unknown=next(row for row in data['rows'] if row['name'] is None)
    assert unknown['quantity'] is None
    assert (await req('GET',f'/stats/reports/dishes?restaurant_id={rid}'+PERIOD+'&sort=SQL')).status_code==400
    assert (await req('GET',f'/stats/reports/ingredients?restaurant_id={rid}'+PERIOD,role='cashier')).status_code==403

async def test_overview_uses_recorded_order_lines_for_a_missing_receipt(env):
    from sqlalchemy import delete
    rid,req,_=env
    oid=await history(rid)
    async with AsyncSessionLocal() as db:
        await db.execute(delete(ReceiptArchive).where(ReceiptArchive.order_id==oid))
        await db.commit()
    response=await req('GET',f'/stats/report-overview?restaurant_id={rid}'+PERIOD)
    assert response.status_code==200,response.text
    overview=response.json()
    dishes=(await req('GET',f'/stats/reports/dishes?restaurant_id={rid}'+PERIOD+'&sort=-quantity')).json()
    assert overview['top_dishes']==dishes['rows']
    assert overview['dish_warnings']==dishes['warnings']
    assert overview['top_dishes'][0]['sales_amount']=='300.00'

async def test_missing_money_is_unknown_instead_of_zero(env):
    from sqlalchemy import update,select
    rid,req,_=env
    oid=await history(rid)
    async with AsyncSessionLocal() as db:
        await db.execute(update(Order).where(Order.id==oid).values(total=None,cash_amount=None))
        receipt=await db.scalar(select(ReceiptArchive).where(ReceiptArchive.order_id==oid))
        receipt.items_json=[{'name':'Known name','quantity':1,'is_weighted':False,'unit':'dona'}]
        await db.commit()
    summary=(await req('GET',f'/stats/reports/summary?restaurant_id={rid}'+PERIOD)).json()
    assert summary['data_status']=='partial'
    assert summary['totals']['sales_amount'] is None and summary['totals']['received_amount'] is None
    dishes=(await req('GET',f'/stats/reports/dishes?restaurant_id={rid}'+PERIOD)).json()
    assert dishes['rows'][0]['sales_amount'] is None
