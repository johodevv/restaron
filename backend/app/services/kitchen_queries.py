"""Request-scoped kitchen operations. HTTP dependencies are resolved by the router."""
from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import selectinload
from app.models import RestaurantSettings, Order, OrderItem
from app.models.order import OrderStatus
from app.services.orders_support import build_order_response
from sqlalchemy.ext.asyncio import AsyncSession

class KitchenQueryService:
    def __init__(self, db: AsyncSession):
        self.db = db

    async def kitchen_orders(self, user=None):
        db = self.db
        settings = await db.scalar(select(RestaurantSettings).where(RestaurantSettings.restaurant_id == user.restaurant_id))
        if not settings or not settings.enable_chef_kds:
            raise HTTPException(403, "Oshpaz ekrani admin tomonidan o'chirilgan")
        orders = (await db.scalars(select(Order).options(
            selectinload(Order.items).selectinload(OrderItem.menu_item),
            selectinload(Order.table), selectinload(Order.waiter)).where(
                Order.restaurant_id == user.restaurant_id,
                Order.status != OrderStatus.CANCELLED,
                Order.items.any(OrderItem.sent_quantity > OrderItem.prepared_quantity)
            ).order_by(Order.created_at, Order.id))).all()
        return [build_order_response(order) for order in orders]
