"""Request-scoped orders operations. HTTP dependencies are resolved by the router."""
from datetime import datetime, timezone, timedelta
from fastapi import HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func, or_
from sqlalchemy.orm import selectinload, joinedload
from typing import Optional
from app.services.order_pricing import order_fee_percent
from app.models.order import Order, OrderItem, OrderStatus
from app.models.table import Table
from app.models.user import User, UserRole
from app.schemas.order import OrderSummary, OrderItemResponse, StaleOrderResponse
from app.services.orders_support import (
    build_order_response,
    load_order_full,
    sanitize_order_response_for_guest,
)


class OrderQueryService:
    def __init__(self, db: AsyncSession):
        self.db = db

    async def get_table_active_orders(
        self,
        table_id: int,
        qr_token: Optional[str] = None,
        current_user: Optional[User] = None,
    ):
        """Mijoz yoki xodim ushbu stoldagi barcha faol (to'lanmagan) buyurtmalarni ko'radi"""
        db = self.db
        tbl_res = await db.execute(select(Table).where(Table.id == table_id))
        tbl = tbl_res.scalar_one_or_none()
        if not tbl or not tbl.is_active:
            raise HTTPException(status_code=404, detail="Stol topilmadi yoki faol emas")

        # Xodim bo'lmasa -> qr_token shu stolning qr_token iga teng bo'lishi shart
        if not current_user:
            if not qr_token or qr_token != tbl.qr_token:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Ushbu stol buyurtmalarini ko'rish uchun yaroqli qr_token talab qilinadi",
                )

        result = await db.execute(
            select(Order)
            .options(
                selectinload(Order.items).selectinload(OrderItem.menu_item),
                selectinload(Order.table),
                selectinload(Order.waiter),
            )
            .where(
                Order.table_id == table_id,
                Order.is_paid == False,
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
        orders = result.scalars().all()
        resp_list = []
        for o in orders:
            ord_resp = build_order_response(o)
            if not current_user:
                ord_resp = sanitize_order_response_for_guest(ord_resp)
            resp_list.append(ord_resp)
        return resp_list

    async def list_orders(
        self,
        restaurant_id: Optional[int] = None,
        status: Optional[OrderStatus] = None,
        table_id: Optional[int] = None,
        order_type: Optional[str] = None,
        active_only: bool = False,
        ready_for_delivery: bool = False,
        search: Optional[str] = None,
        limit: int = None,
        offset: int = None,
        include_items: bool = None,
        current_user: User = None,
    ):
        db = self.db
        current_role = current_user.role.value if hasattr(current_user.role, "value") else str(current_user.role)
        if current_role == "developer":
            effective_restaurant_id = restaurant_id or current_user.restaurant_id
        else:
            effective_restaurant_id = current_user.restaurant_id or 1

        query = (
            select(Order)
            .options(
                joinedload(Order.table),
                joinedload(Order.waiter),
            )
        )
        if include_items:
            query = query.options(joinedload(Order.items).joinedload(OrderItem.menu_item))

        if effective_restaurant_id is not None:
            query = query.where(Order.restaurant_id == effective_restaurant_id)

        if active_only:
            query = query.where(Order.is_paid == False, Order.status.notin_([OrderStatus.PAID, OrderStatus.CANCELLED]))
        if ready_for_delivery:
            query = query.where(Order.ready_at.is_not(None), Order.served_at.is_(None),
                Order.status != OrderStatus.CANCELLED)
        if status:
            query = query.where(Order.status == status)
        if table_id:
            query = query.where(Order.table_id == table_id)
        if order_type:
            query = query.where(Order.order_type == order_type)
        if search and search.strip():
            term = '%' + search.strip().replace('\\', '\\\\').replace('%', '\\%').replace('_', '\\_') + '%'
            query = query.where(or_(*(field.ilike(term, escape='\\') for field in
                (Order.order_number, Order.customer_name, Order.customer_phone, Order.delivery_address))))

        # Ofitsiant faqat o'ziga tayinlangan yoki tayinlanmagan buyurtmalarni ko'rishi mumkin
        if current_user.role == UserRole.WAITER:
            query = query.where(
                (Order.waiter_id == current_user.id) | (
                    Order.waiter_id.is_(None) & Order.historical_waiter_id.is_(None)
                )
            )

        query = query.order_by(Order.created_at.desc(), Order.id.desc()).offset(offset).limit(limit)
        result = await db.execute(query)
        orders = result.unique().scalars().all()

        item_counts = {}
        if not include_items and orders:
            order_ids = [o.id for o in orders]
            count_q = (
                select(OrderItem.order_id, func.count(OrderItem.id))
                .where(OrderItem.order_id.in_(order_ids))
                .group_by(OrderItem.order_id)
            )
            count_res = await db.execute(count_q)
            item_counts = dict(count_res.all())

        summaries = []
        for order in orders:
            table_num = order.table.number if order.table else None
            waiter_name = order.waiter_name_snapshot
            if waiter_name is None and order.waiter:
                waiter_name = order.waiter.full_name or order.waiter.username

            items_resp = []
            if include_items:
                items_count = len(order.items) if order.items else 0
                for it in (order.items or []):
                    m_item = getattr(it, "menu_item", None)
                    items_resp.append(
                        OrderItemResponse(
                            id=it.id,
                            menu_item_id=it.menu_item_id,
                            quantity=it.quantity,
                            unit_price=it.unit_price,
                            total_price=it.total_price,
                            special_note=it.special_note,
                            portion_size=it.portion_size,
                            is_takeaway=bool(it.is_takeaway),
                            item_time=it.item_time,
                            added_by_name=it.added_by_name,
                            added_by_user_id=it.added_by_user_id,
                            weight=it.weight,
                            manual_price=it.manual_price,
                            is_weighted=bool(getattr(m_item, "is_weighted", False)) if m_item else False,
                            unit=(getattr(m_item, "unit", "dona") or "dona") if m_item else "dona",
                            sent_to_kitchen=bool(it.sent_to_kitchen),
                            sent_to_kitchen_at=it.sent_to_kitchen_at,
                            sent_quantity=(it.sent_quantity or 0),
                            is_prepared=bool(it.is_prepared),
                            prepared_at=it.prepared_at,
                            menu_item_name=it.name_snapshot or (m_item.name if m_item else None),
                            menu_item_image=m_item.image_url if m_item else None,
                        )
                    )
            else:
                items_count = item_counts.get(order.id, 0)

            summaries.append(
                OrderSummary(
                    id=order.id,
                    version=order.version,
                    order_number=order.order_number,
                    order_type=order.order_type or "dine_in",
                    customer_name=order.customer_name,
                    customer_phone=getattr(order, "customer_phone", None),
                    delivery_address=getattr(order, "delivery_address", None),
                    kitchen_note=getattr(order, "kitchen_note", None),
                    table_id=order.table_id,
                    table_number=table_num,
                    waiter_id=order.waiter_id,
                    waiter_name=waiter_name,
                    status=order.status,
                    total=order.total,
                    subtotal=order.subtotal or 0,
                    service_fee_percent=order_fee_percent(order),
                    service_fee_amount=order.service_fee_amount or 0,
                    service_fee_fixed=order.service_fee_fixed or 0,
                    precheck_at=order.precheck_at,
                    precheck_locked=bool(order.precheck_locked),
                    guest_count=order.guest_count or 1,
                    delivery_fee_mode=order.delivery_fee_mode,
                    discount=order.discount or 0,
                    advance_amount=(order.advance_amount or 0) if order.is_paid else
                                   ((order.table.deposit_amount or 0) if order.table else 0),
                    items_count=items_count,
                    items=items_resp,
                    is_paid=bool(order.is_paid),
                    payment_method=order.payment_method or "cash",
                    call_waiter=bool(order.call_waiter),
                    call_status=order.call_status,
                    call_note=order.call_note,
                    created_at=order.created_at,
                    ready_at=order.ready_at,
                    served_at=order.served_at,
                )
            )
        return summaries

    async def get_stale_orders(
        self,
        current_user: User = None,
    ):
        """
        12 soatdan beri ochiq (is_paid=False, status != CANCELLED) qolgan buyurtmalar ro'yxati.
        Faqat admin, cashier va developer rollari uchun.
        """
        db = self.db
        now = datetime.now(timezone.utc)
        cutoff = now - timedelta(hours=12)

        query = (
            select(Order)
            .options(
                selectinload(Order.table),
                selectinload(Order.waiter),
            )
            .where(
                or_(Order.is_paid == False, Order.is_paid.is_(None)),
                Order.status != OrderStatus.CANCELLED,
                Order.created_at <= cutoff,
            )
        )

        if current_user.role != UserRole.DEVELOPER:
            query = query.where(Order.restaurant_id == current_user.restaurant_id)

        query = query.order_by(Order.created_at.asc())
        result = await db.execute(query)
        orders = result.scalars().all()

        stale_list = []
        for o in orders:
            # Stol ma'lumotini aniqlash
            stol_str = None
            if o.table:
                stol_str = str(o.table.number) if o.table.number is not None else (o.table.name or None)
            elif o.table_id:
                stol_str = str(o.table_id)

            # Ofitsiant nomi
            waiter_name = o.waiter_name_snapshot
            if waiter_name is None and o.waiter:
                waiter_name = o.waiter.full_name or o.waiter.username

            # Yoshini hisoblash
            if o.created_at:
                created = o.created_at
                if created.tzinfo is None:
                    created = created.replace(tzinfo=timezone.utc)
                delta = now - created
                total_seconds = max(0, int(delta.total_seconds()))
                hours = total_seconds // 3600
                minutes = (total_seconds % 3600) // 60
                yoshi = f"{hours} soat {minutes} daqiqa"
            else:
                yoshi = "Noma'lum"

            stale_list.append(
                StaleOrderResponse(
                    id=o.id,
                    order_number=o.order_number,
                    stol=stol_str,
                    ofitsiant=waiter_name,
                    summa=float(o.total or 0.0),
                    yoshi=yoshi,
                )
            )

        return stale_list

    async def get_order(
        self,
        order_id: int,
        qr_token: Optional[str] = None,
        current_user: Optional[User] = None,
    ):
        """Buyurtma holatini ko'rish (mijoz va xodimlar uchun)"""
        db = self.db
        order = await load_order_full(db, order_id)
        if not order:
            raise HTTPException(status_code=404, detail="Buyurtma topilmadi")

        # Autentifikatsiyasiz mijoz (token yo'q bo'lsa)
        if not current_user:
            # ?qr_token= shu stolning qr_token iga teng bo'lishi shart, aks holda 403
            if not order.table or not order.table.qr_token or not qr_token or qr_token != order.table.qr_token:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Ushbu buyurtmani ko'rish uchun yaroqli qr_token talab qilinadi",
                )

            now = datetime.now(timezone.utc)
            order_time = order.created_at if (order.created_at and order.created_at.tzinfo) else (
                order.created_at.replace(tzinfo=timezone.utc) if order.created_at else now
            )
            age_seconds = (now - order_time).total_seconds()
            if order.is_paid and age_seconds > 86400:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Tarixiy yopilgan buyurtmalarni faqat xodimlar ko'rishi mumkin",
                )

        resp = build_order_response(order)
        if not current_user:
            resp = sanitize_order_response_for_guest(resp)
        return resp
