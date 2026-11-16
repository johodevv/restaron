from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import selectinload
from app.core.database import get_db
from app.core.security import require_role
from app.models import RestaurantSettings, Order, OrderItem
from app.models.order import OrderStatus
from app.routers.orders import build_order_response

from app.services.kitchen_queries import KitchenQueryService

router = APIRouter(prefix='/kitchen', tags=['Oshpaz ekrani'])


@router.get('/orders')
async def kitchen_orders(db=Depends(get_db, scope="function"), user=Depends(require_role('chef', 'admin', 'cashier', 'developer'))):
    return await KitchenQueryService(db).kitchen_orders(user=user)
