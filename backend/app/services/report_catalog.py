"""Historical reports from recorded evidence only; all reads share one DB snapshot."""
from collections import defaultdict
from datetime import timezone
from decimal import Decimal, ROUND_HALF_UP
from fastapi import HTTPException
from sqlalchemy import select, func
from sqlalchemy.orm import selectinload
from app.models.order import Order, OrderItem, OrderStatus
from app.models.receipt import ReceiptArchive, ShiftReport
from app.models.audit_log import AuditLog
from app.models.debt import Debt, DebtPaymentRecord
from app.models.deposit import DepositMovement
from app.models.report_snapshot import ReportSnapshot
from app.core.money import decimal, money_sum, CENT
from app.core.payment_reports import ensure_sqlite_snapshot
from app.core.timeutil import to_uz
from app.services.reporting_periods import report_period

CATALOG = [
    ('summary','Umumiy yakun'), ('orders','Buyurtmalar'), ('payments','To‘lovlar'),
    ('days','Kunlar'), ('tables','Stollar'), ('dishes','Taomlar'),
    ('employees','Xodimlar'), ('payment-types','To‘lov turlari'),
    ('order-types','Buyurtma turlari'), ('cancellations','Bekor qilishlar'),
    ('debts','Qarzlar'), ('preorders','Oldindan buyurtmalar'),
    ('preorder-times','Oldindan buyurtma vaqti'), ('services','Xizmatlar'),
    ('ingredients','Ingredientlar'), ('receipts','Kirimlar'),
    ('ingredient-movements','Ingredient harakati'), ('couriers','Kuryerlar'), ('shifts','Smenalar')]
MISSING = {'preorders','preorder-times','couriers'}
MAX_ROWS = 50000


def amount(value):
    if value is None:
        return None
    return str(decimal(value).quantize(CENT,rounding=ROUND_HALF_UP))


def stamp(value):
    if value is None:
        return None
    aware=value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value
    return aware.astimezone(timezone.utc).isoformat()


def scope(user, restaurant_id):
    return restaurant_id if user.role == 'developer' else user.restaurant_id


def sort_rows(rows,sort):
    if sort not in ('name','-name','sales_amount','-sales_amount','quantity','-quantity','orders_count','-orders_count'):
        raise HTTPException(400,'Noma’lum saralash maydoni')
    key=sort.lstrip('-')
    rows.sort(key=lambda row:str(row.get(key) or '') if key=='name' else decimal(row.get(key)),reverse=sort.startswith('-'))
    return rows


class ReportCatalogService:
    def __init__(self, db):
        self.db = db

    async def bounded(self, statement):
        rows = (await self.db.scalars(statement.limit(MAX_ROWS+1))).all()
        if len(rows)>MAX_ROWS:
            raise HTTPException(413, 'Hisobot juda katta. Davrni toraytiring.')
        return rows

    async def build(self, kind, restaurant_id, current_user, from_at, to_at, sort='-sales_amount'):
        if kind not in dict(CATALOG):
            raise HTTPException(404, 'Hisobot turi topilmadi')
        sort_rows([],sort)
        restaurant_id = scope(current_user, restaurant_id)
        start, end = report_period(from_at=from_at, to_at=to_at)
        await ensure_sqlite_snapshot(self.db)
        warnings = set()
        result = {'report_type':kind, 'title':dict(CATALOG)[kind], 'rows':[], 'totals':None,
            'period':{'from_at':from_at,'to_at':to_at,'timezone':'Asia/Tashkent','bounds':'[from_at,to_at)'},
            'calculation_version':'1','sort':sort,'data_status':'complete','warnings':[]}
        if kind in ('ingredients','receipts','ingredient-movements') and current_user.role not in ('admin','developer'):
            raise HTTPException(403,'Ombor tannarxi uchun admin huquqi kerak')
        if kind in MISSING:
            return {**result,'data_status':'not_used','warnings':['Foydalanuvchi qarori bo‘yicha hozir ishlatilmaydi. Kuryer oflayn yuritiladi; oldindan buyurtma talab qilinmagan.']}
        if kind in ('ingredients','receipts','ingredient-movements'):
            from app.services.inventory_reports import inventory_report
            rows,totals,status,notes=await inventory_report(self.db,kind,restaurant_id,start,end)
            return {**result,'rows':sort_rows(rows,sort),'totals':totals,'data_status':status,'warnings':notes}
        if kind == 'cancellations':
            records = await self.bounded(select(AuditLog).where(AuditLog.restaurant_id==restaurant_id,
                AuditLog.created_at>=start,AuditLog.created_at<end,
                AuditLog.action.in_(['delete_kitchen_item','cancel_kitchen_item_qty','order_cancelled','item_removed'])).order_by(AuditLog.id))
            result['rows']=[{'id':r.id,'time':stamp(r.created_at),'name':r.action,'employee':r.user_name,
                'entity_type':r.entity_type,'entity_id':r.entity_id,'details':r.details} for r in records]
            warnings.add('Faqat saqlangan audit hodisalari. Yo‘q miqdor, qaytarish va sabablar taxmin qilinmaydi.')
        elif kind == 'shifts':
            records=await self.bounded(select(ShiftReport).where(ShiftReport.restaurant_id==restaurant_id,
                ShiftReport.created_at>=start,ShiftReport.created_at<end).order_by(ShiftReport.id))
            result['rows']=[{'id':r.id,'name':f'{r.report_type} #{r.shift_number}', 'opened_at':stamp(r.opened_at),
                'closed_at':stamp(r.closed_at),'sales_amount':amount(r.total_sales),'cash_amount':amount(r.total_cash),
                'card_amount':amount(r.total_card),'debt_amount':amount(r.total_debt),'is_closed':r.is_closed,
                'counted_cash':None,'cash_difference':None} for r in records]
            warnings.add('Haqiqiy sanalgan kassa va farq tarixda qayd etilmagan. X/Z nusxalari jamlanib qayta savdo hisoblanmaydi.')
        elif kind == 'debts':
            result['rows']=await self.debts(restaurant_id,start,end,warnings)
        else:
            sold_filters=(Order.restaurant_id==restaurant_id,
                Order.is_paid==True,Order.status!=OrderStatus.CANCELLED,
                Order.closed_at>=start,Order.closed_at<end)
            item_count=await self.db.scalar(select(func.count(OrderItem.id)).join(Order,Order.id==OrderItem.order_id).where(*sold_filters))
            if item_count>MAX_ROWS:
                raise HTTPException(413,'Taomlar soni ko‘p. Davrni toraytiring.')
            orders=await self.bounded(select(Order).where(*sold_filters).options(selectinload(Order.items)).order_by(Order.id))
            archived=await self.bounded(select(ReceiptArchive).join(Order,ReceiptArchive.order_id==Order.id).where(
                ReceiptArchive.restaurant_id==restaurant_id,Order.restaurant_id==restaurant_id,
                Order.closed_at>=start,Order.closed_at<end,ReceiptArchive.receipt_type=='final_bill').order_by(ReceiptArchive.id))
            receipts={r.order_id:r for r in archived}
            if kind in ('orders','employees','tables') and any(o.id not in receipts for o in orders):
                warnings.add('Ayrim buyurtmalarda yakuniy chek snapshoti yo‘q. Tarixiy ism va joy to‘ldirilmadi.')
            missing=await self.db.scalar(select(func.count(Order.id)).where(Order.restaurant_id==restaurant_id,
                Order.is_paid==True,Order.status!=OrderStatus.CANCELLED,Order.closed_at.is_(None)))
            if missing:
                warnings.add(f'Yopilish vaqti yo‘q {missing} ta eski savdo davrga kiritilmadi (butun restoran bo‘yicha).')
            sales=money_sum(o.total for o in orders)
            missing_sales=any(o.total is None for o in orders)
            missing_tenders=any(getattr(o,field) is None for o in orders for field in ('cash_amount','card_amount','click_amount'))
            if missing_sales or missing_tenders:
                warnings.add('Ayrim eski moliyaviy summalar yo‘q. Tegishli jami nol deb ko‘rsatilmaydi.')
            totals={'sales_amount':None if missing_sales else amount(sales),'orders_count':len(orders),
                'average_check':None if missing_sales else amount(decimal(sales)/len(orders)) if orders else '0.00'}
            rows=[]
            if kind in ('summary','payments','payment-types'):
                events=await self.payment_events(restaurant_id,orders,start,end)
                if kind=='payments':
                    rows=events
                    if any(e.get('cashier_name') is None for e in events):
                        warnings.add('Ayrim to‘lovlarda kassirning tarixiy ismi qayd etilmagan.')
                elif kind=='payment-types':
                    grouped=defaultdict(list)
                    for event in events:
                        grouped[event['method']].append(event)
                    rows=[{'name':{'cash':'Naqd','card':'Karta','click':'Click'}[method],'method':method,
                        'event_count':len(values),'received_amount':amount(money_sum(v['received_amount'] for v in values))} for method,values in grouped.items()]
                    for field,label in (('debt_amount','Qarzga yozilgan'),('advance_amount','Avans hisobidan yopilgan')):
                        value=money_sum(getattr(o,field) for o in orders)
                        if value:
                            rows.append({'name':label,'orders_count':sum(bool(getattr(o,field)) for o in orders),
                                'invoiced_amount':amount(value),'received_amount':'0.00'})
                else:
                    rows=[{**totals,'name':'Yakun','received_amount':amount(money_sum(e['received_amount'] for e in events)),
                        'new_debt_amount':amount(money_sum(o.debt_amount for o in orders)),
                        'discount_amount':amount(money_sum(o.discount for o in orders)),
                        'service_amount':amount(money_sum(o.service_fee_amount for o in orders)),
                        'refund_amount':None}]
                    warnings.add('Qarz qaytishi va avans tushumi savdo summasiga qayta qo‘shilmaydi. To‘liq refund tarixi mavjud emas.')
                totals['received_amount']=None if missing_tenders else amount(money_sum(e['received_amount'] for e in events))
                if kind=='summary':
                    rows[0]['received_amount']=totals['received_amount']
            elif kind=='dishes':
                rows=self.dishes(orders,receipts,warnings)
                warnings.add('Taom savdosi satr narxidan; umumiy chegirma va xizmat ulushi taomga taxminiy taqsimlanmagan. Kategoriya snapshoti yo‘q.')
            elif kind=='orders':
                rows=[{'id':o.id,'order_ids':[o.id],'name':o.order_number,'time':stamp(o.closed_at),
                    'created_at':stamp(o.created_at),'employee':receipts[o.id].waiter_name if o.id in receipts else None,
                    'table':receipts[o.id].table_name if o.id in receipts else None,
                    'sales_amount':amount(o.total),'debt_amount':amount(o.debt_amount),'order_type':o.order_type,
                    'items':[{'name':i.name_snapshot,'quantity':i.quantity,'sales_amount':amount(i.total_price)} for i in o.items]} for o in orders]
            elif kind=='services':
                rows=[{'id':o.id,'order_ids':[o.id],'name':'Yetkazish ustamasi' if o.delivery_fee_mode else 'Xizmat ustamasi',
                    'sales_amount':amount(o.service_fee_amount)} for o in orders if o.service_fee_amount]
                warnings.add('Faqat buyurtmada qayd etilgan ustamalar. Alohida xizmat katalogi yuritilmagan.')
            else:
                grouped=defaultdict(list)
                daily_cash=defaultdict(Decimal)
                if kind=='days':
                    from datetime import datetime
                    for event in await self.payment_events(restaurant_id,orders,start,end):
                        day=to_uz(datetime.fromisoformat(event['time'])).date().isoformat()
                        daily_cash[day]+=decimal(event['received_amount'])
                        grouped.setdefault(day,[])
                for order in orders:
                    receipt=receipts.get(order.id)
                    if kind=='days':
                        key=to_uz(order.closed_at).date().isoformat()
                    elif kind=='order-types':
                        key={'takeaway':'С собой','delivery':'Доставка','dine_in':'Zalda','table':'Zalda'}.get(order.order_type,'Noma’lum')
                    elif kind=='employees':
                        key=(order.waiter_id,receipt.waiter_name if receipt else None)
                    else:
                        key=(order.table_id,receipt.table_name if receipt else None,receipt.hall_name if receipt else None)
                    grouped[key].append(order)
                for key,values in grouped.items():
                    name=key[1] if isinstance(key,tuple) else key
                    if name is None:
                        warnings.add('Tarixiy ism/joy snapshoti yo‘q. Joriy ma’lumot bilan to‘ldirilmadi.')
                    group_sales=money_sum(o.total for o in values)
                    group_missing=any(o.total is None for o in values)
                    rows.append({'name':name,'identity':key[0] if isinstance(key,tuple) else key,
                        'orders_count':len(values),'sales_amount':None if group_missing else amount(group_sales),'order_ids':[o.id for o in values],
                        'average_check':None if group_missing else amount(decimal(group_sales)/len(values)) if values else '0.00',
                        **({'received_amount':None if any(getattr(o,f) is None for o in values for f in ('cash_amount','card_amount','click_amount')) else amount(daily_cash[key])} if kind=='days' else {}),
                        'service_share':amount(money_sum(o.waiter_share_amount for o in values)) if kind=='employees' else None})
                if kind=='tables':
                    warnings.add('Tarixiy stol bandlik hodisalari yo‘q; davomiylik buyurtma vaqtlaridan taxmin qilinmadi.')
            result['rows'],result['totals']=rows,totals
        sort_rows(result['rows'],sort)
        result['warnings']=sorted(warnings)
        if warnings:
            result['data_status']='partial'
        return result

    def dishes(self, orders, receipts, warnings):
        groups={}
        for order in orders:
            receipt=receipts.get(order.id)
            recorded=receipt.items_json if receipt and isinstance(receipt.items_json,list) else None
            items=recorded if recorded is not None else [
                {'name':i.name_snapshot,'quantity':i.quantity,'total_price':i.total_price,'unit':None,'weight':i.weight} for i in order.items]
            for item in items:
                if not isinstance(item,dict):
                    warnings.add('Eski chek satri noto‘g‘ri formatda; tashlab ketildi.')
                    continue
                name=item.get('name')
                unit=item.get('unit') if recorded is not None else None
                weighted=item.get('is_weighted')
                # A receipt can carry "kg" as a legacy default even for pieces.
                if weighted is False:
                    unit='dona'
                quantity=decimal(item.get('quantity'))
                if weighted is True:
                    quantity=quantity*decimal(item['weight']) if item.get('weight') is not None else None
                elif weighted is None:
                    quantity=None
                    unit=None
                if not name or not unit or quantity is None:
                    warnings.add('Ayrim satrlarda tarixiy nom/birlik/aniq miqdor yo‘q. Miqdor taxmin qilinmadi.')
                key=(name,unit)
                row=groups.setdefault(key,{'name':name,'unit':unit,'quantity':Decimal(0),'sales_amount':Decimal(0),'order_ids':set(),'incomplete':False,'missing_price':False})
                if item.get('total_price') is None:
                    row['missing_price']=True
                    warnings.add('Eski taom satrining savdo summasi yo‘q; jami taxmin qilinmadi.')
                row['sales_amount']+=decimal(item.get('total_price'))
                row['order_ids'].add(order.id)
                if quantity is None:
                    row['incomplete']=True
                else:
                    row['quantity']+=quantity
        result=[]
        for row in groups.values():
            result.append({'name':row['name'],'unit':row['unit'], 'quantity':None if row['incomplete'] else format(row['quantity'],'f'),
                'sales_amount':None if row['missing_price'] else amount(row['sales_amount']),'order_ids':sorted(row['order_ids']),
                'orders_count':len(row['order_ids']),'cancelled_quantity':None,'returned_amount':None})
        return result

    async def payment_events(self, rid, orders, start, end):
        rows=[]
        checkout_audits=await self.bounded(select(AuditLog).where(AuditLog.restaurant_id==rid,
            AuditLog.action=='order_checkout',AuditLog.created_at>=start,AuditLog.created_at<end).order_by(AuditLog.id))
        cashiers={r.entity_id:r for r in checkout_audits}
        for o in orders:
            for method in ('cash','card','click'):
                value=getattr(o,method+'_amount')
                if value:
                    actor=cashiers.get(str(o.id))
                    rows.append({'id':f'order-{o.id}-{method}','name':o.order_number,'order_ids':[o.id],
                        'cashier_name':actor.user_name if actor else None,'cashier_id':actor.user_id if actor else None,
                        'time':stamp(o.closed_at),'kind':'checkout','method':method,'received_amount':amount(value)})
        debts=await self.bounded(select(DebtPaymentRecord).where(DebtPaymentRecord.restaurant_id==rid,
            DebtPaymentRecord.created_at>=start,DebtPaymentRecord.created_at<end).order_by(DebtPaymentRecord.id))
        for r in debts:
            rows.append({'id':f'debt-{r.id}','name':f'Qarz #{r.debt_id}','time':stamp(r.created_at),
                'kind':'debt_repayment','method':'cash','received_amount':amount(r.amount),'cashier_id':r.user_id,'cashier_name':None})
        deposits=await self.bounded(select(DepositMovement).where(DepositMovement.restaurant_id==rid,
            DepositMovement.created_at>=start,DepositMovement.created_at<end,DepositMovement.cash_amount!=0).order_by(DepositMovement.id))
        for r in deposits:
            rows.append({'id':f'deposit-{r.id}','name':r.kind,'time':stamp(r.created_at),
                'kind':'deposit','method':'cash','received_amount':amount(r.cash_amount),'cashier_id':r.user_id,'cashier_name':None})
        if len(rows)>MAX_ROWS:
            raise HTTPException(413,'To‘lov hodisalari ko‘p. Davrni toraytiring.')
        return rows

    async def debts(self, rid, start, end, warnings):
        debts=await self.bounded(select(Debt).where(Debt.restaurant_id==rid,Debt.created_at<end).order_by(Debt.id))
        payments=await self.bounded(select(DebtPaymentRecord).where(DebtPaymentRecord.restaurant_id==rid).order_by(DebtPaymentRecord.id))
        grouped=defaultdict(list)
        for payment in payments:
            grouped[payment.debt_id].append(payment)
        rows=[]
        for debt in debts:
            records=grouped[debt.id]
            complete=debt.amount is not None and debt.paid_amount is not None and abs(decimal(debt.paid_amount)-sum((decimal(p.amount) for p in records),Decimal(0)))<Decimal('.005')
            created=debt.created_at.replace(tzinfo=None)
            before=sum((decimal(p.amount) for p in records if p.created_at.replace(tzinfo=None)<start),Decimal(0))
            during=sum((decimal(p.amount) for p in records if start<=p.created_at.replace(tzinfo=None)<end),Decimal(0))
            opening=decimal(debt.amount)-before if created<start else Decimal(0)
            new=decimal(debt.amount) if start<=created<end else Decimal(0)
            if not complete:
                warnings.add('Eski qarz qaytarish hodisalari to‘liq emas. Boshlang‘ich/yakuniy qoldiq taxmin qilinmadi.')
            rows.append({'id':debt.id,'name':debt.customer_name,'opening_amount':amount(opening) if complete else None,
                'new_debt_amount':amount(new),'collected_amount':amount(during),
                'closing_amount':amount(opening+new-during) if complete else None})
        return rows

    async def save(self, payload, user):
        rid=scope(user,payload.restaurant_id)
        if payload.supersedes_id:
            parent=await self.db.scalar(select(ReportSnapshot).where(ReportSnapshot.id==payload.supersedes_id,ReportSnapshot.restaurant_id==rid))
            if parent is None:
                raise HTTPException(404,'Oldingi nusxa topilmadi')
            if parent.report_type!=payload.report_type:
                raise HTTPException(409,'Tuzatish bir xil hisobot turi uchun bo‘lishi kerak')
        result=await self.build(payload.report_type,rid,user,payload.from_at,payload.to_at,payload.sort)
        record=ReportSnapshot(restaurant_id=rid,created_by_id=user.id,created_by_name=user.full_name or user.username,
            report_type=payload.report_type,supersedes_id=payload.supersedes_id,
            request_json={**payload.model_dump(),'restaurant_id':rid},result_json=result)
        self.db.add(record)
        await self.db.flush()
        return self.snapshot(record)

    async def order_detail(self, oid, user):
        query=select(Order).where(Order.id==oid).options(selectinload(Order.items))
        if user.role!='developer':
            query=query.where(Order.restaurant_id==user.restaurant_id)
        order=await self.db.scalar(query)
        if order is None:
            raise HTTPException(404,'Buyurtma topilmadi')
        receipt=await self.db.scalar(select(ReceiptArchive).where(ReceiptArchive.order_id==oid,
            ReceiptArchive.restaurant_id==order.restaurant_id,ReceiptArchive.receipt_type=='final_bill').order_by(ReceiptArchive.id.desc()).limit(1))
        return {'id':order.id,'order_number':order.order_number,'total':amount(order.total),
            'debt_amount':amount(order.debt_amount),'closed_at':stamp(order.closed_at),
            'employee':receipt.waiter_name if receipt else None,'table':receipt.table_name if receipt else None,
            'receipt_id':receipt.id if receipt else None,
            'items':receipt.items_json if receipt and isinstance(receipt.items_json,list) else [
                {'name':i.name_snapshot,'quantity':i.quantity,'total_price':amount(i.total_price)} for i in order.items]}

    @staticmethod
    def snapshot(record):
        return {'id':record.id,'report_type':record.report_type,'created_at':stamp(record.created_at),
            'created_by':record.created_by_name,'supersedes_id':record.supersedes_id,
            'calculation_version':record.calculation_version,'result':record.result_json}

    async def reopen(self, sid, user):
        query=select(ReportSnapshot).where(ReportSnapshot.id==sid)
        if user.role!='developer':
            query=query.where(ReportSnapshot.restaurant_id==user.restaurant_id)
        record=await self.db.scalar(query)
        if record is None:
            raise HTTPException(404,'Hisobot nusxasi topilmadi')
        if record.report_type in ('ingredients','receipts','ingredient-movements') and user.role not in ('admin','developer'):
            raise HTTPException(403,'Ombor tannarxi uchun admin huquqi kerak')
        return self.snapshot(record)
