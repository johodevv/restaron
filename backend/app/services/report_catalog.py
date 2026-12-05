"""Historical reports from recorded evidence only; all reads share one DB snapshot."""
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from decimal import Decimal, ROUND_HALF_UP
from fastapi import HTTPException
from sqlalchemy import select, func
from sqlalchemy.orm import selectinload, load_only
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
    ('days','Kunlar'), ('weekdays','Hafta kunlari'), ('weekday-dishes','Taomlar hafta kunlari bo‘yicha'), ('tables','Stollar'), ('zones','Zonalar'), ('dishes','Taomlar'),
    ('abc-xyz','ABC/XYZ tahlil'), ('categories','Kategoriyalar'),
    ('employees','Xodimlar'), ('payment-types','To‘lov turlari'),
    ('order-types','Buyurtma turlari'), ('cancellations','Bekor qilishlar'), ('discounts','Chegirmalar'),
    ('debts','Qarzlar'), ('preorders','Oldindan buyurtmalar'),
    ('preorder-times','Oldindan buyurtma vaqti'), ('services','Xizmatlar'),
    ('ingredients','Ingredientlar'), ('receipts','Kirimlar'),
    ('ingredient-movements','Ingredient harakati'), ('couriers','Kuryerlar'), ('shifts','Kassa smenalari')]
MISSING = {'preorders','preorder-times','couriers'}
DISH_TOTAL_NOTE = 'Taom savdosi satr narxidan; umumiy chegirma va xizmat ulushi taomga taxminiy taqsimlanmagan.'
MAX_ROWS = 50000
CALCULATION_VERSION = '7'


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


def sales_timeline(orders, start, end):
    span = end - start
    hourly = span <= timedelta(days=1)
    monthly = span > timedelta(days=45)
    def bucket(time):
        local = to_uz(time).replace(minute=0, second=0, microsecond=0)
        if hourly:
            return local
        local = local.replace(hour=0)
        return local.replace(day=1) if monthly else local

    rows = {}
    cursor = bucket(start)
    while cursor < to_uz(end):
        rows[cursor] = {'start': cursor.isoformat(), 'orders_count': 0, 'sales_amount': Decimal(0)}
        if monthly:
            cursor = (cursor + timedelta(days=32)).replace(day=1)
        else:
            cursor += timedelta(hours=1) if hourly else timedelta(days=1)
    for order in orders:
        row = rows[bucket(order.closed_at)]
        row['orders_count'] += 1
        if order.total is None:
            row['sales_amount'] = None
        elif row['sales_amount'] is not None:
            row['sales_amount'] += decimal(order.total)
    for row in rows.values():
        row['sales_amount'] = amount(row['sales_amount'])
    return {'unit': 'hour' if hourly else 'month' if monthly else 'day', 'rows': list(rows.values())}


def payment_method_of(order):
    """AliPos «Способ оплаты»: the one tender used, «mixed» for several, else what the order recorded."""
    paid_by = [m for m in ('cash', 'card', 'click', 'debt') if getattr(order, m + '_amount')]
    return paid_by[0] if len(paid_by) == 1 else 'mixed' if paid_by else (order.payment_method or None)


def recorded_waiter_name(order, receipt):
    # Both sources are historical evidence. Never join today's user name.
    return (receipt.waiter_name if receipt else None) or order.waiter_name_snapshot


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

    async def build(self, kind, restaurant_id, current_user, from_at, to_at, sort='-sales_amount', *, with_overview=False, options=None):
        if kind not in dict(CATALOG):
            raise HTTPException(404, 'Hisobot turi topilmadi')
        sort_rows([],sort)
        from app.services.report_analysis import report_options
        options=report_options(options)
        restaurant_id = scope(current_user, restaurant_id)
        start, end = report_period(from_at=from_at, to_at=to_at)
        await ensure_sqlite_snapshot(self.db)
        warnings = set()
        result = {'report_type':kind, 'title':dict(CATALOG)[kind], 'rows':[], 'totals':None,
            'period':{'from_at':from_at,'to_at':to_at,'timezone':'Asia/Tashkent','bounds':'[from_at,to_at)'},
            'calculation_version':CALCULATION_VERSION,'sort':sort,'data_status':'complete','warnings':[]}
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
            result['rows']=[{'id':r.id,'time':stamp(r.created_at),
                'name':{'delete_kitchen_item':'Oshxonaga yuborilgan taom o‘chirildi','cancel_kitchen_item_qty':'Taom miqdori kamaytirildi',
                        'order_cancelled':'Buyurtma bekor qilindi','item_removed':'Taom olib tashlandi'}[r.action],
                'employee':r.user_name,'dish_name':(r.details or {}).get('dish_name'),
                'cancelled_quantity':(r.details or {}).get('cancelled_qty'),
                'reason':(r.details or {}).get('reason') or (r.details or {}).get('note'),
                'write_off':(r.details or {}).get('write_off'),
                'comment':(r.details or {}).get('comment'),
                'amount':(r.details or {}).get('amount'),
                'order_ids':[int((r.details or {}).get('order_id') or r.entity_id)] if str((r.details or {}).get('order_id') or (r.entity_id if r.entity_type=='order' else '') or '').isdigit() else [],
                'entity_type':r.entity_type,'entity_id':r.entity_id,'details':r.details} for r in records]
            warnings.add('Faqat saqlangan audit hodisalari. Yo‘q miqdor, qaytarish va sabablar taxmin qilinmaydi.')
        elif kind == 'shifts':
            records=await self.bounded(select(ShiftReport).where(ShiftReport.restaurant_id==restaurant_id,
                ShiftReport.created_at>=start,ShiftReport.created_at<end).order_by(ShiftReport.id))
            result['rows']=[{'id':r.id,'name':f'{r.report_type} #{r.shift_number}','shift_number':r.shift_number,'opened_at':stamp(r.opened_at),
                'closed_at':stamp(r.closed_at),'sales_amount':amount(r.total_sales),'cash_amount':amount(r.total_cash),
                'card_amount':amount(r.total_card),'debt_amount':amount(r.total_debt),'is_closed':r.is_closed,
                'counted_cash':amount(r.counted_cash),'cash_difference':amount(r.cash_difference),
                'opening_cash':amount(r.opening_cash),'other_cash_in':amount(r.other_cash_in),
                'other_cash_out':amount(r.other_cash_out),'expected_cash':amount(r.expected_cash),
                'counted_at':stamp(r.counted_at),'counted_by':r.counted_by_name} for r in records]
            if any(r.counted_cash is None for r in records):
                warnings.add('Ayrim smenalarda haqiqiy sanalgan pul kiritilmagan. X/Z nusxalari qayta savdo hisoblanmaydi.')
        elif kind == 'debts':
            result['rows']=await self.debts(restaurant_id,start,end,warnings)
        else:
            sold_filters=(Order.restaurant_id==restaurant_id,
                Order.is_paid==True,Order.status!=OrderStatus.CANCELLED,
                Order.closed_at>=start,Order.closed_at<end)
            item_count=await self.db.scalar(select(func.count(OrderItem.id)).join(Order,Order.id==OrderItem.order_id).where(*sold_filters))
            if item_count>MAX_ROWS:
                raise HTTPException(413,'Taomlar soni ko‘p. Davrni toraytiring.')
            order_query = select(Order).where(*sold_filters).order_by(Order.id)
            if kind == 'summary':
                order_query = order_query.options(load_only(Order.id, Order.closed_at, Order.order_number,
                    Order.total, Order.cash_amount, Order.card_amount, Order.click_amount, Order.debt_amount,
                    Order.discount, Order.service_fee_amount))
            else:
                order_query = order_query.options(selectinload(Order.items))
            orders = await self.bounded(order_query)
            receipts = {}
            if with_overview or kind != 'summary':
                receipt_query = select(ReceiptArchive).join(Order,ReceiptArchive.order_id==Order.id).where(
                    ReceiptArchive.restaurant_id==restaurant_id,Order.restaurant_id==restaurant_id,
                    Order.closed_at>=start,Order.closed_at<end,ReceiptArchive.receipt_type=='final_bill')
                archived = await self.bounded(receipt_query.options(load_only(ReceiptArchive.order_id,
                    ReceiptArchive.waiter_name, ReceiptArchive.hall_name, ReceiptArchive.table_name,
                    ReceiptArchive.items_json)).order_by(ReceiptArchive.id))
                receipts = {r.order_id:r for r in archived}
            if kind in ('orders','employees') and any(not recorded_waiter_name(o, receipts.get(o.id)) for o in orders):
                warnings.add('Ayrim buyurtmalarda xodimning tarixiy ismi qayd etilmagan.')
            if kind in ('orders','tables') and any(o.id not in receipts or not receipts[o.id].table_name for o in orders):
                warnings.add('Ayrim buyurtmalarda tarixiy stol yoki zona qayd etilmagan.')
            missing=await self.db.scalar(select(func.count(Order.id)).where(Order.restaurant_id==restaurant_id,
                Order.is_paid==True,Order.status!=OrderStatus.CANCELLED,Order.closed_at.is_(None)))
            if missing:
                warnings.add(f'Yopilish vaqti yo‘q {missing} ta eski savdo davrga kiritilmadi (butun restoran bo‘yicha).')
            sales=money_sum(o.total for o in orders)
            missing_sales=any(o.total is None for o in orders)
            missing_tenders=any(getattr(o,field) is None for o in orders for field in ('cash_amount','card_amount','click_amount'))
            if missing_sales or missing_tenders:
                warnings.add('Ayrim eski moliyaviy summalar yo‘q. Tegishli jami nol deb ko‘rsatilmaydi.')
            if with_overview:
                fallback_ids = [o.id for o in orders if o.id not in receipts or not isinstance(receipts[o.id].items_json, list)]
                for offset in range(0, len(fallback_ids), 500):
                    query = select(Order).where(Order.id.in_(fallback_ids[offset:offset+500])).options(
                        load_only(Order.id), selectinload(Order.items).load_only(OrderItem.name_snapshot,
                            OrderItem.quantity, OrderItem.total_price, OrderItem.weight, OrderItem.category_name_snapshot))
                    await self.db.scalars(query)
                dish_warnings = warnings.copy()
                dish_rows = self.dishes(orders, receipts, dish_warnings)
                dish_warnings.add(DISH_TOTAL_NOTE)
                result['charts'] = {'top_dishes': sort_rows(dish_rows, '-quantity')[:10],
                    'dish_warnings': sorted(dish_warnings), 'timeline': sales_timeline(orders, start, end)}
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
                        'order_ids':[o.id for o in orders],
                        'new_debt_amount':amount(money_sum(o.debt_amount for o in orders)),
                        'discount_amount':amount(money_sum(o.discount for o in orders)),
                        'service_amount':amount(money_sum(o.service_fee_amount for o in orders)),
                        'refund_amount':None}]
                    warnings.add('Qarz qaytishi va avans tushumi savdo summasiga qayta qo‘shilmaydi. To‘liq refund tarixi mavjud emas.')
                totals['received_amount']=None if missing_tenders else amount(money_sum(e['received_amount'] for e in events))
                if kind=='summary':
                    rows[0]['received_amount']=totals['received_amount']
                    totals.update({key:rows[0][key] for key in ('new_debt_amount','discount_amount','service_amount')})
                    for key,field in (('new_debt_amount','debt_amount'),('discount_amount','discount'),('service_amount','service_fee_amount')):
                        if any(getattr(o,field) is None for o in orders):
                            totals[key]=rows[0][key]=None
                            warnings.add('Ayrim eski ustama, chegirma yoki qarz summasi qayd etilmagan.')
                    for method in ('cash','card','click'):
                        totals[method+'_received']=None if missing_tenders else amount(money_sum(e['received_amount'] for e in events if e['method']==method))
            elif kind=='categories':
                rows=self.categories(orders,receipts,warnings)
                known_total=money_sum(row['sales_amount'] for row in rows)
                for row in rows:
                    row['sales_share']=amount(decimal(row['sales_amount'])/decimal(known_total)*100) if known_total and all(r['sales_amount'] is not None for r in rows) else None
                warnings.add('Kategoriya savdosi taom satrlari summasidan; umumiy chegirma va xizmat alohida hisoblanadi.')
            elif kind=='abc-xyz':
                from app.services.report_final import abc_xyz_rows
                rows=abc_xyz_rows(self,orders,receipts,start,end,warnings,options)
                warnings.add(DISH_TOTAL_NOTE)
                result['settings']={k:options[k] for k in ('categories','variation','abc_a','abc_b','xyz_x','xyz_y')}
                result['settings']['abc_c']=round(100-options['abc_a']-options['abc_b'],2)
            elif kind=='weekday-dishes':
                from app.services.report_analysis import weekday_dish_rows
                rows,interval_totals,meta=weekday_dish_rows(orders,start,end,options,warnings)
                totals.update(interval_totals)
                result.update(meta)
                result['settings']={k:options[k] for k in ('categories','weekday','interval_hours')}
            elif kind=='weekdays':
                from app.services.report_final import weekday_rows
                rows=weekday_rows(orders,start,end)
            elif kind=='dishes':
                from app.services.report_analysis import category_filter
                rows=self.dishes(orders,receipts,warnings,category_filter(options,warnings))
                if options['categories']:
                    result['settings']={'categories':options['categories']}
                warnings.add(DISH_TOTAL_NOTE)
            elif kind=='orders':
                from app.services.report_shifts import load_timeline
                shifts=await load_timeline(self.db,restaurant_id)
                rows=[{'id':o.id,'order_ids':[o.id],'name':o.order_number,'time':stamp(o.closed_at),
                    'created_at':stamp(o.created_at),'closed_at':stamp(o.closed_at),'status':'paid',
                    'shift_number':shifts.number_at(o.closed_at),'payment_method':payment_method_of(o),
                    'guests_count':o.guest_count,'employee':recorded_waiter_name(o,receipts.get(o.id)),
                    'table':receipts[o.id].table_name if o.id in receipts else None,
                    'sales_amount':amount(o.total),'debt_amount':amount(o.debt_amount),'order_type':o.order_type,
                    'discount_amount':amount(o.discount),'service_amount':amount(o.service_fee_amount),
                    'items':[{'name':i.name_snapshot,'quantity':i.quantity,'sales_amount':amount(i.total_price)} for i in o.items]} for o in orders]
                cancelled=await self.cancelled_orders(restaurant_id,start,end,shifts,warnings)
                rows+=cancelled
                totals['cancelled_count']=len(cancelled)
                totals['cancelled_amount']=None if any(r['cancelled_amount'] is None for r in cancelled) else amount(money_sum(r['cancelled_amount'] for r in cancelled))
                totals['debt_count']=sum(bool(o.debt_amount) for o in orders)
                totals['guests_count']=sum(o.guest_count or 0 for o in orders)
            elif kind=='discounts':
                rows=[{'id':o.id,'order_ids':[o.id],'name':o.order_number,'time':stamp(o.closed_at),
                    'employee':recorded_waiter_name(o,receipts.get(o.id)),
                    'discount_amount':amount(o.discount),'sales_amount':amount(o.total)} for o in orders if o.discount]
                totals['discount_amount']=amount(money_sum(o.discount for o in orders)) if all(o.discount is not None for o in orders) else None
            elif kind=='employees':
                from app.core.sales_credit import waiter_names
                rows=self.employees(orders,receipts,warnings,await waiter_names(self.db,restaurant_id))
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
                    else:
                        key=(order.table_id,receipt.table_name if receipt else None,receipt.hall_name if receipt else None) if kind!='zones' else (receipt.hall_name if receipt else None)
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
                        'service_share':None})
                if kind=='tables':
                    warnings.add('Tarixiy stol bandlik hodisalari yo‘q; davomiylik buyurtma vaqtlaridan taxmin qilinmadi.')
            if kind=='weekday-dishes' or (kind in ('dishes','abc-xyz') and options['categories']):
                # Only the chosen dishes: the bills' own totals would count the other categories too.
                kept={k:v for k,v in totals.items() if k not in ('orders_count','sales_amount','average_check')}
                totals={'orders_count':len({i for r in rows for i in r['order_ids']}),**kept}
            if kind in ('categories','dishes','abc-xyz','weekday-dishes'):
                totals['item_sales_amount']=None if any(r['sales_amount'] is None for r in rows) else amount(money_sum(r['sales_amount'] for r in rows))
            result['rows'],result['totals']=rows,totals
        if kind!='weekdays':  # AliPos keeps Monday..Sunday
            sort_rows(result['rows'],sort)
        result['warnings']=sorted(warnings)
        if warnings:
            result['data_status']='partial'
        return result

    async def dashboard(self, rid, user, from_at, to_at, compare_from=None, compare_to=None):
        if bool(compare_from) != bool(compare_to):
            raise HTTPException(422, 'Taqqoslash davrining ikkala chegarasi kerak')
        current=await self.build('summary',rid,user,from_at,to_at,with_overview=True)
        charts=current.pop('charts')
        previous=await self.build('summary',rid,user,compare_from,compare_to) if compare_from else None
        rid=scope(user,rid)
        open_orders=await self.bounded(select(Order).options(load_only(Order.id,Order.total)).where(Order.restaurant_id==rid,Order.is_paid==False,
            Order.status.notin_([OrderStatus.PAID,OrderStatus.CANCELLED]),Order.items.any()).order_by(Order.id))
        return {'current':current,'previous':previous,**charts,'open_accounts':{'orders_count':len(open_orders),
            'amount':None if any(o.total is None for o in open_orders) else amount(money_sum(o.total for o in open_orders)),
            'order_ids':[o.id for o in open_orders]},'updated_at':stamp(datetime.now(timezone.utc))}

    async def count_shift(self, sid, payload, user):
        from datetime import datetime
        from app.core.transactions import lock_rows
        from app.core.audit import log_audit_event
        await lock_rows(self.db,ShiftReport,[sid])
        record=await self.db.scalar(select(ShiftReport).where(ShiftReport.id==sid))
        if record is None:
            raise HTTPException(404,'Smena topilmadi')
        if user.role!='developer' and record.restaurant_id!=user.restaurant_id:
            raise HTTPException(404,'Smena topilmadi')
        if not record.is_closed or record.report_type!='z_report':
            raise HTTPException(409,'Faqat yopilgan Z-smenada sanalgan kassa qayd qilinadi')
        if record.counted_cash is not None:
            raise HTTPException(409,'Bu smena sanog‘i allaqachon qayd qilingan')
        if record.total_cash is None:
            raise HTTPException(409,'Smenaning naqd harakati qayd etilmagan')
        for key,value in payload.model_dump().items():
            setattr(record,key,float(decimal(amount(value))))
        record.expected_cash=float(decimal(record.opening_cash)+decimal(record.total_cash)+decimal(record.other_cash_in)-decimal(record.other_cash_out))
        if record.expected_cash<0:
            raise HTTPException(422,'Chiqim mavjud kassadan katta')
        record.cash_difference=float(decimal(record.counted_cash)-decimal(record.expected_cash))
        record.counted_at=datetime.now(timezone.utc)
        record.counted_by_name=user.full_name or user.username
        audit=await log_audit_event(self.db,record.restaurant_id,'shift_cash_counted',user=user,
            entity_type='shift_report',entity_id=record.id,details={**payload.model_dump(),
            'expected_cash':record.expected_cash,'cash_difference':record.cash_difference})
        if audit is None:
            raise HTTPException(500,'Sanash tarixi saqlanmadi; o‘zgarish bekor qilindi')
        await self.db.commit()
        return {'id':record.id,'counted_cash':amount(record.counted_cash),'expected_cash':amount(record.expected_cash),
                'cash_difference':amount(record.cash_difference),'counted_at':stamp(record.counted_at),'counted_by':record.counted_by_name}

    def employees(self, orders, receipts, warnings, waiters):
        """Each waiter's credited sales: the dishes they added, with the order's fees in proportion."""
        from app.core.sales_credit import credit_order
        groups={}
        for order in orders:
            owner=order.historical_waiter_id or order.waiter_id
            parts=credit_order(owner,[(i.added_by_user_id,i.total_price) for i in order.items],waiters,
                sales=order.total,share=order.waiter_share_amount)
            for waiter,part in parts.items():
                if waiter==owner:
                    name=recorded_waiter_name(order,receipts.get(order.id))
                else:
                    name=next((i.added_by_name for i in order.items if i.added_by_user_id==waiter and i.added_by_name),None) or waiters.get(waiter)
                group=groups.setdefault((waiter,name),{'order_ids':[],'sales':Decimal(0),'share':Decimal(0),'missing':False})
                group['order_ids'].append(order.id)
                group['sales']+=part['sales']
                group['share']+=part['share']
                group['missing']|=order.total is None
        rows=[]
        for (waiter,name),group in groups.items():
            if name is None:
                warnings.add('Tarixiy ism/joy snapshoti yo‘q. Joriy ma’lumot bilan to‘ldirilmadi.')
            count=len(group['order_ids'])
            rows.append({'name':name,'identity':waiter,'orders_count':count,
                'sales_amount':None if group['missing'] else amount(group['sales']),'order_ids':group['order_ids'],
                'average_check':None if group['missing'] else amount(group['sales']/count) if count else '0.00',
                'service_share':amount(group['share'])})
        warnings.add('Har bir ofitsiantga o‘zi qo‘shgan taomlar; xizmat haqi va ulush shu taomlar summasiga mutanosib.')
        return rows

    def categories(self, orders, receipts, warnings):
        groups={}
        for order in orders:
            receipt=receipts.get(order.id)
            items=receipt.items_json if receipt and isinstance(receipt.items_json,list) else [
                {'category_name':item.category_name_snapshot,'total_price':item.total_price} for item in order.items]
            for item in items:
                if not isinstance(item,dict):
                    warnings.add('Eski chek satri noto‘g‘ri formatda; tashlab ketildi.')
                    continue
                name=item.get('category_name')
                if not name:
                    warnings.add('Eski satrlarda kategoriya qayd etilmagan; hozirgi kategoriya bilan almashtirilmadi.')
                row=groups.setdefault(name,{'name':name,'sales_amount':Decimal(0),'missing':False,'orders':set()})
                row['missing'] |= item.get('total_price') is None
                row['sales_amount']+=decimal(item.get('total_price'))
                row['orders'].add(order.id)
        return [{'name':row['name'],'sales_amount':None if row['missing'] else amount(row['sales_amount']),
                 'orders_count':len(row['orders']),'order_ids':sorted(row['orders'])} for row in groups.values()]

    def dishes(self, orders, receipts, warnings, keep=None):
        """Dishes from the final receipts (else the order lines); `keep` narrows the lines (O14: categories)."""
        groups={}
        for order in orders:
            receipt=receipts.get(order.id)
            recorded=receipt.items_json if receipt and isinstance(receipt.items_json,list) else None
            items=recorded if recorded is not None else [
                {'name':i.name_snapshot,'category_name':i.category_name_snapshot,'quantity':i.quantity,
                 'total_price':i.total_price,'unit':None,'weight':i.weight} for i in order.items]
            for item in items:
                if not isinstance(item,dict):
                    warnings.add('Eski chek satri noto‘g‘ri formatda; tashlab ketildi.')
                    continue
                if keep is not None and not keep(item):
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
                row=groups.setdefault(key,{'name':name,'unit':unit,'quantity':Decimal(0),'sales_amount':Decimal(0),'order_ids':set(),'incomplete':False,'missing_price':False,'category':None})
                row['category']=row['category'] or item.get('category_name') or None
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
            result.append({'name':row['name'],'category':row['category'],'unit':row['unit'], 'quantity':None if row['incomplete'] else format(row['quantity'],'f'),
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

    async def cancelled_orders(self, rid, start, end, shifts, warnings):
        """Whole orders cancelled in the period (AliPos «Отменён»), at the time and with the sum the audit recorded.

        A merged-away bill is not a cancellation; a bill emptied dish by dish shows its dishes in «По отменам»."""
        events=await self.bounded(select(AuditLog).where(AuditLog.restaurant_id==rid,AuditLog.action=='order_cancelled',
            AuditLog.created_at>=start,AuditLog.created_at<end).order_by(AuditLog.id))
        latest={}
        for event in events:
            key=str((event.details or {}).get('order_id') or event.entity_id or '')
            if key.isdigit():
                latest[int(key)]=event
        if not latest:
            return []
        found=await self.bounded(select(Order).where(Order.restaurant_id==rid,Order.id.in_(list(latest)),
            Order.status==OrderStatus.CANCELLED,Order.merged_into_order_id.is_(None)).order_by(Order.id))
        rows=[]
        for order in found:
            event=latest[order.id]
            details=event.details or {}
            value=details.get('amount')
            if value is None:
                warnings.add('Ayrim eski bekor qilishlarda summa qayd etilmagan; bekor summasi to‘liq emas.')
            table=details.get('table')
            rows.append({'id':order.id,'order_ids':[order.id],'name':order.order_number,'time':stamp(event.created_at),
                'created_at':stamp(order.created_at),'closed_at':stamp(event.created_at),'status':'cancelled',
                'shift_number':shifts.number_at(event.created_at),'payment_method':None,'guests_count':order.guest_count,
                'employee':order.waiter_name_snapshot,'table':None if table is None else str(table),
                'sales_amount':None,'cancelled_amount':amount(value),'debt_amount':None,'order_type':order.order_type,
                'discount_amount':None,'service_amount':None,'cancelled_by':event.user_name,
                'reason':details.get('reason') or details.get('comment') or details.get('note'),
                'items':[{'name':line.get('dish_name'),'quantity':line.get('quantity'),'sales_amount':amount(line.get('amount'))}
                         for line in details.get('items') or [] if isinstance(line,dict)]})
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
            calculation_version=result['calculation_version'],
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
            'employee':recorded_waiter_name(order,receipt),'table':receipt.table_name if receipt else None,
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
