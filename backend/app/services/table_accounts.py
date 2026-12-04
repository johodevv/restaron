"""Request-scoped tables operations. HTTP dependencies are resolved by the router."""
from app.core.portions import portion
from fastapi import HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func
from sqlalchemy.orm import selectinload
from typing import Optional
from app.core.money import money_sum, percent
from app.core.order_fees import combined_fees, initial_fees, order_fee_amount
from app.core.transactions import lock_rows
from app.core.deposits import record_movement
from app.core.config import settings
from app.models.table import Table, TableStatus
from app.models.user import User
from app.models.order import Order, OrderItem, OrderStatus
from app.models.restaurant import RestaurantSettings
from app.models.receipt import ReceiptArchive
from app.core.receipt_styles import layout_settings
from app.core.printer_service import format_pre_check, printer_options, receipt_title
from app.core.printer_queue import enqueue_print_job, wake_printer_worker
from app.schemas.order import TableBillResponse, BillItemSummary
from app.websockets.manager import manager
from app.core.audit import log_audit_event
from app.core.idempotency import IdempotencyHandler
from app.core.table_merge import MergeAccountsRequest, read_merge, merge_accounts
from app.services.tables_support import (
    get_open_orders,
    open_orders_count,
    table_responses_with_accounts,
)
from app.schemas.table import (
    RemoveBillItemsRequest,
    TableCheckoutRequest,
    TableServiceFeeRequest,
)


class TableAccountService:
    def __init__(self, db: AsyncSession):
        self.db = db

    async def get_table_bill(
        self,
        table_id: int,
        qr_token: Optional[str] = None,
        current_user: Optional[User] = None,
    ):
        """Mijoz, Ofitsiant yoki Admin stol hisobi va chekini ko'radi"""
        db = self.db
        result = await db.execute(
            select(Table)
            .options(selectinload(Table.restaurant))
            .where(Table.id == table_id)
        )
        table = result.scalar_one_or_none()
        if not table:
            raise HTTPException(status_code=404, detail="Stol topilmadi")

        # Xodim bo'lmasa -> ?qr_token= shu stolning qr_token iga teng bo'lishi shart
        if not current_user:
            if not qr_token or qr_token != table.qr_token:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Ushbu stol hisobini ko'rish uchun yaroqli qr_token talab qilinadi",
                )

        # Ushbu stoldagi faol / so'nggi to'lanmagan buyurtmalar (yoki joriy sessiya)
        order_res = await db.execute(
            select(Order)
            .options(
                selectinload(Order.items).selectinload(OrderItem.menu_item),
                selectinload(Order.waiter),
            )
            .where(
                Order.table_id == table.id,
                Order.status != OrderStatus.CANCELLED,
                Order.is_paid == False,
            )
            .order_by(Order.created_at.asc())
        )
        orders = order_res.scalars().all()

        # Agar to'lanmagan faol buyurtma bo'lmasa, so'nggi sessiya buyurtmalarini
        # ko'rsatamiz — LEKIN faqat stol hali bo'shatilmagan bo'lsa.
        #
        # Stol bo'shatilgandan keyin hisob BO'SH bo'lishi kerak. Aks holda
        # "To'landi & Stolni Bo'shatish" bosilgandan keyin ham yopilgan chek
        # ekranda qolib ketadi (va uni qayta-qayta to'lash mumkin bo'lib qoladi).
        session_open = table.status != TableStatus.AVAILABLE
        if not orders and session_open:
            recent_res = await db.execute(
                select(Order)
                .options(
                    selectinload(Order.items).selectinload(OrderItem.menu_item),
                    selectinload(Order.waiter),
                )
                .where(
                    Order.table_id == table.id,
                    Order.status != OrderStatus.CANCELLED,
                )
                .order_by(Order.created_at.desc())
                .limit(1)
            )
            last_order = recent_res.scalars().first()
            if last_order:
                orders = [last_order]

        # Itemlarni guruhlash
        items_map = {}
        subtotal = 0.0
        order_numbers = []
        waiter_names = set()
        earliest_time = None
        is_all_paid = len(orders) > 0 and all(o.is_paid for o in orders)
        # "Faol hisob" = kamida bitta to'lanmagan buyurtma. To'langan buyurtma
        # faqat ko'rish (arxiv) uchun qaytariladi, u stolni band qilmaydi.
        has_open_bill = any(not o.is_paid for o in orders)

        for o in orders:
            order_numbers.append(o.order_number)
            if o.waiter:
                waiter_names.add(o.waiter.full_name or o.waiter.username)
            if not earliest_time or (o.created_at and o.created_at < earliest_time):
                earliest_time = o.created_at

            for item in o.items:
                m_id = item.menu_item_id
                name = item.name_snapshot or (item.menu_item.name if item.menu_item else f"Taom #{m_id}")
                size = (item.portion_size or "").strip() or None
                wt = item.weight if (item.weight and item.weight > 0) else None
                unit = (getattr(item.menu_item, "unit", None) or "dona") if item.menu_item else "dona"
                weighed = bool(getattr(item.menu_item, "is_weighted", False)) if item.menu_item else False
                # Hajmi har xil bo'lgan taomlar (1 L va 1.5 L kola) alohida
                # qatorda turadi. Tortiladigan taom esa HECH QACHON
                # birlashtirilmaydi — har bir baliqning o'z og'irligi bor va
                # kassir uni alohida tuzata olishi kerak.
                takeaway = bool(item.is_takeaway)
                guest = item.guest_number or 1
                key = ("w", item.id) if weighed else (m_id, name, size, wt, takeaway, guest)
                if key not in items_map:
                    items_map[key] = {
                        "menu_item_id": m_id,
                        "name": name,
                        "portion_size": size,
                        "is_takeaway": takeaway,
                        "guest_number": guest,
                        "weight": wt,
                        "manual_price": item.manual_price,
                        "unit": unit,
                        "is_weighted": weighed,
                        "order_id": o.id,
                        "order_item_id": item.id,
                        # Bir xil taom bir nechta qatorda bo'lishi mumkin
                        # (2 marta alohida buyurtma qilingan). Mijoz taomni
                        # qaytarsa qaysi qatordan olib tashlashni bilish uchun
                        # HAMMA qator raqamlari saqlanadi.
                        "order_item_ids": [],
                        "quantity": 0,
                        "unit_price": item.unit_price,
                        "total_price": 0.0,
                        "special_notes": [],
                    }
                items_map[key]["order_item_ids"].append(item.id)
                items_map[key]["quantity"] = portion(items_map[key]["quantity"] + item.quantity)
                items_map[key]["total_price"] += item.total_price
                if item.special_note:
                    items_map[key]["special_notes"].append(item.special_note)
                subtotal += item.total_price

        fallback = 12.0
        if not orders or any(o.service_fee_percent is None for o in orders):
            settings = await db.scalar(select(RestaurantSettings).where(RestaurantSettings.restaurant_id == table.restaurant_id))
            fallback, _ = initial_fees("dine_in", settings)
        service_fee_percent, service_fee_amount, mixed_rates = combined_fees(orders, fallback)
        discount = money_sum(o.discount for o in orders)
        grand_total = money_sum([subtotal, service_fee_amount, -discount])
        advance = (table.deposit_amount or 0) if has_open_bill else sum(o.advance_amount or 0 for o in orders)

        restaurant = table.restaurant
        restaurant_name = restaurant.name if restaurant else "Dunyo Choyxonasi"
        restaurant_phone = restaurant.phone if restaurant else "+998884593400"
        restaurant_address = restaurant.address if restaurant else "Xorazm viloyati, Xiva tumani"

        items_list = [BillItemSummary(**v) for v in items_map.values()]
        # Mehmon (xodimsiz) ko'rinishidan ichki id lar olib tashlansin
        if not current_user:
            for it in items_list:
                it.order_id = None
                it.order_item_id = None
                it.order_item_ids = []

        waiter_display = ", ".join(waiter_names) if waiter_names else None

        return TableBillResponse(
            table_id=table.id,
            table_number=table.number,
            room=table.room,
            restaurant_name=restaurant_name,
            restaurant_phone=restaurant_phone,
            restaurant_address=restaurant_address,
            status=table.status.value if hasattr(table.status, "value") else str(table.status),
            waiter_name=waiter_display,
            orders_count=len(orders),
            order_numbers=order_numbers,
            items=items_list,
            subtotal=subtotal,
            mixed_service_fees=mixed_rates,
            service_fee_percent=service_fee_percent,
            service_fee_amount=service_fee_amount,
            discount=discount,
            grand_total=grand_total,
            advance_amount=advance,
            amount_due=max(0, grand_total - advance),
            has_active_orders=has_open_bill,
            is_paid=is_all_paid,
            created_at=earliest_time or table.created_at,
        )

    async def checkout_table(
        self,
        table_id: int,
        payload: Optional[TableCheckoutRequest] = None,
        current_user: User = None,
    ):
        db = self.db
        from app.services.order_payments import OrderPaymentService
        from app.schemas.order import OrderCheckoutRequest
        from app.core.idempotency import IdempotencyHandler
        await lock_rows(db, Table, [table_id])
        table = await db.scalar(select(Table).where(Table.id == table_id))
        if not table:
            raise HTTPException(404, 'Stol topilmadi')
        active_orders = await get_open_orders(db, table_id)
        if not active_orders:
            raise HTTPException(409, "Stolda yopiladigan ochiq hisob yo'q")
        if len(active_orders) != 1:
            raise HTTPException(409, "Stolda bir nechta buyurtma bor; har birini alohida yoping")
        method = (payload.payment_method if payload else 'cash') or 'cash'
        await OrderPaymentService(db).checkout_order(active_orders[0].id, OrderCheckoutRequest(payment_method=method),
                             current_user, IdempotencyHandler(None, '', db))
        await db.refresh(table)
        return (await table_responses_with_accounts(db, [table]))[0]

    async def remove_bill_items(
        self,
        table_id: int,
        payload: RemoveBillItemsRequest,
        current_user: User = None,
    ):
        """Mijoz taomni qaytarib bersa — uni hisobdan olib tashlash.

        `quantity` berilmasa qator butunlay o'chiriladi. Berilsa shuncha
        dona olib tashlanadi (masalan 3 somsadan 1 tasi qaytarildi).

        Bir xil taom bir nechta buyurtma qatorida bo'lishi mumkin, shuning
        uchun `order_item_ids` ro'yxati yuboriladi va kerakli soni
        oxirgisidan boshlab ayriladi.
        """
        db = self.db
        await lock_rows(db, Table, [table_id])
        res = await db.execute(select(Table).where(Table.id == table_id))
        table = res.scalar_one_or_none()
        if not table:
            raise HTTPException(status_code=404, detail="Stol topilmadi")

        items_res = await db.execute(
            select(OrderItem)
            .options(selectinload(OrderItem.menu_item))
            .join(Order, Order.id == OrderItem.order_id)
            .where(
                OrderItem.id.in_(payload.order_item_ids),
                Order.table_id == table_id,
                Order.is_paid == False,
            )
            .order_by(OrderItem.id.desc())
        )
        items = items_res.scalars().all()
        if not items:
            raise HTTPException(
                status_code=404,
                detail="Taom topilmadi — hisob allaqachon yopilgan bo'lishi mumkin.",
            )

        from app.core.precheck import ensure_not_prechecked
        locked = (await db.execute(select(Order).where(Order.id.in_({i.order_id for i in items}),
                                                       Order.precheck_locked.is_(True)))).scalars().all()
        ensure_not_prechecked(*locked)

        available = portion(sum((i.quantity or 0) for i in items))
        to_remove = payload.quantity if payload.quantity is not None else available
        if to_remove > available:
            raise HTTPException(
                status_code=400,
                detail=f"Hisobda bu taomdan {available} ta bor — {to_remove} tasini olib bo'lmaydi.",
            )

        from app.services.kitchen_dispatch import KitchenDispatchService
        from app.services.orders_support import load_order_full
        from app.core.kitchen_permissions import kitchen_sent_quantity
        removed_name = items[0].name_snapshot or (items[0].menu_item.name if items[0].menu_item else "Taom")
        removed = 0
        touched_orders = set()

        for it in items:
            if removed >= to_remove:
                break
            touched_orders.add(it.order_id)
            qty = it.quantity or 0
            take = min(qty, portion(to_remove - removed))
            removed = portion(removed + take)
            sent_before = kitchen_sent_quantity(it)
            cancelled_qty = max(0, portion(sent_before - (qty - take)))
            if cancelled_qty:
                KitchenDispatchService.reduce_dispatched_quantity(it, cancelled_qty)
                await log_audit_event(db=db, restaurant_id=table.restaurant_id, action='remove_kitchen_bill_item',
                    user=current_user, entity_type='order_item', entity_id=it.id,
                    details={'order_id':it.order_id,'cancelled_qty':cancelled_qty,'name':it.name_snapshot})
            if take >= qty:
                full_order = await load_order_full(db, it.order_id)
                full_order.items = [row for row in full_order.items if row.id != it.id]
                await db.delete(it)
            else:
                it.quantity = portion(qty - take)
                it.prepared_quantity = min(it.prepared_quantity or 0, it.quantity)
                # Oshxonaga yuborilgan son ham kamayishi kerak, aks holda
                # qolgan qism keyin "yangi" bo'lib begunokdan qayta chiqadi.
                it.sent_quantity = min(sent_before, it.quantity)
                mi = it.menu_item
                if it.manual_price is not None:
                    # Qo'lda yozilgan summa — bu aniq shu baliqning puli,
                    # soniga bog'liq emas, o'zgarmaydi.
                    it.total_price = round(float(it.manual_price), 2)
                elif mi and getattr(mi, "is_weighted", False) and it.weight:
                    it.total_price = round(
                        (it.unit_price or 0.0) * float(it.weight) * it.quantity, 2)
                else:
                    it.total_price = round((it.unit_price or 0.0) * it.quantity, 2)

        await db.flush()

        # Tegilgan buyurtmalarning summalarini qayta hisoblaymiz
        ord_res = await db.execute(
            select(Order).options(selectinload(Order.items)).where(Order.id.in_(touched_orders)).execution_options(populate_existing=True)
        )
        orders = ord_res.scalars().all()
        set_res = await db.execute(
            select(RestaurantSettings).where(RestaurantSettings.restaurant_id == table.restaurant_id)
        )
        rsettings = set_res.scalar_one_or_none()
        _cfg = getattr(rsettings, "service_fee_percent", None)
        cfg_fee = 12.0 if _cfg is None else float(_cfg)

        for o in orders:
            subtotal = sum((i.total_price or 0.0) for i in o.items)
            pct = o.service_fee_percent if o.service_fee_percent is not None else cfg_fee
            o.subtotal = round(subtotal, 2)
            o.service_fee_percent = pct
            o.service_fee_amount = order_fee_amount(o, subtotal, pct)
            o.total = round(max(0.0, subtotal + o.service_fee_amount - (o.discount or 0.0)), 2)
            if not o.items:
                o.status = OrderStatus.CANCELLED

        remaining = await db.scalar(select(func.count(Order.id)).where(Order.table_id == table_id,
            Order.is_paid == False, Order.status.notin_([OrderStatus.PAID, OrderStatus.CANCELLED])))
        if not remaining:
            table.status = TableStatus.RESERVED if table.deposit_amount else TableStatus.AVAILABLE
            table.is_occupied = False

        await db.flush()
        await db.commit()
        wake_printer_worker()

        await manager.broadcast_to_restaurant(table.restaurant_id, {
            "type": "order_updated",
            "table_id": table_id,
            "table_number": table.number,
            "removed_item": removed_name,
            "removed_quantity": removed,
        })

        return {
            "success": True,
            "removed_name": removed_name,
            "removed_quantity": removed,
            "message": f"{removed_name} — {removed} ta hisobdan olib tashlandi.",
        }

    async def set_table_service_fee(
        self,
        table_id: int,
        payload: TableServiceFeeRequest,
        current_user: User = None,
    ):
        """Shu stolning OCHIQ hisobiga boshqa xizmat haqi foizini qo'yish.

        Har stol uchun har xil foiz kerak bo'ladi (masalan VIP xonaga 15%,
        ko'chaga 0%). Sukut bo'yicha sozlamalardagi foiz (12%) ishlatiladi —
        kassir hech narsa qilmasa shu qoladi. O'zgartirsa esa shu stolning
        hisobida ham, chekda ham aynan shu foiz chiqadi.

        Restoranning umumiy sozlamasiga TEGILMAYDI: boshqa stollar
        avvalgidek ishlayveradi.
        """
        db = self.db
        await lock_rows(db, Table, [table_id])
        res = await db.execute(select(Table).where(Table.id == table_id))
        table = res.scalar_one_or_none()
        if not table:
            raise HTTPException(status_code=404, detail="Stol topilmadi")

        current_role = current_user.role.value if hasattr(current_user.role, "value") else str(current_user.role)
        if current_role != "developer" and current_user.restaurant_id and table.restaurant_id != current_user.restaurant_id:
            raise HTTPException(status_code=403, detail="Bu stol sizning restoraningizga tegishli emas")

        orders_res = await db.execute(
            select(Order)
            .options(selectinload(Order.items))
            .where(
                Order.table_id == table_id,
                Order.is_paid == False,
                Order.status.notin_([OrderStatus.CANCELLED, OrderStatus.PAID]),
            )
        )
        orders = orders_res.scalars().all()
        if not orders:
            raise HTTPException(
                status_code=400,
                detail=f"Stol #{table.number} da ochiq hisob yo'q — foizni o'zgartirib bo'lmaydi.",
            )

        if any(o.order_type in ("takeaway", "delivery") for o in orders):
            raise HTTPException(409, "Bu hisobda stol tarifidan boshqa buyurtma bor")
        from app.core.precheck import ensure_not_prechecked
        ensure_not_prechecked(*orders)
        old_percent = orders[0].service_fee_percent if orders else None
        pct = round(float(payload.percent), 2)
        for o in orders:
            subtotal = sum((i.total_price or 0.0) for i in o.items)
            o.service_fee_percent = pct
            o.subtotal = round(subtotal, 2)
            o.service_fee_amount = percent(o.subtotal, pct)
            o.total = money_sum([o.subtotal, o.service_fee_amount, -(o.discount or 0)])

        await db.flush()

        await log_audit_event(
            db=db,
            restaurant_id=table.restaurant_id,
            action="service_fee_changed",
            user=current_user,
            entity_type="table",
            entity_id=table.id,
            details={
                "table_number": table.number,
                "old_percent": old_percent,
                "new_percent": pct,
                "orders_count": len(orders),
            },
        )

        await db.commit()

        total = round(sum((o.total or 0.0) for o in orders), 2)
        await manager.broadcast_to_restaurant(table.restaurant_id, {
            "type": "order_updated",
            "table_id": table_id,
            "table_number": table.number,
            "service_fee_percent": pct,
            "total": total,
        })

        return {
            "success": True,
            "table_id": table_id,
            "service_fee_percent": pct,
            "orders_updated": len(orders),
            "total": total,
        }

    async def print_table_bill(self, table_id: int, current_user: User=None):
        """Admin yoki ofitsiant stol hisob chekini (1-Printer: Mijoz cheki) to'g'ridan-to'g'ri chop etadi"""
        db = self.db
        result = await db.execute(
            select(Table)
            .options(selectinload(Table.restaurant))
            .where(Table.id == table_id)
        )
        table = result.scalar_one_or_none()
        if not table:
            raise HTTPException(status_code=404, detail="Stol topilmadi")

        # Sozlamalarni olish
        s_res = await db.execute(
            select(RestaurantSettings).where(RestaurantSettings.restaurant_id == table.restaurant_id)
        )
        settings = s_res.scalar_one_or_none()
        cust_printer = (getattr(settings, "printer_customer_name", None) or "").strip()
        if not cust_printer:
            raise HTTPException(
                status_code=400,
                detail="Printer sozlanmagan: Mijoz kassa cheki (printer_customer_name)",
            )
        paper_width = getattr(settings, "printer_paper_width", 80) or 80
        popts = printer_options(settings)
        cp = popts["codepage"]
        fsize = popts["font_size"]

        # Buyurtmalarni olish
        orders_res = await db.execute(
            select(Order)
            .options(
                selectinload(Order.items).selectinload(OrderItem.menu_item),
                selectinload(Order.waiter),
            )
            .where(
                Order.table_id == table.id,
                Order.status != OrderStatus.CANCELLED,
            )
            .order_by(Order.created_at.desc())
        )
        orders = orders_res.scalars().all()
        if not orders:
            raise HTTPException(status_code=400, detail="Ushbu stolda hali buyurtma yo'q")

        # Tortiladigan taom tortilmagan bo'lsa chek chiqarilmaydi — aks holda
        # chekda "1 kg" yozilib, aslida 1.35 kg berilgan bo'lib chiqadi.
        not_weighed = []
        for o in orders:
            if o.is_paid:
                continue
            for it in o.items:
                mi = it.menu_item
                priced = (it.manual_price is not None and it.manual_price >= 0) or \
                         bool(it.weight and it.weight > 0)
                if mi and getattr(mi, "is_weighted", False) and not priced:
                    not_weighed.append(mi.name)
        if not_weighed:
            raise HTTPException(
                status_code=400,
                detail="Chek chiqarib bo'lmaydi: " + ", ".join(sorted(set(not_weighed))) +
                       " narxi kiritilmagan. Ofitsiant panelida summasini yozing.",
            )

        active_orders = [o for o in orders if not o.is_paid]
        if active_orders:
            target_orders = active_orders
        elif table.status != TableStatus.AVAILABLE:
            # Stol hali band — to'langan chekning nusxasini chiqarishga ruxsat
            target_orders = [orders[0]]
        else:
            # Stol bo'shatilgan: yopilgan chekni qayta chiqarish kassada
            # chalkashlik va ikki marta to'lovga olib keladi.
            raise HTTPException(
                status_code=400,
                detail=f"Stol #{table.number} da ochiq hisob yo'q — stol allaqachon "
                       f"bo'shatilgan. Eski cheklarni 'Cheklar arxivi' bo'limidan ko'rish mumkin.",
            )

        items_for_receipt = []
        subtotal = 0.0
        waiter_names = set()
        order_nums = []

        for ord in target_orders:
            order_nums.append(ord.order_number)
            if ord.waiter:
                waiter_names.add(ord.waiter.full_name or ord.waiter.username)
            for it in ord.items:
                dish_name = it.name_snapshot or (it.menu_item.name if it.menu_item else "Таом")
                items_for_receipt.append({
                    "name": dish_name,
                    "category_name": it.category_name_snapshot,
                    "quantity": it.quantity,
                    "unit_price": it.unit_price,
                    "total_price": it.total_price,
                    "size": it.portion_size,
                    "takeaway": bool(it.is_takeaway),
                    "weight": it.weight,
                    "manual_price": it.manual_price,
                    "unit": (getattr(it.menu_item, "unit", None) or "kg") if it.menu_item else "kg",
                    "is_weighted": bool(getattr(it.menu_item, "is_weighted", False)) if it.menu_item else False,
                })
                subtotal += it.total_price

        fallback, _ = initial_fees("dine_in", settings)
        fee_pct, fee_amount, _ = combined_fees(target_orders, fallback)
        discount = money_sum(o.discount for o in target_orders)
        grand_total = money_sum([subtotal, fee_amount, -discount])
        advance = (table.deposit_amount or 0) if active_orders else money_sum(o.advance_amount for o in target_orders)
        rest_name = receipt_title(settings, table.restaurant)
        table_disp = f"{table.room or 'Zal'} N#{table.number}".strip()
        waiter_disp = ", ".join(waiter_names) if waiter_names else (current_user.full_name or current_user.username)

        bill_text = format_pre_check(
            layout=layout_settings(settings, 'customer'),
            restaurant_name=rest_name,
            # Chek sozlamasida bo'sh bo'lsa — restoran ma'lumotidan olamiz.
            address=(getattr(settings, "receipt_address", None) if settings else None)
                    or (table.restaurant.address if table.restaurant else None),
            phone=(getattr(settings, "receipt_phone", None) if settings else None)
                  or (table.restaurant.phone if table.restaurant else None),
            table_name=table_disp,
            waiter_name=waiter_disp,
            order_number=", ".join(order_nums),
            items=items_for_receipt,
            subtotal=subtotal,
            service_fee_percent=fee_pct,
            service_fee_amount=fee_amount,
            discount=discount,
            advance_amount=advance,
            total=grand_total,
            receipt_note=target_orders[0].receipt_note if target_orders else None,
            footer_text=settings.receipt_footer if settings else "Ташрифингиз учун раҳмат! Яна келинг!",
            wifi_pass=settings.receipt_wifi_pass if settings else None,
            paper_width=paper_width,
            font_size=fsize,
            char_spacing=popts["char_spacing"],
        )

        archive = ReceiptArchive(
            restaurant_id=table.restaurant_id,
            order_id=target_orders[0].id if target_orders else None,
            receipt_number=f"BILL-{table.number}-{order_nums[0] if order_nums else '0'}",
            receipt_type="pre_check",
            hall_name=table.room,
            table_name=table_disp,
            waiter_name=waiter_disp,
            subtotal=subtotal,
            service_fee_percent=fee_pct,
            service_fee_amount=fee_amount,
            total_amount=grand_total,
            advance_amount=advance,
            payment_method="pre_check",
            items_json=items_for_receipt,
            raw_text=bill_text,
            print_document=getattr(bill_text, 'print_document', None),
        )
        db.add(archive)

        target_order_id = target_orders[0].id if target_orders else None
        from app.core.precheck import mark_prechecked
        for o in active_orders:
            mark_prechecked(o, settings)  # AliPos «Пречек»: stol hisobi qulflanadi
        job = await enqueue_print_job(
            db,
            restaurant_id=table.restaurant_id,
            order_id=target_order_id,
            ticket_type="bill",
            printer_name=cust_printer,
            raw_text=bill_text,
            options=popts,
        )
        changed = [{"type": "precheck_changed", "order_id": o.id, "table_id": table.id,
                    "precheck_locked": bool(o.precheck_locked),
                    "precheck_at": o.precheck_at.isoformat() if o.precheck_at else None} for o in active_orders]
        restaurant_id = table.restaurant_id
        await db.commit()
        wake_printer_worker()
        from app.websockets.manager import manager as ws_manager
        for message in changed:
            await ws_manager.broadcast_to_restaurant(restaurant_id, message)

        return {
            "success": True,
            "job_id": job.id,
            "status": "queued",
            "printed": False,
            "queued": True,
            "printer_name": cust_printer,
            "message": f"Chek {cust_printer} printeri navbatiga qo'shildi",
            "raw_text": bill_text,
            "print_document": getattr(bill_text, 'print_document', None),
            "total": grand_total,
        }

    async def preview_table_merge(self, from_table_id: int, to_table_id: int, user: User=None):
        db = self.db
        return (await read_merge(db, from_table_id, to_table_id, user))[-1]

    async def merge_table_accounts(
        self,
        from_table_id: int,
        to_table_id: int,
        payload: MergeAccountsRequest,
        user: User = None,
        idempotency: IdempotencyHandler = None,
    ):
        db = self.db
        return await merge_accounts(db, from_table_id, to_table_id, payload, user, idempotency)

    async def transfer_table(self, from_table_id: int, to_table_id: int, current_user: User=None,
                             payload=None, idempotency: IdempotencyHandler=None):
        """Buyurtmalarni boshqa stolga ko'chirish va stollar holatini sinxronlash"""
        db = self.db
        if idempotency is not None:
            cached = await idempotency.get_cached_response(current_user.id)
            if cached is not None:
                return cached
        initial_orders = await get_open_orders(db, from_table_id)
        initial_ids = [order.id for order in initial_orders]
        await lock_rows(db, Order, initial_ids)
        await lock_rows(db, Table, [from_table_id, to_table_id])
        if from_table_id == to_table_id:
            raise HTTPException(
                status_code=400,
                detail="Boshlang'ich va maqsad stol bir xil bo'lishi mumkin emas",
            )

        from_res = await db.execute(select(Table).where(Table.id == from_table_id))
        from_table = from_res.scalar_one_or_none()
        to_res = await db.execute(select(Table).where(Table.id == to_table_id))
        to_table = to_res.scalar_one_or_none()

        if not from_table or not to_table:
            raise HTTPException(status_code=404, detail="Stol topilmadi")

        if from_table.restaurant_id != to_table.restaurant_id:
            raise HTTPException(403, "Boshqa restoranga ko'chirib bo'lmaydi")
        if not from_table.is_active or not to_table.is_active or to_table.status == TableStatus.MAINTENANCE:
            raise HTTPException(409, "Faol bo'lmagan yoki ta'mirdagi stolga ko'chirib bo'lmaydi")
        if to_table.deposit_amount or to_table.status == TableStatus.RESERVED:
            raise HTTPException(409, "Maqsad stol bron qilingan; bo'sh stol tanlang")
        to_open_count = await open_orders_count(db, to_table_id)
        if to_open_count > 0:
            raise HTTPException(
                status_code=409,
                detail=f"Maqsad stol #{to_table.number} da ochiq buyurtmalar mavjud. Bo'sh stolni tanlang",
            )
        if to_table.status == TableStatus.OCCUPIED:
            raise HTTPException(409, "Maqsad stolda mijoz bor; boshqa bo'sh stol tanlang")

        active_orders = await get_open_orders(db, from_table_id)
        if not active_orders:
            raise HTTPException(
                status_code=409,
                detail=f"Stol #{from_table.number} da ko'chiriladigan ochiq buyurtma topilmadi",
            )
        if len(active_orders) != 1:
            raise HTTPException(409, "Stolda bir nechta buyurtma bor; har birini «Boshqa stolga» bilan alohida ko'chiring")
        order = active_orders[0]
        await db.refresh(order)
        if [order.id] != initial_ids or (payload is not None and payload.source_order_id is not None and
                (order.id, order.version) != (payload.source_order_id, payload.source_version)):
            raise HTTPException(409, 'Ko‘chiriladigan hisob o‘zgargan. Stollarni yangilab qayta tekshiring')

        from app.core.table_assignment import owner_id, open_accounts
        source_waiter_id = owner_id(from_table, (await open_accounts(db, [from_table_id]))[from_table_id])
        for ord in active_orders:
            ord.table_id = to_table.id
            ord.hall_name = to_table.room or f"Zal #{to_table.number}"
            ord.version = (ord.version or 0) + 1

        # Eski stolni bo'shatamiz, yangi stolni band qilamiz
        from_table.status = TableStatus.AVAILABLE
        from_table.is_unlocked = False
        from_table.current_pin = None

        to_table.status = TableStatus.OCCUPIED
        if active_orders:
            to_table.assigned_waiter_id = source_waiter_id
            to_table.assigned_order_id = active_orders[0].id
            to_table.assignment_expires_at = None

        # Zakalat bo'lsa yangi stolga o'tkazish
        if (from_table.deposit_amount or 0.0) > 0:
            amount = from_table.deposit_amount
            await record_movement(db, from_table, current_user, -amount, 'transfer_out')
            await record_movement(db, to_table, current_user, amount, 'transfer_in')
            to_table.deposit_amount = (to_table.deposit_amount or 0.0) + (from_table.deposit_amount or 0.0)
            to_table.reserved_by_name = to_table.reserved_by_name or from_table.reserved_by_name
            to_table.reserved_by_phone = to_table.reserved_by_phone or from_table.reserved_by_phone
            to_table.reserved_time = to_table.reserved_time or from_table.reserved_time
            to_table.reservation_note = to_table.reservation_note or from_table.reservation_note

        from_table.reserved_by_name = None
        from_table.reserved_by_phone = None
        from_table.reserved_time = None
        from_table.reserved_guests = None
        from_table.deposit_amount = 0.0
        from_table.reservation_note = None

        audit = await log_audit_event(
            db=db,
            restaurant_id=from_table.restaurant_id,
            action="table_transfer",
            user=current_user,
            entity_type="table",
            entity_id=from_table.id,
            details={
                "from_table_id": from_table.id,
                "from_table_number": from_table.number,
                "to_table_id": to_table.id,
                "to_table_number": to_table.number,
                "transferred_orders_count": len(active_orders),
                "order_numbers": [o.order_number for o in active_orders],
            },
        )
        if audit is None:
            raise HTTPException(500, 'Ko‘chirish tarixi saqlanmadi; hisob o‘zgartirilmadi')

        await db.flush()
        response = {
            "success": True,
            "message": f"Buyurtmalar Stol #{from_table.number} dan Stol #{to_table.number} ga muvaffaqiyatli ko'chirildi",
            "transferred_orders_count": len(active_orders),
        }
        if idempotency is not None:
            await idempotency.save_response(current_user.id, response)
        await db.commit()

        # WebSocket orqali stollar va buyurtmalar yangilanganini e'lon qilish
        await manager.broadcast_to_restaurant(
            from_table.restaurant_id,
            {
                "type": "table_status_updated",
                "table_id": from_table.id,
                "table_number": from_table.number,
                "status": TableStatus.AVAILABLE.value,
                "new_status": TableStatus.AVAILABLE.value,
            },
        )
        await manager.broadcast_to_restaurant(
            to_table.restaurant_id,
            {
                "type": "table_status_updated",
                "table_id": to_table.id,
                "table_number": to_table.number,
                "status": TableStatus.OCCUPIED.value,
                "new_status": TableStatus.OCCUPIED.value,
                "deposit_amount": to_table.deposit_amount,
            },
        )
        for ord in active_orders:
            await manager.broadcast_to_restaurant(
                to_table.restaurant_id,
                {
                    "type": "order_updated",
                    "order_id": ord.id,
                    "order_number": ord.order_number,
                    "table_id": to_table.id,
                    "table_number": to_table.number,
                },
            )

        return response
