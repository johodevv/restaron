"""Request-scoped orders operations. HTTP dependencies are resolved by the router."""
import uuid
from app.core.guests import grow_guest_count, guests_needed
from datetime import datetime, timezone
from app.core.portions import portion
from fastapi import HTTPException
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, update
from sqlalchemy.orm import selectinload
from sqlalchemy.exc import IntegrityError
from app.core.money import money, money_sum
from app.services.order_pricing import line_total
from app.core.order_fees import initial_fees, order_fee_amount, delivery_fee_values
from app.services.item_history import category_history
from app.core.database import release_committed_writer, serialized_sqlite_writer
from app.core.transactions import lock_rows
from app.models.order import Order, OrderItem, OrderStatus
from app.models.menu import MenuItem, Category
from app.models.table import Table, TableStatus
from app.models.user import User, UserRole
from app.models.restaurant import RestaurantSettings
from app.models.notification import NotificationType, NotificationTarget
from app.schemas.order import OrderCreate, WaiterOrderCreate, WaiterAddItemsRequest
from app.core.printer_queue import wake_printer_worker
from app.websockets.manager import manager
from app.core.idempotency import IdempotencyHandler
from app.services.orders_support import (
    auto_assign_waiter,
    build_order_response,
    create_notification,
    load_order_full,
    recalc_order_totals,
)

from app.services.order_items import OrderItemService

from app.services.order_kitchen import OrderKitchenService


class OrderCreationService:
    def __init__(self, db: AsyncSession):
        self.db = db

    async def create_order(
        self,
        payload: OrderCreate,
        idempotency: IdempotencyHandler = None,
    ):
        """QR orqali yoki onlayn kirgan mijoz buyurtma beradi (auth talab qilinmaydi, rate-limit va validatsiya bilan)"""
        db = self.db
        cached = await idempotency.get_cached_response(None)
        if cached is not None:
            return cached
        table = None
        table_id = payload.table_id
        norm_order_type = payload.order_type or ("dine_in" if table_id else "takeaway")
        if not table_id and norm_order_type in ("dine_in", "table"):
            raise HTTPException(422, "Stolda ovqatlanish uchun stolni tanlang")
        if norm_order_type == "table":
            norm_order_type = "dine_in"
        if table_id and norm_order_type != "dine_in":
            raise HTTPException(422, "Olib ketish va dastavka buyurtmalari stolga biriktirilmaydi")

        if table_id:
            await lock_rows(db, Table, [table_id])
            result = await db.execute(select(Table).where(Table.id == table_id))
            table = result.scalar_one_or_none()
            if not table or not table.is_active:
                raise HTTPException(status_code=404, detail="Stol topilmadi yoki faol emas")
            if not payload.qr_token or payload.qr_token != table.qr_token:
                raise HTTPException(403, 'Stol QR kodi yaroqsiz')
            restaurant_id = table.restaurant_id
        else:
            if not payload.restaurant_id:
                raise HTTPException(
                    status_code=400,
                    detail="Stolsiz buyurtma (takeaway yoki delivery) uchun restaurant_id ko'rsatilishi shart"
                )
            restaurant_id = payload.restaurant_id

        # Delivery uchun telefon va manzil tekshiruvi
        if norm_order_type == "delivery":
            if not payload.customer_phone:
                raise HTTPException(
                    status_code=400,
                    detail="Yetkazib berish (delivery) uchun mijoz telefon raqami kiritilishi shart"
                )
            if not payload.delivery_address:
                raise HTTPException(
                    status_code=400,
                    detail="Yetkazib berish (delivery) uchun yetkazish manzili kiritilishi shart"
                )

        # Restoran sozlamalarini tekshirish
        set_res = await db.execute(select(RestaurantSettings).where(RestaurantSettings.restaurant_id == restaurant_id))
        settings = set_res.scalar_one_or_none()
        if settings:
            if table:
                qr_allowed = bool(settings.allow_orders_from_qr)
                if not qr_allowed:
                    raise HTTPException(
                        status_code=400,
                        detail="Hurmatli mijoz! Ushbu restoranda QR orqali buyurtma berish vaqtincha to'xtatilgan. Buyurtmani ofitsiant stolingizga kelib qabul qiladi."
                    )
            else:
                if not bool(settings.allow_orders):
                    raise HTTPException(
                        status_code=400,
                        detail="Hurmatli mijoz! Ushbu restoranda onlayn buyurtma berish vaqtincha to'xtatilgan."
                    )

        # Agar stol mavjud bo'lsa, holatini band qilish
        if table:
            table.status = TableStatus.OCCUPIED

            # Stolda allaqachon to'lanmagan faol buyurtma mavjud bo'lsa,
            # yangi dublikat hisob ochmasdan mavjud buyurtmaga qo'shamiz (1.5.3)
            existing_order_res = await db.execute(
                select(Order)
                .options(selectinload(Order.items).selectinload(OrderItem.menu_item), selectinload(Order.waiter))
                .where(
                    Order.table_id == table.id,
                    Order.is_paid == False,
                    Order.status.in_([
                        OrderStatus.PENDING,
                        OrderStatus.CONFIRMED,
                        OrderStatus.PREPARING,
                        OrderStatus.READY,
                        OrderStatus.SERVED,
                    ]),
                )
                .order_by(Order.id)
            )
            # O8: stolda bir nechta buyurtma bo'lsa, mijoz taomi birinchi (asosiy) buyurtmaga tushadi (egasi qarori).
            existing_order = existing_order_res.scalars().first()
            if existing_order and existing_order.precheck_locked:
                raise HTTPException(409, "Hisob chiqarilgan. Yana buyurtma berish uchun ofitsiantni chaqiring")
            if existing_order:
                item_ids = [item_data.menu_item_id for item_data in payload.items]
                items_result = await db.execute(
                    select(MenuItem)
                    .join(Category, Category.id == MenuItem.category_id)
                    .where(
                        MenuItem.id.in_(item_ids),
                        Category.restaurant_id == restaurant_id,
                    )
                )
                menu_items_map = {mi.id: mi for mi in items_result.scalars().all()}
                now_time_str = datetime.now().strftime("%H:%M")
                new_subtotal = existing_order.subtotal or 0.0
                added_details = []
                grow_guest_count(existing_order, payload.items)

                for item_data in payload.items:
                    menu_item = menu_items_map.get(item_data.menu_item_id)
                    if not menu_item:
                        raise HTTPException(status_code=404, detail=f"Taom #{item_data.menu_item_id} topilmadi")
                    if menu_item.is_deleted or not menu_item.is_available or menu_item.is_stop_list:
                        raise HTTPException(status_code=400, detail=f"'{menu_item.name}' hozirda stop-listda (tugagan)")

                    existing_line = next(
                        (it for it in existing_order.items if it.menu_item_id == item_data.menu_item_id
                         and it.added_by_user_id is None
                           and (it.special_note or None) == (item_data.special_note or None)
                         and (it.portion_size or None) == (item_data.portion_size or None)
                         and bool(it.is_takeaway) == bool(item_data.is_takeaway)
                         and (it.guest_number or 1) == item_data.guest_number
                         and not menu_item.is_weighted
                         and it.unit_price == menu_item.price
                         and (it.name_snapshot or menu_item.name) == menu_item.name),
                        None
                    )

                    if existing_line:
                        existing_line.quantity = portion(existing_line.quantity + item_data.quantity)
                        existing_line.total_price = line_total(
                            menu_item, existing_line.quantity, existing_line.weight, existing_line.manual_price, existing_line.unit_price
                        )
                        order_item = existing_line
                    else:
                        tot_price = line_total(menu_item, item_data.quantity, item_data.weight)
                        order_item = OrderItem(
                            order_id=existing_order.id,
                            menu_item_id=item_data.menu_item_id,
                            name_snapshot=menu_item.name,
                            **await category_history(db, menu_item),
                            quantity=item_data.quantity,
                            unit_price=menu_item.price,
                            total_price=tot_price,
                            special_note=item_data.special_note,
                            portion_size=(item_data.portion_size or None),
                            is_takeaway=bool(item_data.is_takeaway),
                            guest_number=item_data.guest_number,
                            weight=item_data.weight,
                            item_time=now_time_str,
                            sent_to_kitchen=False,
                            sent_quantity=0,
                        )
                        order_item.menu_item = menu_item
                        db.add(order_item)
                        existing_order.items.append(order_item)

                    menu_item.total_ordered = (menu_item.total_ordered or 0) + item_data.quantity
                    added_details.append({
                        "name": menu_item.name,
                        "quantity": item_data.quantity,
                        "price": menu_item.price,
                        "note": item_data.special_note,
                        "size": item_data.portion_size,
                        "item_time": now_time_str,
                    })

                await recalc_order_totals(db, existing_order)
                await db.flush()

                full_existing = await load_order_full(db, existing_order.id)
                if not full_existing:
                    full_existing = existing_order
                resp = build_order_response(full_existing, table.number if table else None)
                resp_dict = resp.model_dump() if hasattr(resp, "model_dump") else resp.dict()
                await idempotency.save_response(None, resp_dict, 201)
                await db.commit()
                rest_id = resp_dict.get("restaurant_id", 1)

                await manager.broadcast_to_restaurant(rest_id, {
                    "type": "order_updated",
                    "order": resp_dict,
                    "order_id": resp_dict.get("id", existing_order.id),
                    "order_number": resp_dict.get("order_number", ""),
                    "table_id": resp_dict.get("table_id"),
                    "table_number": table.number if table else None,
                    "items": added_details,
                    "total": resp_dict.get("total", 0.0),
                })
                return resp

        # Avtomatik ofitsiant tayinlash
        from app.core.table_assignment import open_accounts, owner_id
        assigned_id = owner_id(table, (await open_accounts(db, [table.id]))[table.id]) if table else None
        assigned_waiter = await db.get(User, assigned_id) if assigned_id else await auto_assign_waiter(db, restaurant_id)

        # Buyurtma raqami: avval TMP berib flush qilamiz, so'ng DB ID orqali noyob raqam (1.5.4)
        tmp_order_number = f"#TMP-{uuid.uuid4().hex[:6]}"

        fee_pct, fixed = initial_fees(norm_order_type, settings)
        order = Order(
            service_fee_percent=fee_pct,
            service_fee_fixed=fixed,
            service_fee_takeaway_items=bool(getattr(settings, "service_fee_takeaway_items", False)),
            guest_count=guests_needed(payload.items),
            delivery_fee_mode=(getattr(settings, "delivery_fee_mode", "none") if norm_order_type == "delivery" else None),
            order_number=tmp_order_number,
            restaurant_id=restaurant_id,
            table_id=table.id if table else None,
            waiter_id=assigned_waiter.id if assigned_waiter else None,
            order_type=norm_order_type,
            customer_name=payload.customer_name,
            customer_phone=payload.customer_phone,
            delivery_address=payload.delivery_address,
            customer_note=payload.customer_note,
            status=OrderStatus.PENDING,
        )
        db.add(order)
        await db.flush()

        if table and assigned_waiter:
            table.assigned_waiter_id = assigned_waiter.id
            table.assigned_order_id = order.id
            table.assignment_expires_at = None
        order_number = f"#R{restaurant_id}-{order.id:04d}"
        order.order_number = order_number

        # Barcha taomlarni bitta SQL so'rovda olish (N+1 Query optimizatsiyasi 1.5.1)
        item_ids = [item_data.menu_item_id for item_data in payload.items]
        items_result = await db.execute(
            select(MenuItem)
            .join(Category, Category.id == MenuItem.category_id)
            .where(
                MenuItem.id.in_(item_ids),
                Category.restaurant_id == restaurant_id,
            )
        )
        menu_items_map = {mi.id: mi for mi in items_result.scalars().all()}

        subtotal = 0.0
        fee_items = []  # yangi qatorlar: xizmat haqi «С собой»siz hisoblanadi
        items_details = []
        now_time_str = datetime.now().strftime("%H:%M")
        for item_data in payload.items:
            menu_item = menu_items_map.get(item_data.menu_item_id)
            if not menu_item:
                raise HTTPException(
                    status_code=404,
                    detail=f"Taom #{item_data.menu_item_id} topilmadi",
                )
            # Stop-list tekshiruvi (1.5.2)
            if menu_item.is_deleted or not menu_item.is_available or menu_item.is_stop_list:
                raise HTTPException(
                    status_code=400,
                    detail=f"'{menu_item.name}' hozirda stop-listda (tugagan)",
                )

            total_price = line_total(menu_item, item_data.quantity, item_data.weight)
            subtotal += total_price

            order_item = OrderItem(
                order_id=order.id,
                menu_item_id=item_data.menu_item_id,
                name_snapshot=menu_item.name,
                **await category_history(db, menu_item),
                quantity=item_data.quantity,
                unit_price=menu_item.price,
                total_price=total_price,
                special_note=item_data.special_note,
                portion_size=(item_data.portion_size or None),
                is_takeaway=bool(item_data.is_takeaway),
                guest_number=item_data.guest_number,
                weight=item_data.weight,
                item_time=now_time_str,
                sent_to_kitchen=False,
                sent_quantity=0,
            )
            db.add(order_item)
            fee_items.append(order_item)
            menu_item.total_ordered = (menu_item.total_ordered or 0) + item_data.quantity

            items_details.append({
                "name": menu_item.name,
                "quantity": item_data.quantity,
                "price": menu_item.price,
                "note": item_data.special_note,
                "size": item_data.portion_size,
            })

        order.subtotal = money(subtotal)
        order.service_fee_amount = order_fee_amount(order, order.subtotal, fee_pct, items=fee_items)
        order.total = money_sum([order.subtotal, order.service_fee_amount])

        waiter_name = (assigned_waiter.full_name or assigned_waiter.username) if assigned_waiter else None
        order_type_label = "Yetkazib berish" if norm_order_type == "delivery" else ("Olib ketish" if norm_order_type == "takeaway" else f"Stol #{table.number if table else ''}")

        # Bildirishnoma (DB)
        await create_notification(
            db=db,
            restaurant_id=restaurant_id,
            ntype=NotificationType.NEW_ORDER,
            title=f"Yangi buyurtma — {order_type_label}",
            message=f"{order_number} buyurtma keldi. Jami: {order.total:,.0f} so'm. Xodim: {waiter_name or 'Tayinlanmagan'}",
            target=NotificationTarget.ALL_STAFF,
            data={
                "order_id": order.id,
                "order_number": order_number,
                "table_id": table.id if table else None,
                "table_number": table.number if table else None,
                "order_type": norm_order_type,
                "waiter_id": assigned_waiter.id if assigned_waiter else None,
                "waiter_name": waiter_name,
                "total": order.total,
            },
        )

        await db.flush()
        response = build_order_response(await load_order_full(db, order.id), table.number if table else None, waiter_name)
        await idempotency.save_response(None, response.model_dump(), 201)
        await db.commit()

        # Real-time WebSocket xabarlari tarqatish
        ws_payload = {
            "type": "new_order",
            "order_id": order.id,
            "order_number": order.order_number,
            "table_id": table.id if table else None,
            "table_number": table.number if table else None,
            "order_type": norm_order_type,
            "waiter_id": assigned_waiter.id if assigned_waiter else None,
            "waiter_name": waiter_name,
            "customer_name": order.customer_name,
            "customer_phone": order.customer_phone,
            "delivery_address": order.delivery_address,
            "customer_note": order.customer_note,
            "subtotal": subtotal,
            "total": order.total,
            "items": items_details,
            "created_at": order.created_at.isoformat() if order.created_at else datetime.now(timezone.utc).isoformat(),
        }

        # Oshpaz, Ofitsiant va Adminga
        await manager.broadcast_to_roles(restaurant_id, ["chef", "waiter", "admin", "cashier", "developer"], ws_payload)

        # Agar ofitsiant biriktirilgan bo'lsa, unga maxsus shaxsiy bildirishnoma
        if assigned_waiter:
            await manager.send_to_user(
                restaurant_id,
                assigned_waiter.id,
                {
                    "type": "order_assigned",
                    "title": f"Sizga buyurtma tayinlandi — {order_type_label}",
                    "message": f"Buyurtma {order_number} sizga biriktirildi.",
                    "order_id": order.id,
                    "table_id": table.id if table else None,
                    "table_number": table.number if table else None,
                },
            )

        # Agar stoldan berilgan bo'lsa, stoldagi mijozga tasdiq
        if table:
            await manager.broadcast_to_table(
                table.restaurant_id,
                table.id,
                {
                    "type": "order_placed",
                    "order_id": order.id,
                    "order_number": order.order_number,
                    "status": "pending",
                    "message": "Buyurtmangiz qabul qilindi va oshxonaga uzatildi!",
                },
            )

        return response

    async def waiter_create_order(
        self,
        payload: WaiterOrderCreate,
        current_user: User = None,
        idempotency: IdempotencyHandler = None,
    ):
        """Ofitsiant yoki kassir stol, olib ketish (s soboy) yoki yetkazish uchun buyurtma yaratadi"""
        db = self.db
        cached = await idempotency.get_cached_response(current_user.id)
        if cached is not None:
            return cached

        if not payload.items and not payload.draft:
            raise HTTPException(422, "Bo'sh buyurtma uchun draft=true aniq ko'rsatilishi kerak")

        table = None
        table_id = payload.table_id
        hall_name = payload.hall_name
        norm_order_type = payload.order_type or "dine_in"
        if payload.delivery_fee is not None:
            if current_user.role not in (UserRole.ADMIN, UserRole.CASHIER, UserRole.DEVELOPER):
                raise HTTPException(403, 'Dastavka ustamasini admin yoki kassir belgilaydi')
            if norm_order_type != 'delivery':
                raise HTTPException(422, 'Bu ustama faqat dastavka buyurtmasiga tegishli')
        if norm_order_type == "table":
            norm_order_type = "dine_in"
        if table_id and norm_order_type != "dine_in":
            raise HTTPException(422, "Olib ketish va dastavka buyurtmalari stolga biriktirilmaydi")

        if table_id:
            # 1. table_id bor bo'lsa, funksiya boshida stol qatorini qulflash (race condition oldini olish)
            if serialized_sqlite_writer(db):
                # BEGIN IMMEDIATE already holds the database writer lock; auth's
                # ownership check loaded this exact table in the same transaction.
                table = await db.get(Table, table_id)
            else:
                await db.execute(update(Table).where(Table.id == table_id).values(status=Table.status))
                result = await db.execute(select(Table).where(Table.id == table_id))
                table = result.scalar_one_or_none()
            if not table:
                raise HTTPException(status_code=404, detail="Stol topilmadi")

            # 4. Stol va foydalanuvchi restorani mosligini tekshirish (developer istisno)
            user_role = current_user.role.value if hasattr(current_user.role, "value") else str(current_user.role)
            if user_role != "developer" and table.restaurant_id != current_user.restaurant_id:
                raise HTTPException(status_code=403, detail="Ushbu stol boshqa restoranga tegishli")

            table.status = TableStatus.OCCUPIED
            if not hall_name:
                hall_name = table.room or f"Zal"

            # Stolda allaqachon to'lanmagan faol buyurtma mavjud bo'lsa,
            # yangi dublikat hisob ochmasdan mavjud buyurtmaga biriktiramiz:
            # 2. .scalars().first() ishlatamiz (bir nechta bo'lsa ham 500 bermaslik uchun)
            proof = db.info.get('_validated_table_accounts', {}).get(table_id)
            if (serialized_sqlite_writer(db) and proof is not None
                    and proof[0] is db.sync_session.get_transaction()):
                existing_ids = proof[1]
            else:
                existing_order_id_res = await db.execute(
                    select(Order.id)
                    .where(
                        Order.table_id == table_id,
                        Order.is_paid == False,
                        Order.status.in_([
                            OrderStatus.PENDING,
                            OrderStatus.CONFIRMED,
                            OrderStatus.PREPARING,
                            OrderStatus.READY,
                            OrderStatus.SERVED,
                        ]),
                    )
                    .order_by(Order.id)
                )
                existing_ids = existing_order_id_res.scalars().all()
            # O8: «Новый заказ на стол» opens a separate order; otherwise dishes join the main (first) order.
            existing_order_id = None if payload.new_order else (min(existing_ids) if existing_ids else None)
            if existing_order_id:
                if payload.items:
                    delegated = await OrderItemService(db).waiter_add_items(
                        order_id=existing_order_id,
                        payload=WaiterAddItemsRequest(items=payload.items, send_to_kitchen_immediately=payload.send_to_kitchen_immediately),
                        current_user=current_user,
                        idempotency=idempotency,
                    )
                    await idempotency.save_response(current_user.id, delegated, status_code=201)
                    return delegated
                else:
                    loaded = await load_order_full(db, existing_order_id)
                    if not loaded:
                        raise HTTPException(status_code=404, detail="Buyurtma topilmadi")
                    existing_resp = build_order_response(loaded)
                    await idempotency.save_response(current_user.id, existing_resp, status_code=201)
                    return existing_resp
        else:
            # Takeaway va Delivery uchun avtomatik zal/manzil nomi
            if not hall_name:
                if norm_order_type == "delivery":
                    hall_name = "Yetkazib berish"
                elif norm_order_type == "takeaway":
                    hall_name = "Olib ketish"
                else:
                    hall_name = "Kassa"

        # 4. Buyurtma restaurant_id sini payload'dan emas, stoldan (yoki current_user dan) olish
        restaurant_id = table.restaurant_id if table else (current_user.restaurant_id or payload.restaurant_id or 1)

        # Restoran sozlamalarini olish (xizmat foizi)
        set_res = await db.execute(select(RestaurantSettings).where(RestaurantSettings.restaurant_id == restaurant_id))
        settings = set_res.scalar_one_or_none()
        service_fee_pct, fixed = initial_fees(norm_order_type, settings)
        delivery_mode = getattr(settings, 'delivery_fee_mode', 'none') if norm_order_type == 'delivery' else None
        if payload.delivery_fee is not None:
            delivery_mode = payload.delivery_fee.mode
            service_fee_pct, fixed = delivery_fee_values(delivery_mode, payload.delivery_fee.value)

        # Buyurtma raqami: avval TMP berib flush qilamiz, so'ng DB ID orqali noyob raqam (1.5.4)
        tmp_order_number = f"#TMP-{uuid.uuid4().hex[:6]}"

        # Delivery/takeaway da table_id=None
        resolved_table_id = table_id if table else None
        assigned_waiter_id = current_user.id
        if table and current_user.role != UserRole.WAITER:
            from app.core.table_assignment import open_accounts, owner_id
            assigned_waiter_id = owner_id(table, (await open_accounts(db, [table.id]))[table.id]) or current_user.id

        order = Order(
            order_number=tmp_order_number,
            restaurant_id=restaurant_id,
            table_id=resolved_table_id,
            waiter_id=assigned_waiter_id,
            order_type=norm_order_type,
            hall_name=hall_name,
            customer_name=payload.customer_name,
            customer_phone=payload.customer_phone,
            delivery_address=payload.delivery_address,
            kitchen_note=payload.kitchen_note,
            receipt_note=payload.receipt_note,
            service_fee_percent=service_fee_pct,
            service_fee_fixed=fixed,
            service_fee_takeaway_items=bool(getattr(settings, "service_fee_takeaway_items", False)),
            guest_count=guests_needed(payload.items),
            delivery_fee_mode=delivery_mode,
            status=OrderStatus.PENDING,
        )
        # 3. Order qo'shilgandagi flush IntegrityError bersa (unikal indeks poygasi):
        # rollback, mavjud ochiq buyurtmani qayta top va taomlarni unga waiter_add_items orqali qo'sh
        sqlite_serialized = serialized_sqlite_writer(db)
        try:
            if sqlite_serialized:
                # Another SQLite writer cannot race this INSERT. Avoid a redundant
                # SAVEPOINT/RELEASE pair; any constraint failure rolls back the whole
                # business transaction rather than continuing from a failed flush.
                db.add(order)
                await db.flush()
            else:
                async with db.begin_nested():
                    db.add(order)
                    await db.flush()
        except IntegrityError:
            if sqlite_serialized:
                raise
            if resolved_table_id:
                existing_order_id_res = await db.execute(
                    select(Order.id)
                    .where(
                        Order.table_id == resolved_table_id,
                        Order.is_paid == False,
                        Order.status.in_([
                            OrderStatus.PENDING,
                            OrderStatus.CONFIRMED,
                            OrderStatus.PREPARING,
                            OrderStatus.READY,
                            OrderStatus.SERVED,
                        ]),
                    )
                    .order_by(Order.created_at.desc())
                )
                existing_order_id = existing_order_id_res.scalars().first()
                if existing_order_id:
                    if payload.items:
                        delegated = await OrderItemService(db).waiter_add_items(
                            order_id=existing_order_id,
                            payload=WaiterAddItemsRequest(items=payload.items, send_to_kitchen_immediately=payload.send_to_kitchen_immediately),
                            current_user=current_user,
                            idempotency=idempotency,
                        )
                        await idempotency.save_response(current_user.id, delegated, status_code=201)
                        return delegated
                    else:
                        loaded = await load_order_full(db, existing_order_id)
                        if not loaded:
                            raise HTTPException(status_code=404, detail="Buyurtma topilmadi")
                        existing_resp = build_order_response(loaded)
                        await idempotency.save_response(current_user.id, existing_resp, status_code=201)
                        return existing_resp
            raise

        if table:
            table.assigned_waiter_id = (assigned_waiter_id if current_user.role == UserRole.WAITER
                                        or assigned_waiter_id != current_user.id else None)
            table.assigned_order_id = order.id
            table.assignment_expires_at = None
        order_number = f"#R{restaurant_id}-{order.id:04d}"
        order.order_number = order_number

        # Barcha taomlarni bitta SQL so'rovda olish (N+1 Query optimizatsiyasi 1.5.1)
        item_ids = [item_data.menu_item_id for item_data in payload.items]
        items_res = await db.execute(select(MenuItem).where(MenuItem.id.in_(item_ids)))
        menu_items_map = {mi.id: mi for mi in items_res.scalars().all()}

        subtotal = 0.0
        fee_items = []  # yangi qatorlar: xizmat haqi «С собой»siz hisoblanadi
        now_time_str = datetime.now().strftime("%H:%M")
        items_details = []

        for item_data in payload.items:
            menu_item = menu_items_map.get(item_data.menu_item_id)
            if not menu_item:
                raise HTTPException(
                    status_code=404,
                    detail=f"Taom #{item_data.menu_item_id} menuda topilmadi yoki mavjud emas",
                )
            # Stop-list tekshiruvi (1.5.2)
            if menu_item.is_deleted or not menu_item.is_available or menu_item.is_stop_list:
                raise HTTPException(
                    status_code=400,
                    detail=f"'{menu_item.name}' hozirda stop-listda (tugagan)",
                )

            tot_price = line_total(menu_item, item_data.quantity, item_data.weight)
            subtotal += tot_price

            order_item = OrderItem(
                added_by_user_id=current_user.id,
                added_by_name=current_user.full_name or current_user.username,
                order_id=order.id,
                menu_item_id=item_data.menu_item_id,
                name_snapshot=menu_item.name,
                **await category_history(db, menu_item),
                quantity=item_data.quantity,
                unit_price=menu_item.price,
                total_price=tot_price,
                special_note=item_data.special_note,
                portion_size=(item_data.portion_size or None),
                is_takeaway=bool(item_data.is_takeaway),
                guest_number=item_data.guest_number,
                weight=item_data.weight,
                item_time=now_time_str,
                sent_to_kitchen=False,
                sent_quantity=0,
            )
            db.add(order_item)
            fee_items.append(order_item)
            menu_item.total_ordered = (menu_item.total_ordered or 0) + item_data.quantity
            items_details.append({
                "name": menu_item.name,
                "quantity": item_data.quantity,
                "price": menu_item.price,
                "note": item_data.special_note,
                "size": item_data.portion_size,
                "item_time": now_time_str,
            })

        subtotal = money(subtotal)
        fee_amount = order_fee_amount(order, subtotal, service_fee_pct, items=fee_items)
        order.subtotal = subtotal
        order.service_fee_amount = fee_amount
        order.total = money_sum([subtotal, fee_amount])

        if current_user.commission_percent and current_user.commission_percent > 0:
            order.waiter_share_percent = current_user.commission_percent
            order.waiter_share_amount = subtotal * (current_user.commission_percent / 100.0)

        await db.flush()
        full_order = await load_order_full(db, order.id)
        if not full_order:
            full_order = order

        waiter_name = current_user.full_name or current_user.username
        if payload.send_to_kitchen_immediately and payload.items:
            await OrderKitchenService(db)._send_to_kitchen(order.id, False, current_user,
                IdempotencyHandler(None, '', db), finalize=False)
        order_resp = build_order_response(full_order, table.number if table else None, waiter_name)
        await idempotency.save_response(current_user.id, order_resp, status_code=201)
        await db.commit()
        release_committed_writer(db)
        if payload.send_to_kitchen_immediately:
            wake_printer_worker()
        order_dict = order_resp.model_dump() if hasattr(order_resp, "model_dump") else order_resp.dict()

        ws_payload = {
            "type": "new_order",
            "order_id": order.id,
            "order_number": order.order_number,
            "table_id": order.table_id,
            "table_number": table.number if table else None,
            "room": hall_name,
            "waiter_id": current_user.id,
            "waiter_name": waiter_name,
            "order_type": order.order_type,
            "subtotal": subtotal,
            "service_fee_percent": service_fee_pct,
            "total": order.total,
            "items": items_details,
            "created_at": datetime.now(timezone.utc).isoformat(),
            "order": order_dict,
        }
        await manager.broadcast_to_roles(restaurant_id, ["waiter", "admin", "chef", "cashier", "developer"], ws_payload)

        return order_resp
