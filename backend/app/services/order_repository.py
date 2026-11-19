"""Order reads, including transaction-local reuse of an eagerly loaded graph."""
from typing import Any, Optional

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import joinedload

from app.core.database import serialized_sqlite_writer
from app.models.order import Order, OrderItem


def loaded_attribute(instance: Any, attr_name: str, default: Any = None) -> Any:
    """SQLAlchemy async da MissingGreenlet xatosini 100% oldini olish:
    Lazy-load yoki expired attribute loaderni chaqirmasdan xotiradan oladi."""
    # SQLAlchemy stores loaded mapped attributes in the instance dictionary and
    # removes expired ones. Reading it never invokes a lazy loader.
    value = getattr(instance, "__dict__", {}).get(attr_name)
    return default if value is None else value


class OrderRepository:
    def __init__(self, db: AsyncSession):
        self.db = db

    async def get_full(self, order_id: int) -> Optional[Order]:
        """
        Buyurtmani barcha bog'liqliklari bilan to'liq yuklab oladi.

        MUHIM: `db.refresh(order)` bog'liqliklarni (items -> menu_item, table, waiter)
        "expired" holatga o'tkazadi. Keyin ularga murojaat qilish async kontekstda
        lazy-load'ni ishga tushiradi va SQLAlchemy `MissingGreenlet` xatosi bilan
        500 qaytaradi. Shuning uchun refresh o'rniga bog'lanishlarni joinedload bilan
        qaytadan yuklaymiz.
        """
        if serialized_sqlite_writer(self.db):
            from sqlalchemy import inspect
            loaded = self.db.sync_session.identity_map.get((Order, (order_id,), None))
            if loaded is not None:
                state = inspect(loaded)
                if (not state.expired_attributes
                        and not (set(Order.__mapper__.column_attrs.keys()) | {'items', 'table', 'waiter'}) & state.unloaded):
                    if all(not inspect(item).expired_attributes
                           and not (set(OrderItem.__mapper__.column_attrs.keys()) | {'menu_item'}) & inspect(item).unloaded
                           for item in loaded.items):
                        # The original BEGIN IMMEDIATE excludes external writes.
                        # Reuse only a complete graph from this transaction; normal
                        # reads and sessions after commit still query fresh state.
                        return loaded
        res = await self.db.execute(
            select(Order)
            .options(
                joinedload(Order.items).joinedload(OrderItem.menu_item),
                joinedload(Order.table),
                joinedload(Order.waiter),
            )
            .where(Order.id == order_id)
        )
        return res.unique().scalar_one_or_none()
