import pytest
from test_audit_regressions import env

pytestmark=pytest.mark.anyio

async def test_average_cost_units_replay_waste_and_reversal(env):
    rid,req,_=env
    base=f'/stats/inventory'
    item=await req('POST',base+'/items',{'restaurant_id':rid,'name':'SINOV un','unit':'kg'})
    assert item.status_code==201,item.text
    iid=item.json()['id']
    async def doc(key,kind,qty,cost=None,reverse=None):
        return await req('POST',base+'/documents',{'restaurant_id':rid,'event_key':key,'kind':kind,
            'reverses_id':reverse,'note':'Sinov', 'lines':[{'item_id':iid,'quantity':qty,'unit':'g','unit_cost':cost}]})
    opening=await doc('opening-001','opening','2000','10')
    assert opening.status_code==201,opening.text
    received=await doc('receipt-001','receipt','2000','20')
    assert received.status_code==201,received.text
    balance=(await req('GET',base+f'/items?restaurant_id={rid}')).json()[0]
    assert balance['quantity']=='4.000000' and balance['average_cost']=='15000.000000'
    assert (await doc('receipt-001','receipt','2000','20')).json()['id']==received.json()['id']
    assert (await doc('receipt-001','receipt','3000','20')).status_code==409
    waste=await doc('waste-001','waste','1000')
    assert waste.status_code==201,waste.text
    reversed_doc=await req('POST',base+'/documents',{'restaurant_id':rid,'event_key':'reversal-001','kind':'reversal','reverses_id':waste.json()['id'],'note':'Bekor','lines':[]})
    assert reversed_doc.status_code==201,reversed_doc.text
    balance=(await req('GET',base+f'/items?restaurant_id={rid}')).json()[0]
    assert balance['quantity']=='4.000000' and balance['stock_value']=='60000.000000'
    assert (await doc('negative-001','waste','9000')).status_code==409
    assert (await doc('opening-002','opening','1000','10')).status_code==409
    foreign=(await req('GET',base+f'/items?restaurant_id={rid+1}')).json()
    assert foreign[0]['id']==iid  # admin scope is own restaurant
    assert (await req('POST',base+'/items',{'restaurant_id':rid,'name':'Other','unit':'kg'},role='cashier')).status_code==403
    from datetime import datetime,timedelta,timezone
    from urllib.parse import urlencode
    from sqlalchemy import update
    from app.models.inventory import InventoryDocument
    from app.core.database import AsyncSessionLocal
    now=datetime.now(timezone.utc)
    async with AsyncSessionLocal() as db:
        await db.execute(update(InventoryDocument).where(InventoryDocument.id==opening.json()['id']).values(created_at=now-timedelta(days=2)))
        await db.commit()
    period=urlencode({'restaurant_id':rid,'from_at':(now-timedelta(days=1)).isoformat(),'to_at':(now+timedelta(days=1)).isoformat()})
    movements=(await req('GET','/stats/reports/ingredient-movements?'+period)).json()
    row=movements['rows'][0]
    assert row['opening_quantity']=='2.000000'
    assert row['incoming_quantity']=='3.000000' and row['outgoing_quantity']=='1.000000'
    assert row['closing_quantity']=='4.000000'
    kirim=(await req('GET','/stats/reports/receipts?'+period)).json()
    assert len(kirim['rows'])==1 and kirim['totals']['purchase_amount']=='40000.00'
    ingredients=(await req('GET','/stats/reports/ingredients?'+period)).json()
    assert ingredients['rows'][0]['actual_consumption'] is None

async def test_recipe_is_versioned_and_requires_own_items(env):
    rid,req,_=env
    item=(await req('POST','/stats/inventory/items',{'restaurant_id':rid,'name':'Un','unit':'kg'})).json()
    payload={'restaurant_id':rid,'menu_item_id':rid,'yield_quantity':'1','lines':[{'item_id':item['id'],'quantity':'250','unit':'g'}]}
    first=await req('POST','/stats/inventory/recipes',payload)
    assert first.status_code==201,first.text
    second=await req('POST','/stats/inventory/recipes',payload)
    assert second.status_code==201 and second.json()['id']!=first.json()['id']
    recipes=(await req('GET',f'/stats/inventory/recipes?restaurant_id={rid}')).json()
    assert len(recipes)==2 and recipes[0]['lines'][0]['quantity']=='0.250000'

async def test_checkout_integration_is_atomic_idempotent_and_uses_recipe_version(env,monkeypatch):
    from pathlib import Path
    from app.services.order_payments import OrderPaymentService
    from app.core.database import AsyncSessionLocal
    from app.models import Order, ReceiptArchive
    from app.models.inventory import InventoryItem,InventoryDocument
    from sqlalchemy import select,func
    rid,req,create=env
    # Execute the proposed integration in memory: shared owner file stays unchanged.
    source=Path('backend/app/services/order_payments.py').read_text(encoding='utf-8')
    needle='        waiter_user = order.waiter or current_user\n'
    assert source.count(needle)==1
    source=source.replace(needle,'        from app.services.inventory import InventoryService\n        await InventoryService(db).consume_checkout(order, current_user)\n\n'+needle)
    namespace={}
    exec(compile(source,'inventory-checkout-integration','exec'),namespace)
    monkeypatch.setattr(OrderPaymentService,'checkout_order',namespace['OrderPaymentService'].checkout_order)
    assert (await req('GET','/stats/inventory/status')).json()['checkout_consumption_connected']
    item=(await req('POST','/stats/inventory/items',{'restaurant_id':rid,'name':'SINOV un','unit':'kg'})).json()
    iid=item['id']
    opened=await req('POST','/stats/inventory/documents',{'restaurant_id':rid,'kind':'opening','note':'Sinov',
        'event_key':'integration-open','lines':[{'item_id':iid,'quantity':'2','unit':'kg','unit_cost':'10000'}]})
    assert opened.status_code==201,opened.text
    recipe={'restaurant_id':rid,'menu_item_id':rid,'yield_quantity':'1','lines':[{'item_id':iid,'quantity':'250','unit':'g'}]}
    assert (await req('POST','/stats/inventory/recipes',recipe)).status_code==201
    order=await create()
    path=f'/orders/{order["id"]}/checkout'
    body={'payment_method':'cash','print_receipt':False}
    paid=await req('POST',path,body,key='checkout-stock')
    assert paid.status_code==200,paid.text
    assert (await req('POST',path,body,key='checkout-stock')).status_code==200
    docs=(await req('GET',f'/stats/inventory/documents?restaurant_id={rid}')).json()
    consumption=[d for d in docs if d['kind']=='consumption']
    assert len(consumption)==1 and consumption[0]['lines'][0]['quantity']=='-0.250000'
    first_recipe=consumption[0]['lines'][0]['recipe_version_id']
    assert (await req('POST','/stats/inventory/recipes',{**recipe,'lines':[{'item_id':iid,'quantity':'3','unit':'kg'}]})).status_code==201
    other=await create()
    failed=await req('POST',f'/orders/{other["id"]}/checkout',body,key='stock-insufficient')
    assert failed.status_code==409,failed.text
    async with AsyncSessionLocal() as db:
        assert not (await db.get(Order,other['id'])).is_paid
        assert await db.scalar(select(func.count(ReceiptArchive.id)).where(ReceiptArchive.order_id==other['id']))==0
        assert await db.scalar(select(func.count(InventoryDocument.id)).where(InventoryDocument.order_id==other['id']))==0
        assert str((await db.get(InventoryItem,iid)).quantity)=='1.750000'
    returned=await req('POST','/stats/inventory/documents',{'restaurant_id':rid,'kind':'reversal','note':'Taom qaytarildi',
        'event_key':'return-original','reverses_id':consumption[0]['id'],'lines':[]})
    assert returned.status_code==201,returned.text
    assert returned.json()['lines'][0]['recipe_version_id']==first_recipe
    assert returned.json()['lines'][0]['value']=='2500.000000'
    balance=(await req('GET',f'/stats/inventory/items?restaurant_id={rid}')).json()[0]
    assert balance['quantity']=='2.000000' and balance['stock_value']=='20000.000000'

async def test_zero_opening_count_and_unit_errors(env):
    rid,req,_=env
    iid=(await req('POST','/stats/inventory/items',{'restaurant_id':rid,'name':'Zero','unit':'l'})).json()['id']
    async def doc(key,kind,quantity,unit='l',cost=None):
        return await req('POST','/stats/inventory/documents',{'restaurant_id':rid,'event_key':key,'kind':kind,'note':'Sinov',
            'lines':[{'item_id':iid,'quantity':quantity,'unit':unit,'unit_cost':cost}]})
    assert (await doc('zero-open','opening','0',cost='0')).status_code==201
    assert (await doc('wrong-unit','receipt','1','kg','10')).status_code==400
    assert (await doc('zero-receipt','receipt','1000','ml','2')).status_code==201
    assert (await doc('zero-count','count','0')).status_code==201
    balance=(await req('GET',f'/stats/inventory/items?restaurant_id={rid}')).json()[0]
    assert balance['quantity']=='0.000000' and balance['stock_value']=='0.000000'

async def test_parallel_retries_do_not_duplicate_stock(env):
    import asyncio
    rid,req,_=env
    iid=(await req('POST','/stats/inventory/items',{'restaurant_id':rid,'name':'Parallel','unit':'kg'})).json()['id']
    payload={'restaurant_id':rid,'event_key':'parallel-opening','kind':'opening','note':'Sinov','lines':[{'item_id':iid,'quantity':'1','unit':'kg','unit_cost':'100'}]}
    results=await asyncio.gather(*(req('POST','/stats/inventory/documents',payload) for _ in range(8)))
    assert all(r.status_code==201 for r in results),[r.text for r in results]
    assert len({r.json()['id'] for r in results})==1
    balance=(await req('GET',f'/stats/inventory/items?restaurant_id={rid}')).json()[0]
    assert balance['quantity']=='1.000000' and balance['stock_value']=='100.000000'
    reserved=await req('POST','/stats/inventory/documents',{**payload,'event_key':'checkout:123'})
    assert reserved.status_code==400

async def test_reversing_receipt_never_silently_writes_off_remaining_stock_value(env):
    rid,req,_=env
    iid=(await req('POST','/stats/inventory/items',{'restaurant_id':rid,'name':'Cost reversal','unit':'kg'})).json()['id']
    async def doc(key,kind,qty,cost=None):
        return await req('POST','/stats/inventory/documents',{'restaurant_id':rid,'event_key':key,'kind':kind,'note':'Sinov',
            'lines':[{'item_id':iid,'quantity':qty,'unit':'kg','unit_cost':cost}]})
    assert (await doc('cost-opening','opening','1','100')).status_code==201
    receipt=await doc('free-receipt','receipt','1','0')
    assert receipt.status_code==201
    assert (await doc('cost-waste','waste','1')).status_code==201
    reversal=await req('POST','/stats/inventory/documents',{'restaurant_id':rid,'event_key':'unsafe-reversal','kind':'reversal',
        'note':'Sinov','reverses_id':receipt.json()['id'],'lines':[]})
    assert reversal.status_code==409,reversal.text
    balance=(await req('GET',f'/stats/inventory/items?restaurant_id={rid}')).json()[0]
    assert balance['quantity']=='1.000000' and balance['stock_value']=='50.000000'
    assert (await doc('huge-value','receipt','999999999999','999999999999')).status_code==400
