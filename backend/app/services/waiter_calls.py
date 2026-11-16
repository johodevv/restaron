"""Request-scoped orders operations. HTTP dependencies are resolved by the router."""
from datetime import datetime, timezone
from fastapi import HTTPException
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from sqlalchemy.orm import selectinload
from app.models.order import Order, OrderStatus, CallStatus
from app.models.table import Table
from app.models.user import User
from app.models.restaurant import RestaurantSettings
from app.models.notification import Notification, NotificationType, NotificationTarget
from app.schemas.order import CallWaiterRequest, WaiterCallResponse
from app.core.sms_telegram import send_telegram_alert
from app.websockets.manager import manager
from app.services.orders_support import (
    _finish_table_calls,
    create_bg_task,
    create_notification,
)


class WaiterCallService:
    def __init__(self, db: AsyncSession | None = None):
        self.db = db

    async def call_waiter(self, payload: CallWaiterRequest):
        """Mijoz stolidan ofitsiantni chaqiradi (rate-limit va spam himoyasi bilan)"""
        db = self.db
        # Serialize call creation/resolution for this table across PostgreSQL workers.
        # SQLite write requests already hold BEGIN IMMEDIATE.
        result = await db.execute(select(Table).where(Table.id == payload.table_id).with_for_update())
        table = result.scalar_one_or_none()
        if not table or not table.is_active:
            raise HTTPException(status_code=404, detail="Stol topilmadi yoki faol emas")

        if not payload.qr_token or payload.qr_token != table.qr_token:
            raise HTTPException(403, "Ofitsiant chaqirish uchun stol QR kodini oching")

        set_res = await db.execute(select(RestaurantSettings).where(RestaurantSettings.restaurant_id == table.restaurant_id))
        settings = set_res.scalar_one_or_none()
        if settings and not settings.allow_call_waiter:
            raise HTTPException(status_code=400, detail="Ushbu restoranda ofitsiant chaqirish xizmati faol emas")

        # Ushbu stolda faol buyurtma bormi?
        order_res = await db.execute(
            select(Order)
            .where(
                Order.table_id == table.id,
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
        active_order = order_res.scalars().first()

        pending_notification = await db.scalar(select(Notification).where(
            Notification.restaurant_id == table.restaurant_id,
            Notification.type == NotificationType.CALL_WAITER,
            Notification.is_read == False,
            Notification.data["table_id"].as_integer() == table.id,
        ).order_by(Notification.id.desc()).limit(1))
        if pending_notification:
            return {"success": True, "call_id": pending_notification.id,
                    "message": f"Stol #{table.number} uchun ofitsiant allaqachon chaqirilgan"}

        # Agar bu stol uchun chaqiruv allaqachon kutish holatida bo'lsa, spam bildirishnoma yaratmaslik
        if active_order and active_order.call_waiter and active_order.call_status == CallStatus.PENDING:
            return {
                "success": True,
                "message": f"Stol #{table.number} uchun ofitsiant allaqachon chaqirilgan. Xodim tez orada stolingizga keladi.",
                "notification_id": None,
            }

        assigned_waiter_id = None
        if active_order:
            active_order.call_waiter = True
            active_order.call_status = CallStatus.PENDING
            active_order.call_note = payload.note
            assigned_waiter_id = active_order.waiter_id

        # Bildirishnoma DB da saqlanadi
        notif = await create_notification(
            db=db,
            restaurant_id=table.restaurant_id,
            ntype=NotificationType.CALL_WAITER,
            title=f"Ofitsiant chaqirildi — Stol #{table.number}",
            message=payload.note or f"Stol #{table.number} da ofitsiant yordami so'ralmoqda",
            target=NotificationTarget.WAITER,
            data={
                "table_id": table.id,
                "table_number": table.number,
                "room": table.room,
                "note": payload.note,
                "order_id": active_order.id if active_order else None,
            },
            user_id=assigned_waiter_id,
        )
        await db.flush()
        await db.commit()

        # Real-time WebSocket xabari
        call_msg = {
            "id": notif.id,
            "type": "call_waiter",
            "table_id": table.id,
            "table_number": table.number,
            "room": table.room,
            "note": payload.note or "Ofitsiant yordami kerak",
            "order_id": active_order.id if active_order else None,
            "created_at": datetime.now(timezone.utc).isoformat(),
            "timestamp": datetime.now(timezone.utc).isoformat(),
        }
        await manager.broadcast_to_roles(table.restaurant_id, ["waiter", "admin"], call_msg)

        # Telegram orqali xodimlar guruhiga bildirishnoma
        set_res = await db.execute(select(RestaurantSettings).where(RestaurantSettings.restaurant_id == table.restaurant_id))
        settings = set_res.scalar_one_or_none()
        if settings and settings.enable_telegram_notifications and settings.telegram_bot_token and settings.telegram_chat_id:
            tg_text = (
                f"🔔 <b>Ofitsiant chaqirildi!</b>\n"
                f"📍 <b>Joy:</b> {table.room or 'Zal'} — Stol #{table.number}\n"
                f"💬 <b>Izoh:</b> {payload.note or 'Yordam kerak'}\n"
                f"⏰ <b>Vaqt:</b> {datetime.now().strftime('%H:%M')}"
            )
            create_bg_task(send_telegram_alert(settings.telegram_bot_token, settings.telegram_chat_id, tg_text))


        # Mijozga qabul qilinganligi xabari
        await manager.broadcast_to_table(
            table.restaurant_id,
            table.id,
            {
                "type": "waiter_called",
                "message": "Ofitsiantga xabar berildi, tez orada yetib keladi!",
            },
        )

        return {"success": True, "call_id": notif.id, "message": f"Stol #{table.number} uchun ofitsiant chaqirildi"}

    async def list_waiter_calls(self, restaurant_id: int, current_user: User=None):
        """Ofitsiant va Admin uchun barcha faol (o'qilmagan / yakunlanmagan) chaqiruvlar"""
        db = self.db
        notif_res = await db.execute(
            select(Notification)
            .where(
                Notification.restaurant_id == restaurant_id,
                Notification.type == NotificationType.CALL_WAITER,
                Notification.is_read == False,
            )
            .order_by(Notification.created_at.desc())
        )
        notifications = notif_res.scalars().all()

        calls = []
        seen_table_ids = set()

        for n in notifications:
            data = n.data or {}
            table_id = data.get("table_id")
            if table_id and table_id in seen_table_ids:
                continue
            table_number = data.get("table_number")
            room = data.get("room")
            note = data.get("note") or n.message
            order_id = data.get("order_id")

            if not table_number and table_id:
                t_res = await db.execute(select(Table).where(Table.id == table_id))
                t = t_res.scalar_one_or_none()
                if t:
                    table_number = t.number
                    room = t.room

            calls.append(
                WaiterCallResponse(
                    id=n.id,
                    type="call_waiter",
                    table_id=table_id or 0,
                    table_number=table_number or 0,
                    room=room,
                    note=note,
                    order_id=order_id,
                    created_at=n.created_at,
                    is_resolved=False,
                )
            )
            if table_id:
                seen_table_ids.add(table_id)

        # Shuningdek order.call_waiter == True bo'lgan lekin yuqorida chiqmagan bo'lsa
        order_res = await db.execute(
            select(Order)
            .options(selectinload(Order.table))
            .where(
                Order.restaurant_id == restaurant_id,
                Order.call_waiter == True,
                Order.status.in_([
                    OrderStatus.PENDING,
                    OrderStatus.CONFIRMED,
                    OrderStatus.PREPARING,
                    OrderStatus.READY,
                    OrderStatus.SERVED,
                ]),
            )
        )
        call_orders = order_res.scalars().all()
        for o in call_orders:
            if o.table_id not in seen_table_ids:
                calls.append(
                    WaiterCallResponse(
                        # Negative order IDs cannot collide with notification IDs.
                        id=-o.id,
                        type="call_waiter",
                        table_id=o.table_id,
                        table_number=o.table.number if o.table else o.table_id,
                        room=o.table.room if o.table else None,
                        note=o.call_note or "Ofitsiant yordami kerak",
                        order_id=o.id,
                        created_at=o.updated_at or o.created_at,
                        is_resolved=False,
                    )
                )
                seen_table_ids.add(o.table_id)

        return calls

    async def resolve_waiter_call(self, call_id: int, current_user: User=None):
        """Ofitsiant yoki Admin chaqiruv bo'yicha mijozga xizmat ko'rsatganini tasdiqlaydi"""
        db = self.db
        notif = await db.scalar(select(Notification).where(
            Notification.id == call_id, Notification.type == NotificationType.CALL_WAITER,
        )) if call_id > 0 else None
        order = None
        if notif is not None:
            table_id = (notif.data or {}).get("table_id")
            restaurant_id = notif.restaurant_id
        else:
            # Support IDs emitted by old clients as well as the unambiguous new IDs.
            order_id = -call_id if call_id < 0 else call_id - 100000 if call_id > 100000 else call_id
            order = await db.scalar(select(Order).where(Order.id == order_id))
            if order is None:
                raise HTTPException(404, "Chaqiruv topilmadi")
            table_id, restaurant_id = order.table_id, order.restaurant_id
        table = await db.scalar(select(Table).where(
            Table.id == table_id, Table.restaurant_id == restaurant_id,
        ).with_for_update())
        if table is None:
            raise HTTPException(404, "Chaqiruv stoli topilmadi")

        if notif is not None:
            await db.refresh(notif)
            if notif.is_read:
                # A retry of an old call must never acknowledge a newer call.
                return {"success": True, "already_resolved": True, "message": "Chaqiruv avval yakunlangan"}
        else:
            await db.refresh(order)
            if not order.call_waiter:
                return {"success": True, "already_resolved": True, "message": "Chaqiruv avval yakunlangan"}
            newer_call = await db.scalar(select(Notification.id).where(
                Notification.restaurant_id == restaurant_id,
                Notification.type == NotificationType.CALL_WAITER,
                Notification.is_read == False,
                Notification.data["table_id"].as_integer() == table_id,
            ).limit(1))
            if newer_call is not None:
                raise HTTPException(409, "Chaqiruv yangilangan. Ro'yxatni yangilab, qayta qabul qiling")

        resolved_ids = await _finish_table_calls(db, restaurant_id, table_id)
        table_num = table.number

        await db.flush()
        await db.commit()

        waiter_display = current_user.full_name or current_user.username
        await manager.broadcast_to_roles(
            restaurant_id,
            ["waiter", "admin"],
            {
                "type": "call_completed",
                "call_id": call_id,
                "resolved_call_ids": resolved_ids,
                "table_id": table_id,
                "table_number": table_num,
                "waiter_name": waiter_display,
                "message": f"Stol #{table_num or ''} chaqiruvi {waiter_display} tomonidan yakunlandi",
            },
        )

        return {"success": True, "message": "Chaqiruv yakunlandi"}

    async def complete_waiter_call(self, order_id: int, current_user: User=None):
        """Ofitsiant chaqiruv bo'yicha mijoz oldiga bordi va yordam berdi"""
        db = self.db
        result = await db.execute(
            select(Order).options(selectinload(Order.table)).where(Order.id == order_id)
        )
        order = result.scalar_one_or_none()
        if not order:
            raise HTTPException(status_code=404, detail="Buyurtma topilmadi")

        await db.execute(select(Table.id).where(Table.id == order.table_id).with_for_update())
        resolved_ids = await _finish_table_calls(db, order.restaurant_id, order.table_id)

        await db.flush()
        await db.commit()

        table_num = order.table.number if order.table else order.table_id

        await manager.broadcast_to_roles(
            order.restaurant_id,
            ["waiter", "admin"],
            {
                "type": "call_completed",
                "order_id": order.id,
                "resolved_call_ids": resolved_ids,
                "table_id": order.table_id,
                "table_number": table_num,
                "waiter_name": current_user.full_name or current_user.username,
            },
        )

        return {"success": True, "message": "Chaqiruv yakunlandi"}
