"""Cancel a printed pre-check (AliPos «Отменить пречек»): admin or cashier only, logged with the bill amount."""
from typing import List

from fastapi import HTTPException
from sqlalchemy import select

from app.core.audit import log_audit_event
from app.core.precheck import clear_precheck
from app.core.transactions import lock_rows
from app.models.order import Order, OrderStatus
from app.models.table import Table
from app.services.orders_support import build_order_response, load_order_full
from app.websockets.manager import manager


def _same_restaurant(user, restaurant_id) -> None:
    role = user.role.value if hasattr(user.role, "value") else str(user.role)
    if role != "developer" and user.restaurant_id and user.restaurant_id != restaurant_id:
        raise HTTPException(403, "Bu hisob sizning restoraningizga tegishli emas")


class PrecheckService:
    def __init__(self, db):
        self.db = db

    async def _cancel(self, orders: List[Order], user, table_id=None):
        changed = []
        for order in orders:
            was = order.precheck_at
            if clear_precheck(order):
                changed.append(order)
                await log_audit_event(db=self.db, restaurant_id=order.restaurant_id, action="precheck_cancelled",
                                      user=user, entity_type="order", entity_id=order.id,
                                      details={"order_id": order.id, "order_number": order.order_number,
                                               "table_id": order.table_id, "amount": order.total,
                                               "precheck_at": was.isoformat() if was else None})
        return changed

    async def cancel_order_precheck(self, order_id: int, user):
        db = self.db
        await lock_rows(db, Order, [order_id])
        order = await load_order_full(db, order_id)
        if not order:
            raise HTTPException(404, "Buyurtma topilmadi")
        _same_restaurant(user, order.restaurant_id)
        if order.is_paid or order.status in (OrderStatus.PAID, OrderStatus.CANCELLED):
            raise HTTPException(409, "Yopilgan hisobning пречекини bekor qilib bo'lmaydi")
        changed = await self._cancel([order], user)
        await db.flush()
        result = build_order_response(await load_order_full(db, order_id) or order)
        await db.commit()
        if changed:
            await manager.broadcast_to_restaurant(order.restaurant_id, dict(
                type="order_updated", order_id=order.id, table_id=order.table_id, order=result.model_dump(mode="json")))
        return result

    async def cancel_table_precheck(self, table_id: int, user):
        db = self.db
        await lock_rows(db, Table, [table_id])
        table = await db.get(Table, table_id)
        if not table:
            raise HTTPException(404, "Stol topilmadi")
        _same_restaurant(user, table.restaurant_id)
        orders = (await db.execute(select(Order).where(
            Order.table_id == table_id, Order.is_paid.is_(False),
            Order.status.notin_([OrderStatus.CANCELLED, OrderStatus.PAID])))).scalars().all()
        await lock_rows(db, Order, [o.id for o in orders])
        changed = await self._cancel(orders, user, table_id)
        messages = [dict(type="precheck_changed", order_id=o.id, table_id=table_id, precheck_locked=False, precheck_at=None) for o in changed]
        restaurant_id = table.restaurant_id
        await db.commit()
        for message in messages:
            await manager.broadcast_to_restaurant(restaurant_id, message)
        return {"success": True, "cancelled": len(messages)}
