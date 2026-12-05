"""Request-scoped orders operations. HTTP dependencies are resolved by the router."""
from app.services.kitchen_dispatch import KitchenDispatchService
from datetime import datetime, timezone
from app.core.portions import portion
from fastapi import HTTPException
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func
from sqlalchemy.orm import selectinload
from app.services.order_pricing import line_total
from app.services.item_history import category_history
from app.core.database import release_committed_writer
from app.core.transactions import lock_rows
from app.core.kitchen_permissions import kitchen_sent_quantity, require_kitchen_item_editor
from app.core.kitchen_cancellations import record_kitchen_cancellation, notify_kitchen_cancellation
from app.core.cancel_reasons import cut_amount, resolve_cancel_reason
from app.core.precheck import ensure_not_prechecked
from app.core.guests import grow_guest_count, guests_needed
from app.models.order import Order, OrderItem, OrderStatus
from app.models.menu import MenuItem
from app.models.table import TableStatus
from app.models.user import User
from app.models.restaurant import RestaurantSettings
from app.schemas.order import WaiterAddItemsRequest, UpdateItemQtyRequest, UpdateItemDeltaRequest, UpdateItemSizeRequest, UpdateItemTakeawayRequest, UpdateItemNoteRequest, UpdateGuestCountRequest, MoveItemGuestRequest, UpdateItemWeightRequest, OrderNoteUpdate
from app.core.printer_queue import wake_printer_worker
from app.websockets.manager import manager
from app.core.idempotency import IdempotencyHandler
from app.services.orders_support import (
    build_order_response,
    load_order_full,
    recalc_order_totals,
)

from app.services.order_kitchen import OrderKitchenService


class OrderItemService:
    def __init__(self, db: AsyncSession):
        self.db = db

    async def waiter_add_items(
        self,
        order_id: int,
        payload: WaiterAddItemsRequest,
        current_user: User = None,
        idempotency: IdempotencyHandler = None,
    ):
        """Ofitsiant faol buyurtmaga qo'shimcha taomlar qo'shadi"""
        db = self.db
        cached = await idempotency.get_cached_response(current_user.id)
        if cached is not None:
            return cached

        # 1. Buyurtma qatorini qulflash (race condition oldini olish)
        await lock_rows(db, Order, [order_id])

        order = await load_order_full(db, order_id)
        if not order:
            raise HTTPException(status_code=404, detail="Buyurtma topilmadi")

        if order.is_paid or order.status in [OrderStatus.PAID, OrderStatus.CANCELLED]:
            raise HTTPException(status_code=400, detail="Ushbu buyurtma yopilgan yoki bekor qilingan")
        ensure_not_prechecked(order)

        # Barcha taomlarni bitta SQL so'rovda olish (1.5.1)
        item_ids = [item_data.menu_item_id for item_data in payload.items]
        items_res = await db.execute(select(MenuItem).where(MenuItem.id.in_(item_ids)))
        menu_items_map = {mi.id: mi for mi in items_res.scalars().all()}

        now_time_str = datetime.now().strftime("%H:%M")
        new_subtotal = order.subtotal or 0.0
        added_details = []
        grow_guest_count(order, payload.items)

        for item_data in payload.items:
            menu_item = menu_items_map.get(item_data.menu_item_id)
            if not menu_item:
                raise HTTPException(status_code=404, detail="Taom topilmadi")

            # Stop-list tekshiruvi (1.5.2)
            if menu_item.is_deleted or not menu_item.is_available or menu_item.is_stop_list:
                raise HTTPException(400, f"'{menu_item.name}' hozirda stop-listda (tugagan)")

            # Bir xil taomlar alohida yangi qator bo'lib ko'paymasdan,
            # mavjud qatorning soni (quantity) oshiriladi.
            existing_line = next(
                (it for it in order.items if it.menu_item_id == item_data.menu_item_id
                 and (it.special_note or None) == (item_data.special_note or None)
                         and (it.portion_size or None) == (item_data.portion_size or None)
                         and bool(it.is_takeaway) == bool(item_data.is_takeaway)
                         and (it.guest_number or 1) == item_data.guest_number
                         and it.added_by_user_id == current_user.id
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
                    sent_to_kitchen_at=None,
                    sent_quantity=0,
                )
                order_item.menu_item = menu_item
                db.add(order_item)
                order.items.append(order_item)

            menu_item.total_ordered = (menu_item.total_ordered or 0) + item_data.quantity
            added_details.append({
                "name": menu_item.name,
                "quantity": item_data.quantity,
                "price": menu_item.price,
                "note": item_data.special_note,
                "size": item_data.portion_size,
                "item_time": now_time_str,
            })

        await recalc_order_totals(db, order)

        # The account's waiter sets the share rate; a helper's own rate must not replace it.
        if (order.waiter_id in (None, current_user.id) and current_user.commission_percent
                and current_user.commission_percent > 0):
            order.waiter_share_amount = (order.subtotal or 0.0) * (current_user.commission_percent / 100.0)

        await db.flush()
        if payload.send_to_kitchen_immediately:
            await OrderKitchenService(db)._send_to_kitchen(order_id, False, current_user,
                                   IdempotencyHandler(None, '', db), finalize=False)
        full_order = await load_order_full(db, order_id)
        if not full_order:
            full_order = order
        resp = build_order_response(full_order)
        await idempotency.save_response(current_user.id, resp)
        await db.commit()
        release_committed_writer(db)
        wake_printer_worker()
        resp_dict = resp.model_dump() if hasattr(resp, "model_dump") else resp.dict()
        rest_id = resp_dict.get("restaurant_id", 1)
        ord_id = resp_dict.get("id", order_id)
        ord_num = resp_dict.get("order_number", "")
        tbl_id = resp_dict.get("table_id")
        ord_tot = resp_dict.get("total", 0.0)
        ord_sub = resp_dict.get("subtotal", 0.0)
        table_num = resp_dict.get("table_number")

        await manager.broadcast_to_restaurant(rest_id, {
            "type": "order_updated",
            "order": resp_dict,
            "order_id": ord_id,
            "order_number": ord_num,
            "table_id": tbl_id,
            "table_number": table_num,
            "total": ord_tot,
            "subtotal": ord_sub,
            "added_items": added_details,
        })

        return resp

    async def update_item_quantity(
        self,
        order_id: int,
        item_id: int,
        payload: UpdateItemQtyRequest,
        current_user: User = None,
    ):
        db = self.db
        await lock_rows(db, Order, [order_id])

        order = await load_order_full(db, order_id)
        if not order:
            raise HTTPException(status_code=404, detail="Buyurtma topilmadi")

        if order.version != payload.expected_version:
            raise HTTPException(409, 'Hisob o‘zgargan. Yangilangan miqdorni tekshirib qayta saqlang')

        if order.status in (OrderStatus.PAID, OrderStatus.CANCELLED) or order.is_paid:
            raise HTTPException(status_code=400, detail="Yopilgan yoki bekor qilingan buyurtmani o'zgartirib bo'lmaydi")
        ensure_not_prechecked(order)

        cancellation_event = None
        order_item = next((it for it in order.items if it.id == item_id), None)
        if not order_item:
            raise HTTPException(status_code=404, detail="Taom topilmadi")

        if payload.quantity > order_item.quantity and (not order_item.menu_item or
                order_item.menu_item.is_deleted or not order_item.menu_item.is_available or order_item.menu_item.is_stop_list):
            raise HTTPException(400, "Bu taom hozir mavjud emas yoki stop-listda")

        # Oshxonaga ketgan taom tekshiruvi:
        sent_qty = kitchen_sent_quantity(order_item)
        if payload.quantity < sent_qty:
            require_kitchen_item_editor(current_user)
            reason = await resolve_cancel_reason(db, order.restaurant_id, payload.reason_id, payload.reason_comment)

            # Admin oshxonaga ketgan taom sonini kamaytirsa
            cancelled_qty = portion(sent_qty - payload.quantity)
            cancellation_event = await record_kitchen_cancellation(
                db=db,
                restaurant_id=order.restaurant_id,
                action="cancel_kitchen_item_qty",
                user=current_user,
                entity_type="order_item",
                entity_id=order_item.id,
                details={
                    "order_id": order.id,
                    "dish_name": order_item.menu_item.name if order_item.menu_item else "Taom",
                    "cancelled_qty": cancelled_qty,
                    "new_qty": payload.quantity,
                    "table": order.table.number if order.table else None,
                    "amount": cut_amount(order_item, cancelled_qty),
                    **reason,
                },
            )
            KitchenDispatchService.reduce_dispatched_quantity(order_item, cancelled_qty)
            order_item.sent_quantity = payload.quantity

        if payload.expected_amount is not None:
            if order_item.menu_item and order_item.menu_item.is_weighted:
                raise HTTPException(422, "Tortiladigan taom uchun tarozi oynasidan foydalaning")
            # The old size dialog stored a label without changing the bill.
            order_item.portion_size = None
        order_item.quantity = payload.quantity
        order_item.prepared_quantity = min(order_item.prepared_quantity or 0, payload.quantity)
        menu_item = order_item.menu_item
        if menu_item:
            order_item.total_price = line_total(
                menu_item, payload.quantity, order_item.weight, order_item.manual_price, order_item.unit_price
            )
        else:
            order_item.total_price = round((order_item.unit_price or 0.0) * payload.quantity, 2)

        if payload.expected_amount is not None and order_item.total_price != payload.expected_amount:
            raise HTTPException(409, "Hisoblangan summa o‘zgargan. Miqdor va narxni tekshiring")
        await recalc_order_totals(db, order)
        await db.flush()
        await db.commit()
        await notify_kitchen_cancellation(cancellation_event)
        wake_printer_worker()


        full_order = await load_order_full(db, order_id)
        if not full_order:
            full_order = order
        resp = build_order_response(full_order)
        resp_dict = resp.model_dump() if hasattr(resp, "model_dump") else resp.dict()
        rest_id = resp_dict.get("restaurant_id", 1)
        ord_id = resp_dict.get("id", order_id)
        tbl_id = resp_dict.get("table_id")
        tbl_num = resp_dict.get("table_number")
        tbl_status = "occupied"
        tbl_occ = True
        has_table = tbl_id is not None

        await manager.broadcast_to_restaurant(
            rest_id,
            {
                "type": "order_updated",
                "order": resp_dict,
                "order_id": ord_id,
            }
        )
        if has_table and tbl_id:
            await manager.broadcast_to_restaurant(
                rest_id,
                {
                    "type": "table_status_updated",
                    "table_id": tbl_id,
                    "table_number": tbl_num,
                    "status": tbl_status,
                    "is_occupied": tbl_occ,
                    "active_order_id": ord_id,
                }
            )

        return resp

    async def update_item_delta(
        self,
        order_id: int,
        item_id: int,
        payload: UpdateItemDeltaRequest,
        current_user: User = None,
        idempotency: IdempotencyHandler = None,
    ):
        """Taom sonini delta bo'yicha o'zgartirish (+1, -1 va h.k.). Agar natija <= 0 bo'lsa o'chiriladi."""
        db = self.db
        cached = await idempotency.get_cached_response(current_user.id)
        if cached is not None:
            return cached
        # 1. Buyurtma qatorini qulflash
        await lock_rows(db, Order, [order_id])

        order = await load_order_full(db, order_id)
        if not order:
            raise HTTPException(status_code=404, detail="Buyurtma topilmadi")

        if order.status in (OrderStatus.PAID, OrderStatus.CANCELLED) or order.is_paid:
            raise HTTPException(status_code=400, detail="Yopilgan yoki bekor qilingan buyurtmani o'zgartirib bo'lmaydi")
        ensure_not_prechecked(order)

        cancellation_event = None
        order_item = next((it for it in order.items if it.id == item_id), None)
        if not order_item:
            raise HTTPException(status_code=404, detail="Taom topilmadi")

        new_quantity = portion(order_item.quantity + payload.delta)
        if payload.unsent_only and new_quantity < kitchen_sent_quantity(order_item):
            raise HTTPException(409, 'Bu porsiya oshxonaga yuborilgan. Yuborilgan taomni buyurtma oynasidan bekor qiling')
        if payload.delta > 0 and (not order_item.menu_item or
                order_item.menu_item.is_deleted or not order_item.menu_item.is_available or order_item.menu_item.is_stop_list):
            raise HTTPException(400, "Bu taom hozir mavjud emas yoki stop-listda")

        # Natija 0 yoki undan kam bo'lsa -> delete_order_item mantiqi
        if new_quantity <= 0:
            if kitchen_sent_quantity(order_item):
                require_kitchen_item_editor(current_user)
                reason = await resolve_cancel_reason(db, order.restaurant_id, payload.reason_id, payload.reason_comment)

                cancelled_qty = kitchen_sent_quantity(order_item)
                cancellation_event = await record_kitchen_cancellation(
                    db=db,
                    restaurant_id=order.restaurant_id,
                    action="delete_kitchen_item",
                    user=current_user,
                    entity_type="order_item",
                    entity_id=order_item.id,
                    details={
                        "order_id": order.id,
                        "dish_name": order_item.menu_item.name if order_item.menu_item else "Taom",
                        "cancelled_qty": cancelled_qty,
                        "table": order.table.number if order.table else None,
                        "amount": cut_amount(order_item, cancelled_qty),
                        **reason,
                    },
                )
                KitchenDispatchService.reduce_dispatched_quantity(order_item, cancelled_qty)

            if order.items:
                order.items = [i for i in order.items if i.id != item_id]
            await db.delete(order_item)
            await db.flush()

            # Agar taom o'chirilgandan keyin buyurtmada boshqa taom qolmasa
            if not order.items:
                order.status = OrderStatus.CANCELLED
                if order.table:
                    other_open_res = await db.execute(
                        select(func.count(Order.id)).where(
                            Order.table_id == order.table_id,
                            Order.id != order.id,
                            Order.is_paid == False,
                            Order.status.notin_([OrderStatus.PAID, OrderStatus.CANCELLED]),
                        )
                    )
                    other_cnt = other_open_res.scalar() or 0
                    if other_cnt == 0:
                        order.table.status = TableStatus.AVAILABLE
                        order.table.is_occupied = False
        else:
            # new_quantity > 0: update_item_quantity mantiqi
            if new_quantity > 500:
                raise HTTPException(status_code=400, detail="Taom miqdori 500 dan oshishi mumkin emas")

            sent_qty = kitchen_sent_quantity(order_item)
            if new_quantity < sent_qty:
                require_kitchen_item_editor(current_user)
                reason = await resolve_cancel_reason(db, order.restaurant_id, payload.reason_id, payload.reason_comment)

                cancelled_qty = portion(sent_qty - new_quantity)
                cancellation_event = await record_kitchen_cancellation(
                    db=db,
                    restaurant_id=order.restaurant_id,
                    action="cancel_kitchen_item_qty",
                    user=current_user,
                    entity_type="order_item",
                    entity_id=order_item.id,
                    details={
                        "order_id": order.id,
                        "dish_name": order_item.menu_item.name if order_item.menu_item else "Taom",
                        "cancelled_qty": cancelled_qty,
                        "new_qty": new_quantity,
                        "table": order.table.number if order.table else None,
                        "amount": cut_amount(order_item, cancelled_qty),
                        **reason,
                    },
                )
                KitchenDispatchService.reduce_dispatched_quantity(order_item, cancelled_qty)
                order_item.sent_quantity = new_quantity

            order_item.quantity = new_quantity
            order_item.prepared_quantity = min(order_item.prepared_quantity or 0, new_quantity)
            menu_item = order_item.menu_item
            if menu_item:
                order_item.total_price = line_total(
                    menu_item, new_quantity, order_item.weight, order_item.manual_price, order_item.unit_price
                )
            else:
                order_item.total_price = round((order_item.unit_price or 0.0) * new_quantity, 2)

        await recalc_order_totals(db, order)
        await db.flush()
        full_order = await load_order_full(db, order_id) or order
        resp = build_order_response(full_order)
        await idempotency.save_response(current_user.id, resp)
        await db.commit()
        await notify_kitchen_cancellation(cancellation_event)
        wake_printer_worker()

        # expire_on_commit=False: the response already contains the committed state.
        resp_dict = resp.model_dump() if hasattr(resp, "model_dump") else resp.dict()
        rest_id = resp_dict.get("restaurant_id", 1)
        ord_id = resp_dict.get("id", order_id)
        tbl_id = resp_dict.get("table_id")
        tbl_num = resp_dict.get("table_number")
        has_table = tbl_id is not None

        await manager.broadcast_to_restaurant(
            rest_id,
            {
                "type": "order_updated",
                "order": resp_dict,
                "order_id": ord_id,
            }
        )
        if has_table and tbl_id and order.table:
            await manager.broadcast_to_restaurant(
                rest_id,
                {
                    "type": "table_status_updated",
                    "table_id": tbl_id,
                    "table_number": tbl_num,
                    "status": order.table.status.value if hasattr(order.table.status, "value") else str(order.table.status),
                    "is_occupied": order.table.status == TableStatus.OCCUPIED,
                    "active_order_id": ord_id if order.table.status == TableStatus.OCCUPIED else None,
                }
            )

        return resp

    async def update_item_weight(
        self,
        order_id: int,
        item_id: int,
        payload: UpdateItemWeightRequest,
        current_user: User = None,
    ):
        """Tortiladigan taom (baliq, go'sht) narxini belgilash.

        Ofitsiant oshxonaga yuborilgandan keyin ham tarozidagi yakuniy
        summa yoki og'irlikni tuzatadi. Summa berilsa og'irlik undan olinadi;
        faqat og'irlik berilsa summa hisoblanadi. Dona soni o'zgarmaydi.
        """
        db = self.db
        await lock_rows(db, Order, [order_id])
        item_res = await db.execute(
            select(OrderItem)
            .options(selectinload(OrderItem.menu_item))
            .where(OrderItem.id == item_id, OrderItem.order_id == order_id)
        )
        order_item = item_res.scalar_one_or_none()
        if not order_item:
            raise HTTPException(status_code=404, detail="Taom topilmadi")

        order = await load_order_full(db, order_id)
        if not order:
            raise HTTPException(status_code=404, detail="Buyurtma topilmadi")
        if order.is_paid or order.status in (OrderStatus.PAID, OrderStatus.CANCELLED):
            raise HTTPException(status_code=400, detail="Yopilgan buyurtmani o'zgartirib bo'lmaydi")
        ensure_not_prechecked(order)

        menu_item = order_item.menu_item
        if not menu_item:
            raise HTTPException(status_code=400, detail="Taom menyuda topilmadi")
        if not getattr(menu_item, "is_weighted", False):
            raise HTTPException(
                status_code=400,
                detail=f"\"{menu_item.name}\" tortiladigan taom emas. Uni admin panelda "
                       f"\"Tortiladigan taom\" deb belgilang.",
            )

        has_price = payload.price is not None
        has_weight = payload.weight is not None and payload.weight > 0
        if not has_price and not has_weight:
            raise HTTPException(
                status_code=400,
                detail="Summani yoki og'irlikni kiriting.",
            )

        old_total = order_item.total_price or 0
        old_weight = order_item.weight
        old_manual_price = order_item.manual_price
        was_sent = kitchen_sent_quantity(order_item) > 0
        unit_price = order_item.unit_price or 0.0
        qty = order_item.quantity or 1
        if unit_price <= 0:
            raise HTTPException(400, "Bir kilogramm yoki litr narxi belgilanmagan. Avval admin narxni tekshirsin.")
        # One input is authoritative. Derive the other, including for older clients
        # that send both fields; never retain an old weight with a new amount.
        order_item.manual_price = round(float(payload.price), 2) if has_price else None
        if has_price:
            order_item.weight = round(float(order_item.manual_price) / (unit_price * qty), 3)
        else:
            order_item.weight = payload.weight
        order_item.total_price = line_total(
            menu_item, order_item.quantity, order_item.weight, order_item.manual_price, order_item.unit_price
        )

        if was_sent and (old_total != order_item.total_price or old_weight != order_item.weight or old_manual_price != order_item.manual_price):
            from app.core.audit import log_audit_event
            await log_audit_event(db=db, restaurant_id=order.restaurant_id, action="edit_kitchen_item_price",
                user=current_user, entity_type="order_item", entity_id=order_item.id,
                details={"order_id": order.id, "old_total": old_total, "new_total": order_item.total_price,
                         "old_weight": old_weight, "new_weight": order_item.weight,
                         "quantity": order_item.quantity, "unit_price": unit_price,
                         "input": "price" if has_price else "weight"})

        await recalc_order_totals(db, order)
        await db.flush()
        await db.commit()
        full_order = await load_order_full(db, order_id) or order
        resp = build_order_response(full_order)
        resp_dict = resp.model_dump() if hasattr(resp, "model_dump") else resp.dict()
        await manager.broadcast_to_restaurant(
            resp_dict.get("restaurant_id", 1),
            {"type": "order_updated", "order": resp_dict, "order_id": resp_dict.get("id", order_id)}
        )
        return resp

    async def update_item_size(
        self,
        order_id: int,
        item_id: int,
        payload: UpdateItemSizeRequest,
        current_user: User = None,
    ):
        """Ofitsiant o'lchanadigan taomning hajmini kiritadi: "1.5 L", "1.4 kg".

        Bu oshxona begunogida va mijoz chekida ko'rinadi — shunda oshpaz
        qaysi hajmdagi ichimlik yoki necha kilogramm baliq kerakligini biladi.
        """
        db = self.db
        await lock_rows(db, Order, [order_id])
        item_res = await db.execute(
            select(OrderItem).where(OrderItem.id == item_id, OrderItem.order_id == order_id)
        )
        order_item = item_res.scalar_one_or_none()
        if not order_item:
            raise HTTPException(status_code=404, detail="Taom topilmadi")

        order = await load_order_full(db, order_id)
        if not order:
            raise HTTPException(status_code=404, detail="Buyurtma topilmadi")
        if order.is_paid or order.status in (OrderStatus.PAID, OrderStatus.CANCELLED):
            raise HTTPException(status_code=400, detail="Yopilgan buyurtmani o'zgartirib bo'lmaydi")
        ensure_not_prechecked(order)

        size = (payload.portion_size or "").strip()
        if kitchen_sent_quantity(order_item) > 0 and size != (order_item.portion_size or ""):
            raise HTTPException(409, "Taom oshxonaga yuborilgan. Hajmni almashtirish uchun eski taomni bekor qilib, yangisini qo'shing")
        order_item.portion_size = size or None

        await db.flush()
        await db.commit()
        full_order = await load_order_full(db, order_id) or order
        resp = build_order_response(full_order)
        resp_dict = resp.model_dump() if hasattr(resp, "model_dump") else resp.dict()
        await manager.broadcast_to_restaurant(
            resp_dict.get("restaurant_id", 1),
            {"type": "order_updated", "order": resp_dict, "order_id": resp_dict.get("id", order_id)}
        )
        return resp

    async def update_item_takeaway(self, order_id: int, item_id: int, payload: UpdateItemTakeawayRequest,
                                   current_user: User = None):
        """AliPos «С собой»: shu taom olib ketiladi. Faqat oshxonaga hali yuborilmagan qatorda o'zgaradi —
        yuborilgan taomni oshpaz allaqachon stol uchun tayyorlayapti."""
        db = self.db
        await lock_rows(db, Order, [order_id])
        order = await load_order_full(db, order_id)
        if not order:
            raise HTTPException(status_code=404, detail="Buyurtma topilmadi")
        order_item = next((it for it in order.items if it.id == item_id), None)
        if not order_item:
            raise HTTPException(status_code=404, detail="Taom topilmadi")
        if order.is_paid or order.status in (OrderStatus.PAID, OrderStatus.CANCELLED):
            raise HTTPException(status_code=400, detail="Yopilgan buyurtmani o'zgartirib bo'lmaydi")
        ensure_not_prechecked(order)
        if bool(order_item.is_takeaway) == payload.is_takeaway:
            return build_order_response(order)
        if kitchen_sent_quantity(order_item) > 0:
            raise HTTPException(409, "Taom oshxonaga yuborilgan. «Olib ketish» uchun yangi taom qo'shing va eskisini bekor qiling")
        order_item.is_takeaway = payload.is_takeaway
        await recalc_order_totals(db, order)  # «С собой» xizmat haqi foiziga kirmasligi mumkin
        order.updated_at = datetime.now(timezone.utc)  # versiya oshadi: eski ekran ustidan yozolmaydi

        await db.flush()
        await db.commit()
        full_order = await load_order_full(db, order_id) or order
        resp = build_order_response(full_order)
        resp_dict = resp.model_dump() if hasattr(resp, "model_dump") else resp.dict()
        await manager.broadcast_to_restaurant(
            resp_dict.get("restaurant_id", 1),
            {"type": "order_updated", "order": resp_dict, "order_id": resp_dict.get("id", order_id)}
        )
        return resp

    async def update_item_note(self, order_id: int, item_id: int, payload: UpdateItemNoteRequest,
                               current_user: User = None):
        """O11: taom izohini o'zgartirish. Faqat oshxonaga hali yuborilmagan qatorda — yuborilgan taomning
        izohi oshpaz chekida allaqachon bosilgan. Bir xil taom va izohli boshqa qator bo'lsa ham qatorlar
        qo'shilmaydi: ofitsiant ekranda nima tahrirlaganini ko'radi."""
        db = self.db
        await lock_rows(db, Order, [order_id])
        order = await load_order_full(db, order_id)
        if not order:
            raise HTTPException(status_code=404, detail="Buyurtma topilmadi")
        order_item = next((it for it in order.items if it.id == item_id), None)
        if not order_item:
            raise HTTPException(status_code=404, detail="Taom topilmadi")
        if order.is_paid or order.status in (OrderStatus.PAID, OrderStatus.CANCELLED):
            raise HTTPException(status_code=400, detail="Yopilgan buyurtmani o'zgartirib bo'lmaydi")
        ensure_not_prechecked(order)
        if (order_item.special_note or None) == payload.special_note:
            return build_order_response(order)
        if kitchen_sent_quantity(order_item) > 0:
            raise HTTPException(409, "Taom oshxonaga yuborilgan. Izohni o'zgartirish uchun yangi taom qo'shing va eskisini bekor qiling")
        order_item.special_note = payload.special_note
        order.updated_at = datetime.now(timezone.utc)  # versiya oshadi: eski ekran ustidan yozolmaydi

        await db.flush()
        await db.commit()
        full_order = await load_order_full(db, order_id) or order
        resp = build_order_response(full_order)
        resp_dict = resp.model_dump() if hasattr(resp, "model_dump") else resp.dict()
        await manager.broadcast_to_restaurant(
            resp_dict.get("restaurant_id", 1),
            {"type": "order_updated", "order": resp_dict, "order_id": resp_dict.get("id", order_id)}
        )
        return resp

    async def _open_order_for_guests(self, order_id: int):
        await lock_rows(self.db, Order, [order_id])
        order = await load_order_full(self.db, order_id)
        if not order:
            raise HTTPException(status_code=404, detail="Buyurtma topilmadi")
        if order.is_paid or order.status in (OrderStatus.PAID, OrderStatus.CANCELLED):
            raise HTTPException(status_code=400, detail="Yopilgan buyurtmani o'zgartirib bo'lmaydi")
        ensure_not_prechecked(order)
        return order

    async def _save_guests(self, order):
        order.updated_at = datetime.now(timezone.utc)  # versiya oshadi: eski ekran ustidan yozolmaydi
        await self.db.flush()
        await self.db.commit()
        full_order = await load_order_full(self.db, order.id) or order
        resp = build_order_response(full_order)
        resp_dict = resp.model_dump() if hasattr(resp, "model_dump") else resp.dict()
        await manager.broadcast_to_restaurant(
            resp_dict.get("restaurant_id", 1),
            {"type": "order_updated", "order": resp_dict, "order_id": resp_dict.get("id", order.id)}
        )
        return resp

    async def set_guest_count(self, order_id: int, payload: UpdateGuestCountRequest, current_user: User = None):
        """AliPos «+ Гость» / «Кол-во гостей». Taomi bor mehmonni olib tashlab bo'lmaydi."""
        order = await self._open_order_for_guests(order_id)
        used = guests_needed(order.items)
        if payload.guest_count < used:
            raise HTTPException(409, f"«Mehmon {used}» da taom bor. Avval taomni boshqa mehmonga o'tkazing")
        if (order.guest_count or 1) == payload.guest_count:
            return build_order_response(order)
        order.guest_count = payload.guest_count
        return await self._save_guests(order)

    async def move_item_guest(self, order_id: int, item_id: int, payload: MoveItemGuestRequest,
                              current_user: User = None):
        """AliPos «Разделение блюд»: butun qator boshqa mehmonga o'tadi. Pul va oshxona tarixi o'zgarmaydi."""
        order = await self._open_order_for_guests(order_id)
        order_item = next((it for it in order.items if it.id == item_id), None)
        if not order_item:
            raise HTTPException(status_code=404, detail="Taom topilmadi")
        if (order_item.guest_number or 1) == payload.guest_number:
            return build_order_response(order)
        order_item.guest_number = payload.guest_number
        grow_guest_count(order, [order_item])
        return await self._save_guests(order)

    async def delete_order_item(
        self,
        order_id: int,
        item_id: int,
        current_user: User = None,
        reason_id: int = None,
        reason_comment: str = None,
    ):
        db = self.db
        await lock_rows(db, Order, [order_id])
        order_res = await db.execute(
            select(Order)
            .options(
                selectinload(Order.items).selectinload(OrderItem.menu_item),
                selectinload(Order.table),
                selectinload(Order.waiter),
            )
            .where(Order.id == order_id)
        )
        order = order_res.scalar_one_or_none()
        if not order:
            raise HTTPException(status_code=404, detail="Buyurtma topilmadi")

        if order.status in (OrderStatus.PAID, OrderStatus.CANCELLED) or order.is_paid:
            raise HTTPException(status_code=400, detail="Yopilgan yoki bekor qilingan buyurtmani o'zgartirib bo'lmaydi")
        ensure_not_prechecked(order)

        cancellation_event = None
        order_item = next((it for it in order.items if it.id == item_id), None)
        if not order_item:
            raise HTTPException(status_code=404, detail="Taom topilmadi")

        if kitchen_sent_quantity(order_item):
            require_kitchen_item_editor(current_user)
            reason = await resolve_cancel_reason(db, order.restaurant_id, reason_id, reason_comment)

            cancelled_qty = kitchen_sent_quantity(order_item)
            cancellation_event = await record_kitchen_cancellation(
                db=db,
                restaurant_id=order.restaurant_id,
                action="delete_kitchen_item",
                user=current_user,
                entity_type="order_item",
                entity_id=order_item.id,
                details={
                    "order_id": order.id,
                    "dish_name": order_item.menu_item.name if order_item.menu_item else "Taom",
                    "cancelled_qty": cancelled_qty,
                    "table": order.table.number if order.table else None,
                    "amount": cut_amount(order_item, cancelled_qty),
                    **reason,
                },
            )
            KitchenDispatchService.reduce_dispatched_quantity(order_item, cancelled_qty)

        if order.items:
            order.items = [i for i in order.items if i.id != item_id]
        await db.delete(order_item)
        await db.flush()

        # Agar taom o'chirilgandan keyin len(order.items) == 0 bo'lsa, order.status = CANCELLED va table.status = AVAILABLE
        table_freed = False
        if not order.items:
            order.status = OrderStatus.CANCELLED
            if order.table:
                order.table.status = TableStatus.AVAILABLE
                order.table.is_occupied = False
                table_freed = True

        await recalc_order_totals(db, order)
        await db.flush()
        await db.commit()
        await notify_kitchen_cancellation(cancellation_event)
        wake_printer_worker()


        full_order = await load_order_full(db, order_id)
        if not full_order:
            full_order = order
        resp = build_order_response(full_order)
        resp_dict = resp.model_dump() if hasattr(resp, "model_dump") else resp.dict()
        rest_id = resp_dict.get("restaurant_id", 1)
        ord_id = resp_dict.get("id", order_id)
        tbl_id = resp_dict.get("table_id")
        tbl_num = resp_dict.get("table_number")
        has_table = tbl_id is not None

        await manager.broadcast_to_restaurant(
            rest_id,
            {
                "type": "order_updated",
                "order": resp_dict,
                "order_id": ord_id,
                "table_id": tbl_id,
            }
        )
        if has_table and tbl_id:
            await manager.broadcast_to_restaurant(
                rest_id,
                {
                    "type": "table_status_updated",
                    "table_id": tbl_id,
                    "table_number": tbl_num,
                    "status": "available" if table_freed else "occupied",
                    "is_occupied": not table_freed,
                    "active_order_id": None if table_freed else ord_id,
                }
            )

        return resp

    async def update_order_notes(
        self,
        order_id: int,
        payload: OrderNoteUpdate,
        current_user: User = None,
    ):
        db = self.db
        await lock_rows(db, Order, [order_id])
        order_res = await db.execute(
            select(Order).options(selectinload(Order.items).selectinload(OrderItem.menu_item), selectinload(Order.table), selectinload(Order.waiter)).where(Order.id == order_id)
        )
        order = order_res.scalar_one_or_none()
        if not order:
            raise HTTPException(status_code=404, detail="Buyurtma topilmadi")

        if order.is_paid or order.status == OrderStatus.CANCELLED:
            raise HTTPException(409, "Yopilgan buyurtmani o'zgartirib bo'lmaydi")

        if payload.kitchen_note is not None:
            order.kitchen_note = payload.kitchen_note
        if payload.receipt_note is not None:
            order.receipt_note = payload.receipt_note

        await db.flush()
        order = await load_order_full(db, order.id) or order
        return build_order_response(order)
