"""O12: money actions on an open order from the till («Скидка и действия»), before the payment window.

- «Скидка»: a percent of the dishes (follows the dishes until payment) or a fixed amount. Admin any size; cashier up to
  MAX_CASHIER_DISCOUNT_PERCENT. The payment window shows it and may still change it there (unchanged rules).
- «Добавить предоплату»: the table's advance (cash) — the same ledger as the booking advance, so the drawer, shift and
  reports already count it and the checkout already subtracts it. One open order on the table only.

Both are refused on a closed order; the discount also after the pre-check (the printed bill must stay the bill).
"""
from datetime import datetime, timezone

from fastapi import HTTPException
from sqlalchemy import select

from app.core.audit import log_audit_event
from app.core.deposits import record_movement
from app.core.money import money, money_sum
from app.core.precheck import ensure_not_prechecked
from app.core.transactions import lock_rows
from app.models.order import Order, OrderStatus
from app.models.table import Table
from app.services.orders_support import build_order_response, load_order_full, recalc_order_totals
from app.services.tables_support import open_orders_count
from app.websockets.manager import manager

CLOSED = (OrderStatus.PAID, OrderStatus.CANCELLED)


def _role(user):
    return user.role.value if hasattr(user.role, "value") else str(user.role)


class OrderAdjustmentService:
    def __init__(self, db):
        self.db = db

    async def _open_order(self, order_id, user):
        await lock_rows(self.db, Order, [order_id])
        order = await load_order_full(self.db, order_id)
        if not order or (_role(user) != "developer" and order.restaurant_id != user.restaurant_id):
            raise HTTPException(404, "Buyurtma topilmadi")
        if order.is_paid or order.status in CLOSED:
            raise HTTPException(400, "Yopilgan buyurtmani o'zgartirib bo'lmaydi")
        return order

    async def _finish(self, order):
        order.updated_at = datetime.now(timezone.utc)  # versiya oshadi: eski ekran ustidan yozolmaydi
        await self.db.flush()
        await self.db.commit()
        full = await load_order_full(self.db, order.id) or order
        response = build_order_response(full)
        data = response.model_dump(mode="json")
        await manager.broadcast_to_restaurant(data["restaurant_id"], {
            "type": "order_updated", "order": data, "order_id": data["id"], "table_id": data.get("table_id")})
        return response

    async def set_discount(self, order_id, payload, user):
        from app.core.config import settings as app_settings
        order = await self._open_order(order_id, user)
        ensure_not_prechecked(order)
        before = dict(discount=money(order.discount), discount_percent=order.discount_percent, total=money(order.total))
        wanted = payload.percent if payload.percent is not None else payload.amount
        if wanted and not order.items:
            raise HTTPException(409, "Bo'sh hisobga chegirma berib bo'lmaydi")
        if payload.percent is not None:
            order.discount_percent = payload.percent or None
            if not payload.percent:
                order.discount = 0.0
        else:
            order.discount_percent = None
            order.discount = money(payload.amount)
            await recalc_order_totals(self.db, order)
            gross = money_sum([order.subtotal, order.service_fee_amount])
            if money(payload.amount) > gross:
                raise HTTPException(400, "Chegirma summasi buyurtma jami summasidan oshib ketishi mumkin emas")
        await recalc_order_totals(self.db, order)
        discount = money(order.discount)
        share = (discount / order.subtotal * 100.0) if order.subtotal else 0.0
        limit = getattr(app_settings, "MAX_CASHIER_DISCOUNT_PERCENT", 10.0)
        if _role(user) == "cashier" and share > limit + 1e-9:
            raise HTTPException(403, f"Kassir uchun ruxsat etilgan maksimal chegirma {limit}% (kiritilgan: {round(share, 1)}%)")
        table = await self.db.get(Table, order.table_id) if order.table_id else None
        if table and (table.deposit_amount or 0) > money(order.total) + 0.005:
            raise HTTPException(409, "Chegirmadan keyin avans hisobdan ko'p bo'lib qoladi. Avval avansni kamaytiring")
        after = dict(discount=discount, discount_percent=order.discount_percent, total=money(order.total))
        if after != before:
            await log_audit_event(self.db, order.restaurant_id, "order_discount_set", user=user, entity_type="order",
                                  entity_id=order.id, details=dict(order_id=order.id, before=before, after=after,
                                                                   discount_share_percent=round(share, 2)))
        return await self._finish(order)

    async def set_prepayment(self, order_id, payload, user):
        order = await self._open_order(order_id, user)
        if not order.table_id:
            raise HTTPException(409, "Oldindan to'lov faqat stoldagi buyurtmaga qabul qilinadi")
        await lock_rows(self.db, Table, [order.table_id])
        table = await self.db.scalar(select(Table).where(Table.id == order.table_id))
        if await open_orders_count(self.db, table.id) > 1:
            raise HTTPException(409, "Stolda bir nechta hisob bor. Avans stolga yoziladi — avval hisoblarni bitta qiling")
        amount = money(payload.amount)
        await recalc_order_totals(self.db, order)
        if amount > money(order.total) + 0.005:
            raise HTTPException(409, "Oldindan to'lov hisob summasidan oshmasligi kerak")
        current = money(table.deposit_amount or 0)
        delta = money_sum([amount, -current])
        if delta:
            await record_movement(self.db, table, user, delta, "received" if delta > 0 else "refund",
                                  cash_amount=delta, order_id=order.id)
            table.deposit_amount = amount
            await log_audit_event(self.db, order.restaurant_id, "order_prepayment_set", user=user, entity_type="order",
                                  entity_id=order.id, details=dict(order_id=order.id, table_id=table.id,
                                                                   before=current, after=amount, cash_change=delta))
        restaurant_id, table_id, status = table.restaurant_id, table.id, table.status.value  # read before commit
        response = await self._finish(order)
        await manager.broadcast_to_restaurant(restaurant_id, {
            "type": "table_status_updated", "table_id": table_id, "status": status,
            "new_status": status, "is_occupied": True})
        return response
