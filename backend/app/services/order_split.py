"""O8: several orders on one table (AliPos).

- «Разделить заказ по гостям»: chosen guests leave for a separate order on the same table (admin / cashier).
- «Перенести гостя на другой стол»: chosen guests go to another table as a separate order (admin / cashier / waiter).
- «Перенести на другой стол»: the whole order goes to another table (admin / cashier / waiter).
- O12 «Разделить столы»: undo «Объединить столы» — the guests that came with a merged table go back to it as their
  own order (admin / cashier).

Dishes keep their kitchen history; money moves with the dishes and both orders are recalculated.
"""
from datetime import datetime, timezone
import uuid

from fastapi import HTTPException
from sqlalchemy import select, func

from app.core.audit import log_audit_event
from app.models.audit_log import AuditLog
from app.core.precheck import ensure_not_prechecked
from app.core.transactions import lock_rows
from app.models.order import Order, OrderItem, OrderStatus
from app.models.table import Table, TableStatus
from app.services.orders_support import build_order_response, load_order_full, recalc_order_totals
from app.websockets.manager import manager

CLOSED = (OrderStatus.PAID, OrderStatus.CANCELLED)


def _fully_sent(item) -> bool:
    return (item.sent_quantity or 0) >= (item.quantity or 0) or bool(item.sent_to_kitchen and not item.sent_quantity)


def _status_for(items, previous) -> OrderStatus:
    if items and all(_fully_sent(item) for item in items) and previous in (
            OrderStatus.PREPARING, OrderStatus.READY, OrderStatus.SERVED):
        return previous
    return OrderStatus.PREPARING if any((item.sent_quantity or 0) or item.sent_to_kitchen for item in items) else OrderStatus.PENDING


class OrderSplitService:
    def __init__(self, db):
        self.db = db

    async def _open_order(self, order_id):
        await lock_rows(self.db, Order, [order_id])
        order = await load_order_full(self.db, order_id)
        if not order:
            raise HTTPException(404, "Buyurtma topilmadi")
        if order.is_paid or order.status in CLOSED:
            raise HTTPException(400, "Yopilgan buyurtmani o'zgartirib bo'lmaydi")
        if not order.table_id:
            raise HTTPException(409, "Faqat stoldagi buyurtmani bo'lish yoki ko'chirish mumkin")
        ensure_not_prechecked(order)
        return order

    async def _target_table(self, order, table_id):
        await lock_rows(self.db, Table, [table_id])
        table = await self.db.scalar(select(Table).where(Table.id == table_id))
        if not table or table.restaurant_id != order.restaurant_id:
            raise HTTPException(404, "Stol topilmadi")
        if table.id == order.table_id:
            raise HTTPException(409, "Boshqa stolni tanlang")
        if not table.is_active or table.status in (TableStatus.MAINTENANCE, TableStatus.RESERVED):
            raise HTTPException(409, "Faqat faol, bron va ta'mirda bo'lmagan stolni tanlang")
        return table

    def _guest_items(self, order, guest_numbers):
        guests = sorted(set(guest_numbers or []))
        moving = [item for item in order.items if (item.guest_number or 1) in guests]
        if not moving:
            raise HTTPException(409, "Tanlangan mehmonlarda taom yo'q")
        return guests, moving

    async def _split_off(self, order, moving, guests, table, user, action, extra=None):
        if len(moving) == len(order.items):
            raise HTTPException(409, "Buyurtmada kamida bitta mehmon qolishi kerak")
        if (order.discount or 0) or (order.advance_amount or 0):
            raise HTTPException(409, "Buyurtmada chegirma yoki avans bor; avval kassada to'g'rilang")
        renumber = {guest: index for index, guest in enumerate(guests, 1)}
        new = Order(
            order_number=f"#TMP-{uuid.uuid4().hex[:6]}", restaurant_id=order.restaurant_id, table_id=table.id,
            waiter_id=order.waiter_id, order_type=order.order_type,
            hall_name=table.room or order.hall_name or f"Zal #{table.number}",
            service_fee_percent=order.service_fee_percent, service_fee_fixed=0,
            service_fee_takeaway_items=order.service_fee_takeaway_items, delivery_fee_mode=order.delivery_fee_mode,
            waiter_share_percent=order.waiter_share_percent, guest_count=len(guests),
            status=_status_for(moving, order.status),
        )
        self.db.add(new)
        await self.db.flush()
        new.order_number = f"#R{order.restaurant_id}-{new.id:04d}"
        for item in moving:
            item.guest_number = renumber[item.guest_number or 1]
            item.order = new
        # The guests left behind keep their numbers; empty tabs are dropped from the end only.
        remaining = [item for item in order.items if item not in moving]
        order.guest_count = max([1] + [item.guest_number or 1 for item in remaining])
        now = datetime.now(timezone.utc)
        order.updated_at = new.updated_at = now
        await self.db.flush()  # the new order's lines are read back from the database
        await recalc_order_totals(self.db, order)
        await recalc_order_totals(self.db, new)
        await log_audit_event(self.db, order.restaurant_id, action, user=user, entity_type='order', entity_id=order.id,
                              details=dict(order_id=order.id, new_order_id=new.id, guests=guests,
                                           from_table_id=order.table_id, to_table_id=table.id,
                                           moved_item_ids=[item.id for item in moving], amount=new.total,
                                           **(extra or {})))
        return new

    async def _free_if_empty(self, table):
        left = await self.db.scalar(select(func.count(Order.id)).where(
            Order.table_id == table.id, Order.is_paid == False, Order.status.notin_(CLOSED)))
        if not left:
            table.status = TableStatus.AVAILABLE
            table.is_unlocked = False
            table.current_pin = None
            table.assigned_order_id = None
            table.assigned_waiter_id = None
            table.assignment_expires_at = None

    async def _finish(self, orders, tables):
        await self.db.flush()
        await self.db.commit()
        responses = []
        for order_id in orders:
            loaded = await load_order_full(self.db, order_id)
            response = build_order_response(loaded)
            responses.append(response)
            data = response.model_dump(mode='json')
            await manager.broadcast_to_restaurant(data['restaurant_id'], {
                'type': 'order_updated', 'order': data, 'order_id': data['id'], 'table_id': data.get('table_id')})
        for table in tables:
            await manager.broadcast_to_restaurant(table.restaurant_id, {
                'type': 'table_status_updated', 'table_id': table.id, 'status': table.status.value,
                'new_status': table.status.value, 'is_occupied': table.status == TableStatus.OCCUPIED})
        return responses

    async def split_guests(self, order_id, guest_numbers, user):
        """«Разделить заказ по гостям»: same table, separate bill."""
        order = await self._open_order(order_id)
        guests, moving = self._guest_items(order, guest_numbers)
        table = await self.db.get(Table, order.table_id)
        new = await self._split_off(order, moving, guests, table, user, 'order_split_guests')
        source, created = await self._finish([order.id, new.id], [])
        return {'order': source, 'new_order': created}

    async def move_to_table(self, order_id, table_id, guest_numbers, user):
        """«Перенести гостя на другой стол» (guest_numbers) or «Перенести на другой стол» (whole order)."""
        order = await self._open_order(order_id)
        target = await self._target_table(order, table_id)
        source_table = await self.db.get(Table, order.table_id)
        if guest_numbers:
            guests, moving = self._guest_items(order, guest_numbers)
            new = await self._split_off(order, moving, guests, target, user, 'order_guest_moved')
            moved_id = new.id
        else:
            await log_audit_event(self.db, order.restaurant_id, 'order_moved_table', user=user, entity_type='order',
                                  entity_id=order.id, details=dict(order_id=order.id, from_table_id=order.table_id,
                                                                   to_table_id=target.id, amount=order.total))
            order.table_id = target.id
            order.hall_name = target.room or f"Zal #{target.number}"
            order.updated_at = datetime.now(timezone.utc)
            moved_id = order.id
            await self.db.flush()
            await self._free_if_empty(source_table)
        target.status = TableStatus.OCCUPIED
        orders = [order.id] if moved_id == order.id else [order.id, moved_id]
        responses = await self._finish(orders, [source_table, target])
        return {'order': responses[0], 'new_order': responses[-1] if moved_id != order.id else None}

    async def _merged_guests(self, order, source_order_id):
        """The latest table merged into this order whose dishes are still here, and the guests they belong to now."""
        query = select(Order).where(Order.merged_into_order_id == order.id, Order.status == OrderStatus.CANCELLED)
        if source_order_id:
            query = query.where(Order.id == source_order_id)
        current = {item.id: item.guest_number or 1 for item in order.items}
        for source in (await self.db.scalars(query.order_by(Order.id.desc()))).all():
            record = await self.db.scalar(select(AuditLog).where(
                AuditLog.action == 'table_accounts_merged', AuditLog.entity_type == 'order',
                AuditLog.entity_id == str(source.id)).order_by(AuditLog.id.desc()).limit(1))
            moved = (record.details or {}).get('moved_item_ids') or [] if record else []
            guests = sorted({current[item_id] for item_id in moved if item_id in current})
            if guests:
                return source, guests
        raise HTTPException(409, "Bu hisobga qo'shilgan stol yo'q yoki uning taomlari allaqachon ko'chirilgan")

    async def unmerge_tables(self, order_id, source_order_id, user):
        """«Разделить столы»: the merged table's guests (with whatever they ordered since) get their own bill back."""
        order = await self._open_order(order_id)
        source, guests = await self._merged_guests(order, source_order_id)
        source_table = await self.db.get(Table, order.table_id)
        if (source_table.deposit_amount or 0) > 0:
            raise HTTPException(409, "Stolda avans bor. Ajratishdan oldin avansni kassada to'g'rilang")
        target = await self._target_table(order, source.table_id)
        _, moving = self._guest_items(order, guests)
        new = await self._split_off(order, moving, guests, target, user, 'table_accounts_unmerged',
                                    extra=dict(source_order_id=source.id))
        new.waiter_id = source.waiter_id or new.waiter_id
        target.status = TableStatus.OCCUPIED
        responses = await self._finish([order.id, new.id], [target])
        return {'order': responses[0], 'new_order': responses[1]}
