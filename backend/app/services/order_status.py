"""Request-scoped orders operations. HTTP dependencies are resolved by the router."""
from app.services.kitchen_dispatch import KitchenDispatchService
from datetime import datetime, timezone
from fastapi import HTTPException
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func
from sqlalchemy.orm import selectinload
from typing import Optional
from app.core.transactions import lock_rows
from app.core.kitchen_permissions import kitchen_sent_quantity, require_kitchen_admin
from app.core.cancel_reasons import resolve_cancel_reason
from app.models.order import Order, OrderItem, OrderStatus, CallStatus
from app.models.table import TableStatus
from app.models.user import User, UserRole
from app.models.restaurant import RestaurantSettings
from app.models.notification import NotificationType, NotificationTarget
from app.schemas.order import OrderStatusUpdate, OrderDeliverRequest, PrepareItemRequest
from app.core.printer_queue import wake_printer_worker
from app.websockets.manager import manager
from app.services.orders_support import (
    build_order_response,
    create_notification,
    load_order_full,
)


class OrderStatusService:
    def __init__(self, db: AsyncSession):
        self.db = db

    async def deliver_order(
        self,
        order_id: int,
        payload: Optional[OrderDeliverRequest] = None,
        current_user: User = None,
    ):
        """
        Ofitsiant buyurtma qilingan mahsulotni olib borib bergandan keyin
        'Yetkazib berdim' tugmasini bosadi.
        - Status SERVED ga o'tadi
        - served_at vaqti saqlanadi
        - Agar ofitsiant belgilanmagan bo'lsa, hozirgi ofitsiant belgilanadi
        - Adminga bildirishnoma yuboriladi (DB + WebSocket)
        - Oshpaz, boshqa ofitsiantlar va mijozga WebSocket xabari uzatiladi
        """
        db = self.db
        await lock_rows(db, Order, [order_id])
        order = await load_order_full(db, order_id)
        if not order:
            raise HTTPException(status_code=404, detail="Buyurtma topilmadi")

        if order.status == OrderStatus.SERVED or order.served_at is not None:
            raise HTTPException(status_code=400, detail="Bu buyurtma allaqachon yetkazib berilgan")

        if (order.is_paid or order.status == OrderStatus.PAID) and order.ready_at is None:
            raise HTTPException(409, "Oldindan to'langan taomni tayyor bo'lgach yetkazib bering")

        if order.status == OrderStatus.CANCELLED:
            raise HTTPException(status_code=400, detail="Bekor qilingan buyurtmani yetkazib bo'lmaydi")

        now = datetime.now(timezone.utc)
        old_status = order.status
        if not order.is_paid:
            order.status = OrderStatus.SERVED
        order.served_at = now

        # Agar ofitsiant tayinlanmagan bo'lsa, yetkazib bergan xodim tayinlanadi
        if not order.waiter_id and current_user.role == UserRole.WAITER:
            order.waiter_id = current_user.id

        # Agar stolda chaqiruv bo'lsa, yakunlangan deb belgilanadi
        if order.call_waiter:
            order.call_waiter = False
            order.call_status = CallStatus.COMPLETED

        waiter_display = current_user.full_name or current_user.username
        table_num = order.table.number if order.table else order.table_id

        # 1. Adminga bildirishnoma yaratish (DB)
        await create_notification(
            db=db,
            restaurant_id=order.restaurant_id,
            ntype=NotificationType.ORDER_DELIVERED,
            title=f"Yetkazib berildi — Stol #{table_num}",
            message=f"Ofitsiant {waiter_display} {order.order_number} buyurtmani stolga yetkazib berdi.",
            target=NotificationTarget.ADMIN,
            data={
                "order_id": order.id,
                "order_number": order.order_number,
                "table_id": order.table_id,
                "table_number": table_num,
                "waiter_id": current_user.id,
                "waiter_name": waiter_display,
                "served_at": now.isoformat(),
                "note": payload.note if payload else None,
            },
        )

        await db.flush()
        await db.commit()

        # 2. Real-time WebSocket: Adminga va xodimlarga
        delivered_event = {
            "type": "order_delivered",
            "order_id": order.id,
            "order_number": order.order_number,
            "table_id": order.table_id,
            "table_number": table_num,
            "waiter_id": current_user.id,
            "waiter_name": waiter_display,
            "status": order.status,
            "served_at": now.isoformat(),
            "note": payload.note if payload else None,
            "message": f"{order.order_number} stolga yetkazildi ({waiter_display})",
        }
        await manager.broadcast_to_roles(order.restaurant_id, ["admin", "chef", "waiter", "cashier", "developer"], delivered_event)

        # 3. Real-time WebSocket: Mijoz stoliga
        await manager.broadcast_to_table(
            order.restaurant_id,
            order.table_id,
            {
                "type": "order_delivered",
                "order_id": order.id,
                "order_number": order.order_number,
                "status": "served",
                "title": "Taomingiz yetkazib berildi! 🍽️",
                "message": "Ofitsiant taomingizni yetkazib berdi. Yoqimli ishtaha!",
            },
        )

        order = await load_order_full(db, order.id) or order
        return build_order_response(order, table_num, waiter_display)

    async def update_order_status(
        self,
        order_id: int,
        payload: OrderStatusUpdate,
        current_user: User = None,
    ):
        db = self.db
        await lock_rows(db, Order, [order_id])
        if payload.status == OrderStatus.PAID:
            raise HTTPException(
                status_code=400,
                detail="To'lov faqat /checkout orqali qabul qilinadi",
            )

        order = await load_order_full(db, order_id)
        if not order:
            raise HTTPException(status_code=404, detail="Buyurtma topilmadi")

        if order.status in (OrderStatus.PAID, OrderStatus.CANCELLED) or order.is_paid:
            raise HTTPException(
                status_code=400,
                detail=f"Buyurtma allaqachon {order.status.value} holatida, uni o'zgartirib bo'lmaydi",
            )

        user_role = current_user.role.value if hasattr(current_user.role, "value") else str(current_user.role)
        ALLOWED_STATUSES_BY_ROLE = {
            "chef": {OrderStatus.PREPARING, OrderStatus.READY},
            "waiter": {OrderStatus.CONFIRMED, OrderStatus.SERVED},
            "admin": {OrderStatus.CONFIRMED, OrderStatus.PREPARING, OrderStatus.READY, OrderStatus.SERVED, OrderStatus.CANCELLED},
            "developer": {OrderStatus.CONFIRMED, OrderStatus.PREPARING, OrderStatus.READY, OrderStatus.SERVED, OrderStatus.CANCELLED},
            "cashier": {OrderStatus.CONFIRMED, OrderStatus.PREPARING, OrderStatus.READY, OrderStatus.SERVED, OrderStatus.CANCELLED},
        }
        allowed_for_user = ALLOWED_STATUSES_BY_ROLE.get(user_role, set())
        if payload.status not in allowed_for_user:
            raise HTTPException(
                status_code=403,
                detail=f"Sizning rolingiz ({user_role}) ushbu statusga ({payload.status.value}) o'zgartirish huquqiga ega emas",
            )

        cancel_reason = None
        if payload.status == OrderStatus.CANCELLED:
            # O11: pul yozilgan hisob (avans va h.k.) bekor qilinsa, pul hech qayerda ko'rinmay qoladi.
            if any(getattr(order, name, 0) for name in ('cash_amount', 'card_amount', 'click_amount', 'debt_amount', 'advance_amount')):
                raise HTTPException(409, 'Hisobda to‘lov yozuvi bor (avans yoki oldingi to‘lov). Bekor qilishdan oldin kassir tekshirsin')
            if any(kitchen_sent_quantity(item) for item in order.items):
                require_kitchen_admin(current_user)
            cancel_reason = await resolve_cancel_reason(db, order.restaurant_id, payload.reason_id, payload.note)

        old_status = order.status
        order.status = payload.status
        now = datetime.now(timezone.utc)
        table_num = order.table.number if order.table else order.table_id

        status_broadcast_tasks = []

        # Vaqtlarni yangilash
        if payload.status == OrderStatus.CONFIRMED:
            order.confirmed_at = now
        elif payload.status == OrderStatus.PREPARING:
            order.preparing_at = now
            # Mijoz stoliga xabar (commit'dan keyin yuboriladi)
            status_broadcast_tasks.append(
                lambda: manager.broadcast_to_table(
                    order.restaurant_id,
                    order.table_id,
                    {
                        "type": "order_status",
                        "order_id": order.id,
                        "status": "preparing",
                        "message": "Oshpaz taomingizni tayyorlashni boshladi 👨‍🍳",
                    },
                )
            )
        elif payload.status == OrderStatus.READY:
            order.ready_at = now
            # Oshpaz 'Tayyor' tugmasini bosdi -> Ofitsiant va Adminga bildirishnoma
            await create_notification(
                db=db,
                restaurant_id=order.restaurant_id,
                ntype=NotificationType.ORDER_READY,
                title=f"Ovqat tayyor — Stol #{table_num}",
                message=f"{order.order_number} buyurtmasi tayyor bo'ldi. Stol #{table_num} ga olib boring!",
                target=NotificationTarget.WAITER,
                data={
                    "order_id": order.id,
                    "order_number": order.order_number,
                    "table_id": order.table_id,
                    "table_number": table_num,
                    "waiter_id": order.waiter_id,
                },
                user_id=order.waiter_id,
            )

            ready_msg = {
                "type": "order_ready",
                "order_id": order.id,
                "order_number": order.order_number,
                "table_id": order.table_id,
                "table_number": table_num,
                "waiter_id": order.waiter_id,
                "title": f"Ovqat tayyor! Stol #{table_num}",
                "message": f"{order.order_number} buyurtmasi tayyor. Mijozga yetkazing!",
            }

            # One event per staff connection, including the assigned waiter.
            status_broadcast_tasks.append(
                lambda: manager.broadcast_to_roles(order.restaurant_id, ["waiter", "admin", "cashier", "chef", "developer"], ready_msg)
            )

            # Mijoz stoliga (commit'dan keyin)
            status_broadcast_tasks.append(
                lambda: manager.broadcast_to_table(
                    order.restaurant_id,
                    order.table_id,
                    {
                        "type": "order_ready",
                        "order_id": order.id,
                        "status": "ready",
                        "message": "Taomingiz tayyor bo'ldi, ofitsiant yo'lda! 🚀",
                    },
                )
            )

        elif payload.status == OrderStatus.SERVED:
            order.served_at = now
            # Yetkazildi xabari
            await create_notification(
                db=db,
                restaurant_id=order.restaurant_id,
                ntype=NotificationType.ORDER_DELIVERED,
                title=f"Yetkazib berildi — Stol #{table_num}",
                message=f"{order.order_number} buyurtma stolga yetkazildi.",
                target=NotificationTarget.ADMIN,
                data={"order_id": order.id, "table_id": order.table_id, "table_number": table_num},
            )
        elif payload.status == OrderStatus.CANCELLED:
            sent_items = [i for i in (order.items or []) if kitchen_sent_quantity(i) > 0]
            sent_items_count = len(sent_items)
            cancelled_lines = [{
                "dish_name": i.name_snapshot or (i.menu_item.name if i.menu_item else "Taom"),
                "quantity": i.quantity, "sent_qty": kitchen_sent_quantity(i), "amount": round(i.total_price or 0.0, 2),
            } for i in (order.items or [])]

            for item in sent_items:
                KitchenDispatchService.reduce_dispatched_quantity(item, kitchen_sent_quantity(item))

            from app.core.audit import log_audit_event
            await log_audit_event(
                db=db,
                restaurant_id=order.restaurant_id,
                action="order_cancelled",
                user=current_user,
                entity_type="order",
                entity_id=order.id,
                details={
                    "order_id": order.id,
                    "order_number": order.order_number,
                    "note": cancel_reason["comment"],
                    "sent_items": sent_items_count,
                    "items": cancelled_lines,
                    "amount": round(order.total or 0.0, 2),
                    "table": table_num,
                    **cancel_reason,
                },
            )

            if order.table_id:
                other_orders_res = await db.execute(
                    select(func.count(Order.id)).where(
                        Order.table_id == order.table_id,
                        Order.id != order.id,
                        Order.is_paid == False,
                        Order.status != OrderStatus.CANCELLED,
                    )
                )
                remaining = other_orders_res.scalar() or 0
                if remaining == 0 and order.table:
                    order.table.status = TableStatus.AVAILABLE

        # Umumiy status o'zgarishi haqida adminga bildirishnoma
        await create_notification(
            db=db,
            restaurant_id=order.restaurant_id,
            ntype=NotificationType.ORDER_STATUS_CHANGED,
            title="Buyurtma holati o'zgardi",
            message=f"{order.order_number}: {old_status} → {payload.status}",
            target=NotificationTarget.ADMIN,
            data={"order_id": order.id, "old_status": old_status, "new_status": payload.status},
        )

        await db.flush()
        await db.commit()
        wake_printer_worker()

        for task_fn in status_broadcast_tasks:
            await task_fn()

        # WebSocket orqali status yangilanishini tarqatish
        await manager.broadcast_to_restaurant(
            order.restaurant_id,
            {
                "type": "order_status_updated",
                "order_id": order.id,
                "order_number": order.order_number,
                "old_status": old_status,
                "new_status": payload.status,
                "table_id": order.table_id,
                "table_number": table_num,
            },
        )

        order = await load_order_full(db, order.id) or order
        return build_order_response(order)

    async def mark_item_prepared(
        self,
        order_id: int,
        item_id: int,
        payload: PrepareItemRequest,
        current_user: User = None,
    ):
        db = self.db
        await lock_rows(db, Order, [order_id])
        order = await db.scalar(select(Order).where(Order.id == order_id))
        if not order:
            raise HTTPException(404, "Buyurtma topilmadi")
        if order.status == OrderStatus.CANCELLED:
            raise HTTPException(409, "Yopilgan buyurtmani tayyorlab bo'lmaydi")
        settings = await db.scalar(select(RestaurantSettings).where(RestaurantSettings.restaurant_id == order.restaurant_id))
        if current_user.role == 'chef' and not getattr(settings, 'enable_chef_kds', False):
            raise HTTPException(403, "Oshpaz ekrani admin tomonidan o'chirilgan")
        result = await db.execute(
            select(OrderItem).where(OrderItem.id == item_id, OrderItem.order_id == order_id)
        )
        item = result.scalar_one_or_none()
        if not item:
            raise HTTPException(status_code=404, detail="Element topilmadi")

        if not item.sent_quantity:
            raise HTTPException(409, "Bu taom hali oshxonaga yuborilmagan")
        if payload.expected_sent_quantity is not None and payload.expected_sent_quantity != item.sent_quantity:
            raise HTTPException(409, 'Taom soni o‘zgargan. Oshpaz ekranini yangilang')
        item.prepared_quantity = item.sent_quantity
        item.is_prepared = True
        item.prepared_at = datetime.now(timezone.utc)

        # Buyurtmadagi barcha elementlar tayyormi?
        all_result = await db.execute(
            select(OrderItem).where(OrderItem.order_id == order_id)
        )
        all_items = all_result.scalars().all()

        all_ready = all((i.prepared_quantity or 0) >= i.quantity and (i.sent_quantity or 0) >= i.quantity for i in all_items)
        order_ready_now = False

        if all_ready:
            order_result = await db.execute(
                select(Order)
                .options(selectinload(Order.table), selectinload(Order.waiter))
                .where(Order.id == order_id)
            )
            order = order_result.scalar_one_or_none()
            if order and not order.ready_at and (order.is_paid or order.status in [OrderStatus.PENDING, OrderStatus.CONFIRMED, OrderStatus.PREPARING]):
                if not order.is_paid:
                    order.status = OrderStatus.READY
                order.ready_at = datetime.now(timezone.utc)
                order_ready_now = True

                table_num = order.table.number if order.table else order.table_id

                # Bildirishnoma DB
                await create_notification(
                    db=db,
                    restaurant_id=order.restaurant_id,
                    ntype=NotificationType.ORDER_READY,
                    title=f"Barcha taomlar tayyor — Stol #{table_num}",
                    message=f"{order.order_number} ning barcha taomlari tayyor. Stol #{table_num} ga yetkazing!",
                    target=NotificationTarget.WAITER,
                    data={
                        "order_id": order.id,
                        "order_number": order.order_number,
                        "table_id": order.table_id,
                        "table_number": table_num,
                        "waiter_id": order.waiter_id,
                    },
                    user_id=order.waiter_id,
                )

                ready_msg = {
                    "type": "order_ready",
                    "order_id": order.id,
                    "order_number": order.order_number,
                    "table_id": order.table_id,
                    "table_number": table_num,
                    "waiter_id": order.waiter_id,
                    "title": f"Barcha taomlar tayyor! Stol #{table_num}",
                    "message": f"{order.order_number} to'liq tayyor bo'ldi. Olib boring!",
                }
        await db.flush()
        await db.commit()

        if order_ready_now:
            await manager.broadcast_to_roles(order.restaurant_id, ["waiter", "admin", "cashier", "chef", "developer"], ready_msg)

            await manager.broadcast_to_table(
                order.restaurant_id,
                order.table_id,
                {
                    "type": "order_ready",
                    "order_id": order.id,
                    "status": "ready",
                    "message": "Barcha taomlaringiz tayyor bo'ldi! Ofitsiant yo'lda.",
                },
            )
        return {
            "success": True,
            "item_id": item_id,
            "is_prepared": True,
            "order_ready": order_ready_now,
        }
