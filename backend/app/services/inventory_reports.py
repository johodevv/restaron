from collections import defaultdict
from decimal import Decimal
from sqlalchemy import select,func
from app.models.inventory import InventoryCheckoutIssue, InventoryDocument, InventoryMovement
from app.services.report_catalog import amount, stamp, MAX_ROWS
from fastapi import HTTPException


async def inventory_report(db,kind,rid,start,end):
    opening=(await db.execute(select(InventoryMovement.item_id,InventoryMovement.item_name,InventoryMovement.unit,
        func.sum(InventoryMovement.quantity).label('quantity'),func.sum(InventoryMovement.value).label('value'))
        .join(InventoryDocument,InventoryMovement.document_id==InventoryDocument.id).where(
        InventoryDocument.restaurant_id==rid,InventoryDocument.created_at<start)
        .group_by(InventoryMovement.item_id,InventoryMovement.item_name,InventoryMovement.unit).limit(5001))).all()
    if len(opening)>5000:
        raise HTTPException(413,'Ombor mahsulotlari juda ko‘p. Hisobotni bo‘lib oling.')
    entries=(await db.execute(select(InventoryMovement,InventoryDocument).join(
        InventoryDocument,InventoryMovement.document_id==InventoryDocument.id).where(
        InventoryDocument.restaurant_id==rid,InventoryDocument.created_at>=start,InventoryDocument.created_at<end)
        .order_by(InventoryDocument.id,InventoryMovement.id).limit(MAX_ROWS+1))).all()
    if len(entries)>MAX_ROWS:
        raise HTTPException(413,'Ombor harakatlari ko‘p. Arxivlash va davrni toraytirish kerak.')
    warnings = []
    if kind != 'receipts':
        skipped = await db.scalar(select(func.count(InventoryCheckoutIssue.id)).where(
            InventoryCheckoutIssue.restaurant_id == rid,
            InventoryCheckoutIssue.created_at >= start, InventoryCheckoutIssue.created_at < end))
        if skipped:
            warnings.append(f'{skipped} ta to‘langan buyurtmada sarf yozilmagan. Ombordagi ogohlantirishlarni ko‘ring.')
    if not entries and not opening:
        return [],None,'partial' if warnings else 'not_recorded',[
            'Ombor uchun hujjatlar kiritilmagan. Qoldiq yoki sarf taxmin qilinmadi.', *warnings]
    groups={}
    rows=[]
    for initial in opening:
        row=groups.setdefault(initial.item_id,{'name':initial.item_name,'unit':initial.unit,
            'opening_quantity':Decimal(0),'incoming_quantity':Decimal(0),'outgoing_quantity':Decimal(0),
            'closing_quantity':Decimal(0),'closing_value':Decimal(0),'recipe_consumption':Decimal(0),'waste_quantity':Decimal(0)})
        row['opening_quantity']+=Decimal(initial.quantity)
        row['closing_quantity']+=Decimal(initial.quantity)
        row['closing_value']+=Decimal(initial.value)
    for movement,document in entries:
        qty=Decimal(movement.quantity)
        value=Decimal(movement.value)
        row=groups.setdefault(movement.item_id,{'name':movement.item_name,'unit':movement.unit,
            'opening_quantity':Decimal(0),'incoming_quantity':Decimal(0),'outgoing_quantity':Decimal(0),
            'closing_quantity':Decimal(0),'closing_value':Decimal(0),'recipe_consumption':Decimal(0),'waste_quantity':Decimal(0)})
        row['closing_quantity']+=qty
        row['closing_value']+=value
        if qty>=0:
            row['incoming_quantity']+=qty
        else:
            row['outgoing_quantity']-=qty
        if document.kind=='consumption':
            row['recipe_consumption']-=qty
        if document.kind=='waste':
            row['waste_quantity']-=qty
        if kind=='receipts' and document.kind=='receipt':
            rows.append({'id':movement.id,'document_id':document.id,'name':movement.item_name,'unit':movement.unit,
                'quantity':str(qty),'purchase_amount':amount(value),'supplier':document.supplier,
                'time':stamp(document.created_at),'employee':document.user_name})
    if kind=='receipts':
        return rows,{'purchase_amount':amount(sum((Decimal(r['purchase_amount']) for r in rows),Decimal(0)))},'complete',[]
    for row in groups.values():
        rows.append({key:str(value) if isinstance(value,Decimal) else value for key,value in row.items()})
    if kind=='ingredients':
        for row in rows:
            row['actual_consumption']=None
        warnings.append('Retsept sarfi hujjatlar bo‘yicha; real oshxona sarfi mustaqil o‘lchanmagan. Qaytarish kirim sifatida alohida harakatda ko‘rinadi.')
    return rows,None,'partial' if warnings else 'complete',warnings
