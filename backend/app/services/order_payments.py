"""Request-scoped orders operations. HTTP dependencies are resolved by the router."""
from datetime import datetime, timezone
from fastapi import HTTPException
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func
from app.core.money import money, money_sum
from app.services.order_pricing import order_fee_percent, missing_weight_items
from app.core.order_fees import order_fee_amount, delivery_fee_values
from app.core.precheck import ensure_not_prechecked, mark_prechecked
from app.core.database import release_committed_writer
from app.core.transactions import lock_rows
from app.models.order import Order, OrderStatus
from app.models.table import Table, TableStatus
from app.models.user import User
from app.models.restaurant import Restaurant, RestaurantSettings
from app.models.debt import Debt
from app.models.receipt import ReceiptArchive
from app.schemas.order import OrderCheckoutRequest
from app.core.receipt_styles import layout_settings
from app.core.printer_service import format_pre_check, printer_options, receipt_title
import logging
from app.core.printer_queue import enqueue_print_job, wake_printer_worker
from app.websockets.manager import manager
from app.core.idempotency import IdempotencyHandler
from app.services.orders_support import (
    build_order_response,
    create_bg_task,
    load_order_full,
    logger,
    recalc_order_totals,
)
from app.schemas.order import (
    OrderServiceFeeRequest,
    OrderDeliveryFeeRequest,
)


from app.services.order_kitchen import OrderKitchenService


class OrderPaymentService:
    def __init__(self, db: AsyncSession):
        self.db = db

    async def set_order_delivery_fee(self, order_id: int, payload: OrderDeliveryFeeRequest, user: User):
        from app.core.audit import log_audit_event

        db = self.db
        await lock_rows(db, Order, [order_id])
        order = await load_order_full(db, order_id)
        if order is None:
            raise HTTPException(404, 'Buyurtma topilmadi')
        if order.order_type != 'delivery':
            raise HTTPException(422, 'Bu ustama faqat dastavka buyurtmasiga tegishli')
        if order.is_paid or order.status in (OrderStatus.PAID, OrderStatus.CANCELLED):
            raise HTTPException(409, 'Yopilgan hisobning ustamasini o‘zgartirib bo‘lmaydi')
        ensure_not_prechecked(order)
        if order.version != payload.expected_version:
            raise HTTPException(409, 'Hisob o‘zgargan. Yangilangan hisobni tekshirib qayta saqlang')
        before = dict(mode=order.delivery_fee_mode, percent=order.service_fee_percent,
                      fixed=order.service_fee_fixed, total=order.total)
        order.delivery_fee_mode = payload.mode
        order.service_fee_percent, order.service_fee_fixed = delivery_fee_values(payload.mode, payload.value)
        await recalc_order_totals(db, order)
        if order.total < 0:
            raise HTTPException(409, 'Yangi jami chegirmadan kam; avval chegirmani tekshiring')
        await db.flush()
        audit = await log_audit_event(db, order.restaurant_id, 'order_delivery_fee_changed', user=user,
            entity_type='order', entity_id=order.id,
            details=dict(before=before, after=dict(mode=order.delivery_fee_mode,
                percent=order.service_fee_percent, fixed=order.service_fee_fixed, total=order.total)))
        if audit is None:
            raise HTTPException(500, 'O‘zgarish tarixi saqlanmadi; ustama o‘zgartirilmadi')
        result = build_order_response(order)
        await db.commit()
        release_committed_writer(db)
        await manager.broadcast_to_restaurant(order.restaurant_id, dict(
            type='order_updated', order_id=order.id, order=result.model_dump(mode='json')))
        return result

    async def set_order_service_fee(
        self,
        order_id: int,
        payload: OrderServiceFeeRequest,
        user: User = None,
    ):
        db = self.db
        from app.core.audit import log_audit_event
        await lock_rows(db, Order, [order_id])
        order = await load_order_full(db, order_id)
        if not order:
            raise HTTPException(404, 'Buyurtma topilmadi')
        if order.is_paid or order.status in (OrderStatus.PAID, OrderStatus.CANCELLED):
            raise HTTPException(409, 'Yopilgan hisobning xizmat haqini o‘zgartirib bo‘lmaydi')
        ensure_not_prechecked(order)
        if order.version != payload.expected_version:
            raise HTTPException(409, 'Hisob o‘zgargan. Yangilangan hisobni tekshirib qayta saqlang')
        if order.table_id:
            await lock_rows(db, Table, [order.table_id])
        if order.order_type in ("takeaway", "delivery") and payload.percent != order_fee_percent(order):
            raise HTTPException(409, "Olib ketishda ustama 0. Dastavka tarifi buyurtma ochilganda sozlamalardan olinadi.")
        before = dict(percent=order.service_fee_percent, total=order.total)
        order.service_fee_percent = round(payload.percent, 2)
        await recalc_order_totals(db, order)
        deposit = (order.table.deposit_amount or 0) if order.table else 0
        if order.total < 0 or deposit > order.total:
            raise HTTPException(409, 'Yangi jami chegirma yoki avansdan kam; avval kassada tekshiring')
        await db.flush()
        audit = await log_audit_event(db, order.restaurant_id, 'order_service_fee_changed', user=user,
            entity_type='order', entity_id=order.id,
            details=dict(before=before, after=dict(percent=order.service_fee_percent, total=order.total)))
        if audit is None:
            raise HTTPException(500, 'O‘zgarish tarixi saqlanmadi; foiz o‘zgartirilmadi')
        result = build_order_response(order)
        await db.commit()
        await manager.broadcast_to_restaurant(order.restaurant_id,
            dict(type='order_updated', order_id=order.id, table_id=order.table_id, order=result.model_dump(mode='json')))
        return result

    async def print_order_bill(
        self,
        order_id: int,
        current_user: User = None,
        idempotency: IdempotencyHandler = None,
    ):
        """Buyurtma hisob chekini (1-Printer: Mijoz cheki) chop etish"""
        db = self.db
        cached = await idempotency.get_cached_response(current_user.id)
        if cached is not None: return cached
        await lock_rows(db, Order, [order_id])
        order = await load_order_full(db, order_id)
        if not order:
            raise HTTPException(status_code=404, detail="Buyurtma topilmadi")
        if missing_weight_items(order):
            raise HTTPException(400, "Vaznli taom narxini kiriting")

        s_res = await db.execute(
            select(RestaurantSettings).where(RestaurantSettings.restaurant_id == order.restaurant_id)
        )
        settings = s_res.scalar_one_or_none()
        cust_printer = (getattr(settings, "printer_customer_name", None) or "").strip()
        if not cust_printer:
            raise HTTPException(
                status_code=400,
                detail="Printer sozlanmagan: Mijoz kassa cheki (printer_customer_name)",
            )
        popts = printer_options(settings)

        items_for_receipt = []
        subtotal = 0.0
        for it in order.items:
            dish_name = it.name_snapshot or (it.menu_item.name if it.menu_item else "Таом")
            items_for_receipt.append({
                "name": dish_name,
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

        fee_pct = order_fee_percent(order)
        fee_amount = order.service_fee_amount if order.is_paid else order_fee_amount(order, subtotal, fee_pct)
        grand_total = round(subtotal + fee_amount - (order.discount or 0.0), 2)

        rest_res = await db.execute(select(Restaurant).where(Restaurant.id == order.restaurant_id))
        restaurant = rest_res.scalar_one_or_none()

        rest_name = receipt_title(settings, restaurant)
        table_disp = f"{order.table.room or ''} #{order.table.number}".strip() if order.table else (order.hall_name or "Olib ketish / Dastavka")
        waiter_disp = (order.waiter.full_name or order.waiter.username) if order.waiter else (current_user.full_name or current_user.username)

        bill_text = format_pre_check(
            order_type=order.order_type,
            layout=layout_settings(settings, 'customer'),
            restaurant_name=rest_name,
            address=(getattr(settings, "receipt_address", None) if settings else None) or (restaurant.address if restaurant else None),
            phone=(getattr(settings, "receipt_phone", None) if settings else None) or (restaurant.phone if restaurant else None),
            table_name=table_disp,
            waiter_name=waiter_disp,
            order_number=order.order_number,
            items=items_for_receipt,
            subtotal=subtotal,
            service_fee_percent=fee_pct,
            service_fee_amount=fee_amount,
            total=grand_total,
            discount=order.discount or 0,
            advance_amount=(order.advance_amount or 0) if order.is_paid else ((order.table.deposit_amount or 0) if order.table else 0),
            created_at=order.created_at,
            paper_width=getattr(settings, "printer_paper_width", 80) or 80,
            font_size=popts["font_size"],
            char_spacing=popts["char_spacing"],
            wifi_pass=getattr(settings, "receipt_wifi_pass", None) if settings else None,
            footer_text=getattr(settings, "receipt_footer", None) if settings else "Tashrifingiz uchun rahmat!",
        )

        job = None
        mark_prechecked(order, settings)  # AliPos «Пречек»: hisob qulflanadi (sozlama bo'yicha)
        if cust_printer:
            job = await enqueue_print_job(
                db,
                restaurant_id=order.restaurant_id,
                order_id=order.id,
                ticket_type="bill",
                printer_name=cust_printer,
                raw_text=bill_text,
                options=popts,
            )

        response = {
            "success": True,
            "order_id": order.id,
            "order_number": order.order_number,
            "raw_text": bill_text,
            "print_document": getattr(bill_text, 'print_document', None),
            "job_id": job.id if job else None,
            "status": "queued" if job else "skipped",
            "printed": False,
            "queued": True if job else False,
            "print_error": None if (job or not getattr(settings, "auto_print_customer_bill", True)) else "Printer sozlanmagan",
            "precheck_locked": bool(order.precheck_locked),
            "precheck_at": order.precheck_at.isoformat() if order.precheck_at else None,
        }


    # ─── Oshxonaga yuborish (На кухню — Begunok) ───────────────────
        await idempotency.save_response(current_user.id, response)
        await db.flush()
        updated = build_order_response(await load_order_full(db, order.id) or order).model_dump(mode='json')
        await db.commit()
        wake_printer_worker()
        await manager.broadcast_to_restaurant(order.restaurant_id,
            dict(type='order_updated', order_id=order.id, table_id=order.table_id, order=updated))
        return response

    async def checkout_order(
        self,
        order_id: int,
        payload: OrderCheckoutRequest,
        current_user: User = None,
        idempotency: IdempotencyHandler = None,
    ):
        """
        1. To'lov turlarini hisoblaydi (Naqd, Karta, Click, Nasiya)
        2. Agar Nasiya bo'lsa -> Debt jadvalida qarzdor yozuvini yaratadi
        3. Stolni bo'shatadi (AVAILABLE) faqat boshqa ochiq buyurtma bo'lmasa
        4. Xprinter uchun mijoz hisob cheki (Bill / Pre-check) yaratadi
        5. ReceiptArchive ga 3 yilga saqlaydi
        6. WebSocket orqali barchaga hisob yopilganini e'lon qiladi
        """
        db = self.db
        cached = await idempotency.get_cached_response(current_user.id)
        if cached is not None:
            return cached

        # 0. SQLite'da ikkita bir vaqtdagi to'lov ketma-ket bajarilishi va race condition
        # bo'lmasligi uchun tranzaksiyaning eng boshida qatorni qulflaymiz
        await lock_rows(db, Order, [order_id])

        order = await load_order_full(db, order_id)
        if not order:
            raise HTTPException(status_code=404, detail="Buyurtma topilmadi")

        if order.is_paid or order.status == OrderStatus.PAID:
            raise HTTPException(status_code=409, detail="Ushbu buyurtma allaqachon to'langan va yopilgan")
        if order.status == OrderStatus.CANCELLED:
            raise HTTPException(status_code=400, detail="Bekor qilingan buyurtmani to'lab bo'lmaydi")
        if payload.expected_version is not None and payload.expected_version != order.version:
            raise HTTPException(409, "Buyurtma o'zgargan. Kassa oynasini qayta ochib, yangi hisobni tekshiring")

        # Tortiladigan taomning narxi kiritilmagan bo'lsa chek chiqarib
        # bo'lmaydi: chekda 0 so'm yoziladi va kassa kam pul oladi.
        not_weighed = missing_weight_items(order)
        if not_weighed:
            raise HTTPException(
                status_code=400,
                detail="Chek chiqarib bo'lmaydi: " + ", ".join(not_weighed) +
                       " narxi kiritilmagan. Ofitsiant panelida summasini "
                       "yozing — shundan keyin chek to'g'ri chiqadi.",
            )

        # Bo'sh buyurtma (taom yo'q yoki subtotal == 0) to'lanmasin: 400
        subtotal = money_sum(i.total_price for i in order.items)
        if not order.items or subtotal <= 0:
            raise HTTPException(status_code=400, detail="Bo'sh buyurtmani to'lab bo'lmaydi")

        from app.core.config import settings as app_settings

        context = await db.execute(select(RestaurantSettings, Restaurant)
            .select_from(Restaurant).outerjoin(RestaurantSettings,
                RestaurantSettings.restaurant_id == Restaurant.id)
            .where(Restaurant.id == order.restaurant_id))
        settings, restaurant = context.one_or_none() or (None, None)
        rest_name = restaurant.name if restaurant else "Dunyo Choyxonasi"

        # Xizmat haqi foizi tartibi:
        #   1) to'lov oynasida ataylab boshqa foiz yuborilgan bo'lsa — o'sha;
        #   2) aks holda BUYURTMAGA qo'yilgan foiz (kassir shu stol uchun
        #      o'zgartirgan bo'lishi mumkin — masalan VIP xonaga 15%);
        #   3) ikkisi ham yo'q bo'lsa — sozlamadagi umumiy foiz.
        if payload.service_fee_percent is not None:
            if order.order_type in ("takeaway", "delivery") and payload.service_fee_percent != order_fee_percent(order):
                raise HTTPException(409, "Buyurtma turiga belgilangan tarifni kassada o‘zgartirib bo‘lmaydi")
            fee_pct = float(payload.service_fee_percent)
        else:
            fee_pct = order_fee_percent(
                order,
                fallback=(settings.service_fee_percent if settings else None),
            )
        fee_amount = order_fee_amount(order, subtotal, fee_pct)
        discount = money(payload.discount if "discount" in payload.model_fields_set else order.discount)

        # discount > subtotal + service_fee bo'lsa 400
        if discount > (subtotal + fee_amount):
            raise HTTPException(
                status_code=400,
                detail="Chegirma summasi buyurtma jami summasidan oshib ketishi mumkin emas",
            )

        # Chegirma subtotal'ning MAX_CASHIER_DISCOUNT_PERCENT foizidan oshsa va foydalanuvchi cashier bo'lsa 403
        discount_pct = (discount / subtotal * 100.0) if subtotal > 0 else 0.0
        user_role = current_user.role.value if hasattr(current_user.role, "value") else str(current_user.role)
        max_cashier_discount = getattr(app_settings, "MAX_CASHIER_DISCOUNT_PERCENT", 10.0)
        # O12: admin buyurtmaga oldindan bergan chegirma kassirning to'lov oynasida o'zgarmasa, uning chegarasi tekshirilmaydi.
        saved_discount = money(order.discount)
        if user_role == "cashier" and discount_pct > max_cashier_discount and discount != saved_discount:
            raise HTTPException(
                status_code=403,
                detail=f"Kassir uchun ruxsat etilgan maksimal chegirma {max_cashier_discount}% (kiritilgan: {round(discount_pct, 1)}%)",
            )

        total = max(0.0, money_sum([subtotal, fee_amount, -discount]))

        advance = round((order.table.deposit_amount or 0) if order.table else 0, 2)
        if advance > total:
            raise HTTPException(409, "Avans hisobdan ko'p. Ortiqchasini bron oynasida qaytarib, so'ng hisobni yoping")
        amount_due = round(total - advance, 2)
        order.advance_amount = advance
        if advance:
            from app.core.deposits import record_movement
            await record_movement(db, order.table, current_user, -advance, 'applied', order_id=order.id)
            order.table.deposit_amount = 0

        order.subtotal = subtotal
        order.service_fee_percent = fee_pct
        order.service_fee_amount = fee_amount
        if discount != saved_discount:
            order.discount_percent = None  # to'lov oynasida summa qo'lda o'zgardi
        order.discount = discount
        order.total = total
        order.is_paid = True
        order.status = OrderStatus.PAID
        order.closed_at = datetime.now(timezone.utc)
        order.payment_method = payload.payment_method

        # ─── To'lov summalarini tekshirish va kassaga to'g'ri yozish ───
        # Kassir faqat to'lov turini tanlab, summani kiritmasligi mumkin —
        # bunday holda butun summa o'sha tur bo'yicha yoziladi.
        cash_in = money(payload.cash_amount)
        card_in = money(payload.card_amount)
        click_in = money(payload.click_amount)
        debt_in = money(payload.debt_amount)

        if (cash_in + card_in + click_in + debt_in) == 0.0:
            if payload.payment_method == "cash":
                cash_in = amount_due
            elif payload.payment_method == "card":
                card_in = amount_due
            elif payload.payment_method == "click":
                click_in = amount_due
            elif payload.payment_method == "debt":
                debt_in = amount_due

        # Naqd pul mijozdan ortig'i bilan olinishi mumkin (qaytim beriladi),
        # lekin karta / Click / nasiya summasi hisobdan oshib ketmasligi kerak.
        if debt_in > 0 and settings is not None and not settings.allow_debt_payment:
            raise HTTPException(400, "Nasiya to'lovi sozlamalarda o'chirilgan")
        non_cash = card_in + click_in + debt_in
        if non_cash - amount_due > 0.01:
            raise HTTPException(
                status_code=400,
                detail=(
                    f"To'lov summasi hisobdan oshib ketdi: "
                    f"{non_cash:,.0f} so'm kiritildi, hisob {amount_due:,.0f} so'm."
                ),
            )

        tendered = cash_in + non_cash
        if tendered + 0.01 < amount_due:
            raise HTTPException(
                status_code=400,
                detail=(
                    f"To'lov to'liq emas: {tendered:,.0f} so'm kiritildi, "
                    f"hisob {amount_due:,.0f} so'm. Yetishmayotgan summa: {amount_due - tendered:,.0f} so'm. "
                    f"Qolgan qismini nasiya (qarz) sifatida rasmiylashtiring."
                ),
            )

        # Kassaga faqat haqiqiy tushum yoziladi — naqd ortiqchasi qaytim sifatida
        # qaytariladi va hisobotlarni shishirmaydi.
        change_amount = round(max(0.0, tendered - amount_due), 2)
        order.card_amount = card_in
        order.click_amount = click_in
        order.debt_amount = debt_in
        order.cash_amount = round(max(0.0, cash_in - change_amount), 2)

        debt_obj = None
        if order.debt_amount > 0:
            # Shu order_id uchun Debt allaqachon bor bo'lsa ikkinchisini yaratma
            existing_debt_res = await db.execute(
                select(Debt).where(Debt.order_id == order.id)
            )
            debt_obj = existing_debt_res.scalar_one_or_none()
            if debt_obj and (debt_obj.restaurant_id != order.restaurant_id or
                    abs(debt_obj.amount - order.debt_amount) > 0.01 or
                    (debt_obj.paid_amount or 0) != 0 or
                    abs(debt_obj.remaining_amount - order.debt_amount) > 0.01):
                raise HTTPException(409, "Mavjud qarz ushbu hisobga mos emas. Nasiya yozuvini tekshiring")
            if not debt_obj:
                from app.services.debts_support import validate_debt_customer
                cust_name, cust_phone = validate_debt_customer(
                    payload.debt_customer_name or order.customer_name, payload.debt_customer_phone)
                debt_obj = Debt(
                    restaurant_id=order.restaurant_id,
                    order_id=order.id,
                    customer_name=cust_name,
                    customer_phone=cust_phone,
                    amount=order.debt_amount if order.debt_amount > 0 else total,
                    paid_amount=0.0,
                    remaining_amount=order.debt_amount if order.debt_amount > 0 else total,
                    status="unpaid",
                    due_date=payload.debt_due_date,
                    note=payload.debt_note or f"Buyurtma {order.order_number} uchun qarz",
                )
                db.add(debt_obj)

        # Kitchen tickets and payment must succeed or roll back together. A separate
        # no-key handler prevents the nested send from overwriting checkout replay.
        kitchen_result = None
        if any((it.sent_quantity or 0) < it.quantity for it in order.items):
            order.is_paid = False
            order.status = OrderStatus.PENDING
            await db.flush()
            kitchen_result = await OrderKitchenService(db)._send_to_kitchen(order.id, False, current_user,
                IdempotencyHandler(None, "checkout-kitchen", db), finalize=False)
            order.is_paid = True
            order.status = OrderStatus.PAID

        if settings and settings.inventory_checkout_policy in ('warn', 'block'):
            from app.services.inventory import apply_checkout_inventory
            await apply_checkout_inventory(db, order, current_user, settings.inventory_checkout_policy)

        waiter_user = order.waiter or current_user
        if waiter_user and waiter_user.commission_percent and waiter_user.commission_percent > 0:
            order.waiter_share_percent = waiter_user.commission_percent
            order.waiter_share_amount = subtotal * (waiter_user.commission_percent / 100.0)

        # Stol faqat shu stolda boshqa ochiq buyurtma qolmaganda AVAILABLE bo'lsin
        table_became_available = False
        if order.table_id:
            other_open_orders_res = await db.execute(
                select(func.count(Order.id)).where(
                    Order.table_id == order.table_id,
                    Order.id != order.id,
                    Order.is_paid == False,
                    Order.status.notin_([OrderStatus.PAID, OrderStatus.CANCELLED]),
                )
            )
            other_open_orders_count = other_open_orders_res.scalar() or 0
            if other_open_orders_count == 0 and order.table:
                order.table.status = TableStatus.AVAILABLE
                order.table.current_pin = None
                order.table.is_unlocked = False
                order.table.reserved_by_name = None
                order.table.reserved_by_phone = None
                order.table.reserved_time = None
                order.table.reserved_guests = None
                order.table.deposit_amount = 0.0
                order.table.reservation_note = None
                table_became_available = True

        paper_width = settings.printer_paper_width if settings else 80
        popts = printer_options(settings)
        fsize = popts["font_size"]

        # Delivery / Takeaway uchun stol yo'q: qiymat sifatida mijoz ismi / manzil ko'rsatiladi
        if order.table:
            table_disp = f"{order.hall_name or order.table.room or ''} N#{order.table.number}".strip()
        elif order.order_type == "delivery":
            parts = []
            if order.customer_name:
                parts.append(order.customer_name)
            if getattr(order, "delivery_address", None):
                parts.append(order.delivery_address)
            table_disp = (" — ".join(parts) or "Yetkazib berish") if parts else "Yetkazib berish"
        elif order.order_type == "takeaway":
            table_disp = f"Olib ketish: {order.customer_name or ''}" .strip().rstrip(":")
        else:
            table_disp = f"{order.hall_name or ''} N#{order.table_id or ''}".strip()
        waiter_disp = (order.waiter.full_name or order.waiter.username) if order.waiter else current_user.full_name
        if order.is_paid and order.waiter:
            order.waiter_name_snapshot = waiter_disp

        items_for_receipt = [
            {
                "name": it.name_snapshot or (it.menu_item.name if it.menu_item else "Taom"),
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
            }
            for it in order.items
        ]

        bill_text = format_pre_check(
            order_type=order.order_type,
            layout=layout_settings(settings, 'customer'),
            restaurant_name=receipt_title(settings, restaurant, rest_name),
            # Chek sozlamasida bo'sh bo'lsa — restoran ma'lumotidan olamiz,
            # shunda telefon/manzil chekda ikki joyda sozlanmasdan ham chiqadi.
            address=(getattr(settings, "receipt_address", None) if settings else None)
                    or (restaurant.address if restaurant else "Xorazm viloyati, Xiva tumani"),
            phone=(getattr(settings, "receipt_phone", None) if settings else None)
                  or (restaurant.phone if restaurant else "+998884593400"),
            table_name=table_disp,
            waiter_name=waiter_disp,
            order_number=order.order_number,
            items=items_for_receipt,
            subtotal=subtotal,
            service_fee_percent=fee_pct,
            service_fee_amount=fee_amount,
            discount=discount,
            total=total,
            advance_amount=advance,
            receipt_note=order.receipt_note,
            footer_text=settings.receipt_footer if (settings and settings.receipt_footer) else "Tashrifingiz uchun rahmat! Dunyo Choyxonasi (+998884593400)",
            created_at=order.created_at,
            paper_width=paper_width,
            font_size=fsize,
            char_spacing=popts["char_spacing"],
        )

        archive = ReceiptArchive(
            restaurant_id=order.restaurant_id,
            order_id=order.id,
            receipt_number=order.order_number,
            receipt_type="final_bill",
            hall_name=order.hall_name,
            table_name=table_disp,
            waiter_name=waiter_disp,
            subtotal=subtotal,
            service_fee_percent=fee_pct,
            service_fee_amount=fee_amount,
            total_amount=total,
            advance_amount=advance,
            payment_method=order.payment_method,
            cash_amount=order.cash_amount,
            card_amount=order.card_amount,
            click_amount=order.click_amount,
            debt_amount=order.debt_amount,
            items_json=items_for_receipt,
            notes=order.receipt_note,
            raw_text=bill_text,
            print_document=getattr(bill_text, 'print_document', None),
        )
        db.add(archive)

        # Audit log: kassir to'lovni qabul qildi
        from app.core.audit import log_audit_event
        audit_details = {
            "order_number": order.order_number,
            "total": total,
            "payment_method": order.payment_method,
            "cash": round(cash_in, 2),
            "table_id": order.table_id,
        }
        if discount > 0:
            audit_details["discount"] = discount
            audit_details["discount_percent"] = round(discount_pct, 2)

        await log_audit_event(
            db=db,
            restaurant_id=order.restaurant_id,
            action="order_checkout",
            user=current_user,
            entity_type="order",
            entity_id=order.id,
            details=audit_details,
            flush=False,
        )

        customer_job = None
        print_error = None
        print_status = 'disabled' if not getattr(settings, 'auto_print_customer_bill', True) else 'skipped'
        if payload.print_receipt and getattr(settings, "auto_print_customer_bill", True):
            cust_printer = (getattr(settings, "printer_customer_name", None) or "").strip()
            if cust_printer:
                customer_job = await enqueue_print_job(
                    db,
                    restaurant_id=order.restaurant_id,
                    order_id=order.id,
                    ticket_type="kassa",
                    printer_name=cust_printer,
                    raw_text=bill_text,
                    options=popts,
                    flush=False,
                )
            else:
                print_error = 'To‘lov qabul qilindi, lekin kassa printeri sozlanmagan. Chekni arxivdan chiqaring.'
                print_status = 'error'
                logger.warning("checkout_order: Mijoz kassa cheki navbatga qo'yilmadi — printer sozlanmagan (printer_customer_name)")

        # Persist receipt, audit and customer job in one flush before building the
        # response. They still share the payment/idempotency transaction and commit.
        await db.flush()
        full_order = await load_order_full(db, order.id) or order
        res = {
            "success": True,
            "payment_status": "paid",
            "print_status": "queued" if customer_job else print_status,
            "print_job_id": customer_job.id if customer_job else None,
            "print_error": print_error,
            "order_id": order.id,
            "order_number": order.order_number,
            "total": total,
            "receipt_id": archive.id,
            "payment_method": order.payment_method,
            "cash_received": round(cash_in, 2),
            "change_amount": change_amount,
            "advance_amount": advance,
            "amount_due": amount_due,
            "raw_text": bill_text,
            "print_document": getattr(bill_text, 'print_document', None),
            "debt_created": bool(debt_obj),
            "kitchen": kitchen_result,
            "order": build_order_response(full_order),
        }
        await idempotency.save_response(current_user.id, res)
        # Order, payment, receipt, jobs and replay response commit atomically.
        await db.commit()
        release_committed_writer(db)
        wake_printer_worker()

        # Faqat kassa cheklari (checkout / final bill) uchun PDF arxiv saqlash (commit'dan keyin, non-blocking)
        try:
            from app.core.pdf_generator import async_save_checkout_receipt_pdf
            pdf_payload = {
                "restaurant_name": receipt_title(settings, restaurant, rest_name),
                "address": (getattr(settings, "receipt_address", None) if settings else None) or (restaurant.address if restaurant else "Xorazm viloyati, Xiva tumani"),
                "phone": (getattr(settings, "receipt_phone", None) if settings else None) or (restaurant.phone if restaurant else "+998884593400"),
                "order_number": order.order_number,
                "order_type": order.order_type or "dine_in",
                "table_name": table_disp,
                "waiter_name": waiter_disp,
                "customer_name": order.customer_name,
                "customer_phone": getattr(order, "customer_phone", None),
                "delivery_address": getattr(order, "delivery_address", None),
                "items": items_for_receipt,
                "subtotal": subtotal,
                "service_fee_percent": fee_pct,
                "service_fee_amount": fee_amount,
                "discount": discount,
                "advance_amount": advance,
                "amount_due": amount_due,
                "total": total,
                "payment_method": order.payment_method,
                "cash_amount": order.cash_amount,
                "card_amount": order.card_amount,
                "click_amount": order.click_amount,
                "debt_amount": order.debt_amount,
                "receipt_note": order.receipt_note,
                "footer_text": settings.receipt_footer if (settings and settings.receipt_footer) else "Tashrifingiz uchun rahmat! Dunyo Choyxonasi (+998884593400)",
                "wifi_pass": settings.receipt_wifi_pass if settings else None,
                "created_at": order.created_at,
            }
            create_bg_task(async_save_checkout_receipt_pdf(pdf_payload))
        except Exception as exc:
            import logging
            logging.getLogger("orders").warning(f"Kassa PDF chekini arxivlashda xatolik: {exc}")


        # WebSocket xabarlari (commit'dan keyin)
        status_lbl = f"Stol #{order.table.number}" if order.table else f"Buyurtma {order.order_number}"
        await manager.broadcast_to_restaurant(order.restaurant_id, {
            "type": "order_paid",
            "order": res['order'].model_dump(mode='json'),
            "order_id": order.id,
            "order_number": order.order_number,
            "table_id": order.table_id,
            "table_number": order.table.number if order.table else None,
            "order_type": order.order_type,
            "total": total,
            "payment_method": order.payment_method,
            "raw_text": bill_text,
            "print_document": getattr(bill_text, 'print_document', None),
            "message": f"{status_lbl} to'landi va yopildi ✅",
        })

        if order.table and table_became_available:
            await manager.broadcast_to_roles(order.restaurant_id, ["waiter", "admin"], {
                "type": "table_status_updated",
                "table_id": order.table.id,
                "table_number": order.table.number,
                "status": TableStatus.AVAILABLE.value,
                "new_status": TableStatus.AVAILABLE.value,
            })

        return res
