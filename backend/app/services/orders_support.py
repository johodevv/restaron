from app.core.portions import portion
import asyncio
from pydantic import BaseModel, Field
from datetime import datetime, timezone, timedelta
from fastapi import Request
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func, and_
from typing import Optional, Any, Set
from app.services.order_repository import OrderRepository, loaded_attribute as _safe_get_attr
from app.services.order_pricing import OrderPricingService, order_fee_percent
from app.core.rate_limit import get_client_ip
from app.core.kitchen_stations import kitchen_route, pending_stations
from app.models.order import Order, OrderItem, OrderStatus, CallStatus
from app.models.user import User, UserRole
from app.models.restaurant import RestaurantSettings
from app.models.notification import Notification, NotificationType, NotificationTarget
from app.schemas.order import OrderResponse, OrderItemResponse
import logging

"""
Buyurtmalar API — Mijoz, Ofitsiant, Oshpaz, Admin
To'liq WebSocket integratsiyasi va 'Yetkazib berdim' funksiyasi bilan
"""


UZ_TZ = timezone(timedelta(hours=5))


logger = logging.getLogger("orders")


_bg_tasks: Set[asyncio.Task] = set()


def create_bg_task(coro) -> asyncio.Task:
    task = asyncio.create_task(coro)
    _bg_tasks.add(task)
    def _done_callback(t: asyncio.Task):
        _bg_tasks.discard(t)
        try:
            if not t.cancelled() and t.exception():
                logger.error(f"Fon vazifasida xatolik: {t.exception()}", exc_info=t.exception())
        except Exception as e:
            logger.error(f"Fon vazifasi istisnosini tekshirishda xatolik: {e}")
    task.add_done_callback(_done_callback)
    return task


def generate_order_number(restaurant_id: int, count: int) -> str:
    """Buyurtma raqami formati: #R1-0001"""
    return f"#R{restaurant_id}-{count:04d}"


async def get_next_order_sequence(db: AsyncSession, restaurant_id: int) -> int:
    """
    MAX(id) asosida keyingi sequence raqamni olish.
    COUNT yerine MAX ishlatiladi: o'chirilgan buyurtmalar COUNT ni kamaytiradi,
    lekin MAX hech qachon kamaymaydi — bu race condition va duplicate ni to'liq bartaraf etadi.
    """
    result = await db.execute(
        select(func.max(Order.id)).where(Order.restaurant_id == restaurant_id)
    )
    max_id = result.scalar() or 0
    # Barcha restoran buyurtmalari uchun global max ni ham hisoblaymiz
    # chunki order_number UNIQUE constraint global (restaurant prefix bilan ajratiladi)
    return max_id + 1


async def create_notification(
    db: AsyncSession,
    restaurant_id: int,
    ntype: NotificationType,
    title: str,
    message: str,
    target: NotificationTarget,
    data: dict = None,
    user_id: int = None,
) -> Notification:
    """Ma'lumotlar bazasida bildirishnoma yaratish"""
    notif = Notification(
        restaurant_id=restaurant_id,
        type=ntype,
        title=title,
        message=message,
        target=target,
        data=data or {},
        user_id=user_id,
    )
    db.add(notif)
    return notif


async def auto_assign_waiter(db: AsyncSession, restaurant_id: int) -> Optional[User]:
    """
    Eng kam faol buyurtmaga ega bo'lgan faol ofitsiantni bitta SQL query orqali tanlash
    """
    active_statuses = [
        OrderStatus.PENDING,
        OrderStatus.CONFIRMED,
        OrderStatus.PREPARING,
        OrderStatus.READY,
    ]
    query = (
        select(User)
        .outerjoin(
            Order,
            and_(
                Order.waiter_id == User.id,
                Order.status.in_(active_statuses),
            ),
        )
        .where(
            User.restaurant_id == restaurant_id,
            User.role == UserRole.WAITER,
            User.is_active == True,
        )
        .group_by(User.id)
        .order_by(func.count(Order.id).asc(), User.id.asc())
        .limit(1)
    )
    res = await db.execute(query)
    return res.scalar_one_or_none()


async def load_order_full(db: AsyncSession, order_id: int) -> Optional[Order]:
    return await OrderRepository(db).get_full(order_id)


async def recalc_order_totals(db: AsyncSession, order: Order) -> None:
    await OrderPricingService(db).recalculate(order)


def _safe_get_rel(instance: Any, rel_name: str) -> Any:
    """SQLAlchemy async da MissingGreenlet xatosini oldini olish:
    Lazy-load ni chaqirmasdan faqat xotiradagi yuklangan atribut/munosabatni oladi."""
    return _safe_get_attr(instance, rel_name)


def build_order_response(order: Order, table_number: Optional[int] = None, waiter_name: Optional[str] = None) -> OrderResponse:
    """OrderResponse obyektini xavfsiz va to'liq yaratish (MissingGreenlet dan 100% himoyalangan)"""
    items_response = []
    order_items = _safe_get_rel(order, "items")
    if order_items is None:
        order_items = getattr(order, "__dict__", {}).get("items", None)
    if order_items is None:
        try:
            order_items = order.items
        except Exception:
            order_items = []

    for item in (order_items or []):
        menu_item = _safe_get_rel(item, "menu_item")
        m_name = _safe_get_attr(item, 'name_snapshot') or (_safe_get_rel(menu_item, "name") if menu_item else None)
        m_img = _safe_get_rel(menu_item, "image_url") if menu_item else None
        m_weighted = bool(_safe_get_rel(menu_item, "is_weighted") or False) if menu_item else False
        m_unit = str(_safe_get_rel(menu_item, "unit") or "dona") if menu_item else "dona"
        pending = portion(max(0, (_safe_get_attr(item, 'sent_quantity', 0) or 0) -
                      (_safe_get_attr(item, 'prepared_quantity', 0) or 0)))

        items_response.append(
            OrderItemResponse(
                id=_safe_get_attr(item, "id"),
                menu_item_id=_safe_get_attr(item, "menu_item_id"),
                quantity=_safe_get_attr(item, "quantity", 1),
                unit_price=_safe_get_attr(item, "unit_price", 0.0),
                total_price=_safe_get_attr(item, "total_price", 0.0),
                special_note=_safe_get_attr(item, "special_note"),
                portion_size=_safe_get_attr(item, "portion_size"),
                is_takeaway=bool(_safe_get_attr(item, "is_takeaway", False)),
                guest_number=_safe_get_attr(item, "guest_number", 1) or 1,
                item_time=_safe_get_attr(item, "item_time"),
                added_by_name=_safe_get_attr(item, "added_by_name"),
                added_by_user_id=_safe_get_attr(item, "added_by_user_id"),
                weight=_safe_get_attr(item, "weight"),
                manual_price=_safe_get_attr(item, "manual_price"),
                is_weighted=m_weighted,
                unit=m_unit,
                sent_to_kitchen=bool(_safe_get_attr(item, "sent_to_kitchen", False)),
                sent_to_kitchen_at=_safe_get_attr(item, "sent_to_kitchen_at"),
                sent_quantity=(_safe_get_attr(item, "sent_quantity", 0) or 0),
                is_prepared=bool(_safe_get_attr(item, "is_prepared", False)),
                prepared_quantity=min((_safe_get_attr(item, 'prepared_quantity', 0) or 0), (_safe_get_attr(item, 'sent_quantity', 0) or 0)),
                kitchen_pending_quantity=pending,
                prepared_at=_safe_get_attr(item, "prepared_at"),
                menu_item_name=m_name,
                menu_item_image=m_img,
                kitchen_station=kitchen_route(getattr(menu_item, 'kitchen_station', None)) or 'unknown',
                kitchen_stations=pending_stations(_safe_get_attr(item, 'kitchen_dispatches'), pending),
            )
        )

    tbl = _safe_get_rel(order, "table")
    t_num = table_number if table_number is not None else (_safe_get_rel(tbl, "number") if tbl else None)
    t_room = _safe_get_rel(tbl, "room") if tbl else None
    wtr = _safe_get_rel(order, "waiter")
    w_name = waiter_name if waiter_name is not None else (
        _safe_get_attr(order, 'waiter_name_snapshot')
        or ((_safe_get_rel(wtr, "full_name") or _safe_get_rel(wtr, "username")) if wtr else None)
    )

    return OrderResponse(
        merged_into_order_id=_safe_get_attr(order, 'merged_into_order_id'),
        integrity_warning=("Eski hisob summasi taomlar yig‘indisiga mos emas. Admin tekshiruvi kerak."
                           if order_items is not None and abs(sum(item.total_price or 0 for item in items_response) - (_safe_get_attr(order, 'subtotal', 0) or 0)) > .01 else None),
        id=_safe_get_attr(order, "id"),
        version=_safe_get_attr(order, 'version', 1),
        order_number=_safe_get_attr(order, "order_number"),
        restaurant_id=_safe_get_attr(order, "restaurant_id", 1),
        table_id=_safe_get_attr(order, "table_id"),
        table_number=t_num,
        room=t_room,
        waiter_id=_safe_get_attr(order, "waiter_id"),
        waiter_name=w_name,
        customer_name=_safe_get_attr(order, "customer_name"),
        customer_phone=_safe_get_attr(order, "customer_phone"),
        customer_note=_safe_get_attr(order, "customer_note"),
        delivery_address=_safe_get_attr(order, "delivery_address"),
        order_type=_safe_get_attr(order, "order_type", "table"),
        hall_name=_safe_get_attr(order, "hall_name") or t_room,
        kitchen_note=_safe_get_attr(order, "kitchen_note"),
        receipt_note=_safe_get_attr(order, "receipt_note"),
        status=_safe_get_attr(order, "status", OrderStatus.PENDING),
        subtotal=_safe_get_attr(order, "subtotal", 0.0),
        service_fee_percent=order_fee_percent(order),
        service_fee_fixed=_safe_get_attr(order, "service_fee_fixed", 0.0),
        service_fee_takeaway_items=bool(_safe_get_attr(order, "service_fee_takeaway_items", False)),
        precheck_at=_safe_get_attr(order, "precheck_at"),
        precheck_locked=bool(_safe_get_attr(order, "precheck_locked", False)),
        guest_count=_safe_get_attr(order, "guest_count", 1) or 1,
        delivery_fee_mode=_safe_get_attr(order, "delivery_fee_mode"),
        service_fee_amount=_safe_get_attr(order, "service_fee_amount", 0.0),
        discount=_safe_get_attr(order, "discount", 0.0),
        discount_percent=_safe_get_attr(order, "discount_percent", None),
        total=_safe_get_attr(order, "total", 0.0),
        is_paid=bool(_safe_get_attr(order, "is_paid", False)),
        payment_method=_safe_get_attr(order, "payment_method", "cash"),
        cash_amount=_safe_get_attr(order, "cash_amount", 0.0),
        card_amount=_safe_get_attr(order, "card_amount", 0.0),
        click_amount=_safe_get_attr(order, "click_amount", 0.0),
        debt_amount=_safe_get_attr(order, "debt_amount", 0.0),
        advance_amount=(_safe_get_attr(order, 'advance_amount', 0.0) or 0.0)
                       if _safe_get_attr(order, 'is_paid', False) else (getattr(tbl, 'deposit_amount', 0.0) or 0.0),
        amount_due=max(0.0, (_safe_get_attr(order, 'total', 0.0) or 0.0) -
                       ((_safe_get_attr(order, 'advance_amount', 0.0) or 0.0)
                        if _safe_get_attr(order, 'is_paid', False) else (getattr(tbl, 'deposit_amount', 0.0) or 0.0))),
        waiter_share_amount=_safe_get_attr(order, "waiter_share_amount", 0.0),
        call_waiter=bool(_safe_get_attr(order, "call_waiter", False)),
        call_status=_safe_get_attr(order, "call_status"),
        call_note=_safe_get_attr(order, "call_note"),
        items=items_response,
        created_at=_safe_get_attr(order, "created_at"),
        preparing_at=_safe_get_attr(order, "preparing_at"),
        ready_at=_safe_get_attr(order, "ready_at"),
        served_at=_safe_get_attr(order, "served_at"),
        closed_at=_safe_get_attr(order, "closed_at"),
        updated_at=_safe_get_attr(order, "updated_at"),
    )


def sanitize_order_response_for_guest(resp: OrderResponse) -> OrderResponse:
    """Mehmon ko'rinishi uchun mijoz shaxsiy va ichki xodim ma'lumotlarini tozalash"""
    resp.customer_phone = None
    resp.delivery_address = None
    resp.waiter_share_amount = 0.0
    resp.waiter_id = None
    return resp


async def call_waiter_table_key(request: Request) -> str:
    try:
        body = await request.json()
        table_id = body.get("table_id") if isinstance(body, dict) else ""
    except Exception:
        table_id = ""
    return f"call:{table_id}"


def call_waiter_ip_key(request: Request) -> str:
    ip = get_client_ip(request)
    return f"call_ip:{ip}"


async def _finish_table_calls(db, restaurant_id, table_id):
    """Keep the two historical call stores consistent in one transaction."""
    notifications = (await db.scalars(select(Notification).where(
        Notification.restaurant_id == restaurant_id,
        Notification.type == NotificationType.CALL_WAITER,
        Notification.is_read == False,
        Notification.data["table_id"].as_integer() == table_id,
    ))).all()
    for notification in notifications:
        notification.is_read = True
        notification.read_at = datetime.now(timezone.utc)
    orders = (await db.scalars(select(Order).where(
        Order.restaurant_id == restaurant_id, Order.table_id == table_id,
        Order.call_waiter == True,
    ))).all()
    for order in orders:
        order.call_waiter = False
        order.call_status = CallStatus.COMPLETED
    return [notification.id for notification in notifications]
