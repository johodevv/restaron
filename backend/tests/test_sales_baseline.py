from datetime import timedelta
from unittest.mock import patch
import pytest
from sqlalchemy import select,func
from test_audit_regressions import env
from app.core.database import AsyncSessionLocal
from app.core.timeutil import uz_day_bounds_utc
from app.models import Order,PrintJob

pytestmark=pytest.mark.anyio


async def test_confirmed_takeaway_creation_and_print_job_commit_together(env):
    rid,req,_=env
    payload={'restaurant_id':rid,'order_type':'takeaway','items':[{'menu_item_id':rid,'quantity':1}],
             'send_to_kitchen_immediately':True}
    await req('PATCH',f'/restaurants/{rid}/settings',{'printer_kitchen1_name':''})
    failed=await req('POST','/orders/waiter-create',payload,'waiter',key='create-confirm')
    assert failed.status_code==400,failed.text
    async with AsyncSessionLocal() as db:
        assert await db.scalar(select(func.count(Order.id)))==0
        assert await db.scalar(select(func.count(PrintJob.id)))==0
    await req('PATCH',f'/restaurants/{rid}/settings',{'printer_kitchen1_name':'TEST-HOT'})
    first=await req('POST','/orders/waiter-create',payload,'waiter',key='create-confirm')
    again=await req('POST','/orders/waiter-create',payload,'waiter',key='create-confirm')
    assert first.status_code==201,first.text
    assert first.json()==again.json() and first.json()['items'][0]['sent_quantity']==1
    async with AsyncSessionLocal() as db:
        assert await db.scalar(select(func.count(Order.id)))==1
        assert await db.scalar(select(func.count(PrintJob.id)))==1


async def test_unpaid_accounts_are_separate_and_yesterdays_sale_closed_today_counts_today(env):
    rid,req,create=env
    unpaid=await create()
    data=(await req('GET',f'/stats/dashboard?restaurant_id={rid}')).json()['today']
    assert data['total_revenue']==0 and data['open_accounts_total']==11000
    assert data['cash_in_drawer']==0
    paid=await create(table=rid+1)
    start,_=uz_day_bounds_utc()
    async with AsyncSessionLocal() as db:
        order=await db.get(Order,paid['id']);order.created_at=start-timedelta(hours=2)
        await db.commit()
    response=await req('POST',f"/orders/{paid['id']}/checkout",{'print_receipt':False})
    assert response.status_code==200,response.text
    data=(await req('GET',f'/stats/dashboard?restaurant_id={rid}')).json()['today']
    assert data['total_revenue']==11000 and data['cash_in_drawer']==11000
    assert data['open_accounts_total']==11000 and data['order_total_amount']==11000
    chart=(await req('GET',f'/stats/revenue-chart?restaurant_id={rid}&days=1')).json()
    assert chart[0]['revenue']==11000 and chart[0]['orders']==1


async def test_final_confirmation_is_atomic_and_retries_print_only_new_quantity(env):
    rid,req,create=env
    order=await create();oid=order['id']
    path=f'/orders/{oid}/send-to-kitchen'
    await req('PATCH',f'/restaurants/{rid}/settings',{'printer_kitchen1_name':''})
    assert (await req('POST',path,{},'waiter',key='confirm-one')).status_code==400
    assert (await req('GET',f'/orders/{oid}')).json()['items'][0]['sent_quantity']==0
    await req('PATCH',f'/restaurants/{rid}/settings',{'printer_kitchen1_name':'TEST-HOT'})
    first=await req('POST',path,{},'waiter',key='confirm-one')
    again=await req('POST',path,{},'waiter',key='confirm-one')
    assert first.status_code==200 and again.json()==first.json()
    await req('POST',f'/orders/{oid}/add-items',{'items':[{'menu_item_id':rid,'quantity':2}]})
    extra=await req('POST',path,{},'waiter',key='confirm-two')
    assert extra.json()['items_count']==2
    async with AsyncSessionLocal() as db:
        assert await db.scalar(select(func.count(PrintJob.id)).where(PrintJob.order_id==oid))==2
