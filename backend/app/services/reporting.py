"""Request-scoped stats operations. HTTP dependencies are resolved by the router."""
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func, and_, case
from datetime import timedelta
from typing import Optional
from app.core.timeutil import to_uz, uz_now, uz_day_bounds_utc
from app.models.order import Order, OrderItem, OrderStatus
from app.models.menu import MenuItem
from app.models.table import Table
from app.models.user import User, UserRole, StaffStatusFilter
from app.models.review import Review
from app.services.stats_support import (
    _report_date_bounds,
)


class ReportingService:
    def __init__(self, db: AsyncSession):
        self.db = db

    async def get_dashboard(self, restaurant_id: int, current_user: User=None):
        """Asosiy statistika (kunlik)"""
        db = self.db
        # Bugungi kun chegaralari (UZ 00:00:00 - 24:00:00 ga mos UTC vaqt)
        today_start_utc, today_end_utc = uz_day_bounds_utc()

        # Bugungi buyurtmalar
        today_orders = await db.execute(
            select(func.count(Order.id), func.sum(Order.total))
            .where(
                Order.restaurant_id == restaurant_id,
                Order.created_at >= today_start_utc,
                Order.created_at < today_end_utc,
                Order.status != OrderStatus.CANCELLED,
            )
        )
        orders_count, order_total_amount = today_orders.one()
        paid_time = func.coalesce(Order.closed_at, Order.created_at)
        paid = (await db.execute(select(func.coalesce(func.sum(Order.total), 0),
            func.coalesce(func.sum(Order.cash_amount), 0)).where(
                Order.restaurant_id == restaurant_id, Order.is_paid == True,
                Order.status != OrderStatus.CANCELLED,
                paid_time >= today_start_utc, paid_time < today_end_utc))).one()
        open_accounts_total = await db.scalar(select(func.coalesce(func.sum(Order.total), 0)).where(
            Order.restaurant_id == restaurant_id, Order.is_paid == False,
            Order.status.notin_([OrderStatus.PAID, OrderStatus.CANCELLED])))
        from app.core.deposits import extra_cash_in_range
        deposit_cash, debt_collections = await extra_cash_in_range(db, restaurant_id, today_start_utc, today_end_utc)

        # Aktiv buyurtmalar (hozir)
        active_orders = await db.execute(
            select(func.count(Order.id)).where(
                Order.restaurant_id == restaurant_id,
                Order.status.in_([OrderStatus.PENDING, OrderStatus.CONFIRMED, OrderStatus.PREPARING]),
            )
        )
        active_count = active_orders.scalar()

        # Tayyor buyurtmalar
        ready_orders = await db.execute(
            select(func.count(Order.id)).where(
                Order.restaurant_id == restaurant_id,
                Order.status == OrderStatus.READY,
            )
        )
        ready_count = ready_orders.scalar()

        # Jami stollar
        tables_count = await db.execute(
            select(func.count(Table.id)).where(Table.restaurant_id == restaurant_id)
        )

        return {
            "today": {
                "orders_count": orders_count or 0,
                "total_revenue": round(float(paid[0]), 2),
                "order_total_amount": round(float(order_total_amount or 0), 2),
                "open_accounts_total": round(float(open_accounts_total or 0), 2),
                "cash_in_drawer": round(float(paid[1]) + deposit_cash + debt_collections, 2),
                "active_orders": active_count or 0,
                "ready_orders": ready_count or 0,
            },
            "tables_total": tables_count.scalar() or 0,
        }

    async def get_top_items(
        self,
        restaurant_id: int,
        limit: int = None,
        days: int = None,
        current_user: User = None,
    ):
        """Qaysi taomdan ko'p sotilyapti"""
        db = self.db
        today_uz = uz_now().date()
        since_uz = today_uz - timedelta(days=days)
        since_utc, _ = uz_day_bounds_utc(since_uz)

        result = await db.execute(
            select(
                MenuItem.id,
                MenuItem.name,
                MenuItem.price,
                MenuItem.image_url,
                func.sum(OrderItem.quantity).label("total_quantity"),
                func.sum(OrderItem.total_price).label("total_revenue"),
            )
            .join(OrderItem, OrderItem.menu_item_id == MenuItem.id)
            .join(Order, Order.id == OrderItem.order_id)
            .where(
                Order.restaurant_id == restaurant_id,
                Order.created_at >= since_utc,
                Order.status != OrderStatus.CANCELLED,
            )
            .group_by(MenuItem.id, MenuItem.name, MenuItem.price, MenuItem.image_url)
            .order_by(func.sum(OrderItem.quantity).desc())
            .limit(limit)
        )

        return [
            {
                "id": row.id,
                "name": row.name,
                "price": row.price,
                "image_url": row.image_url,
                "total_quantity": int(row.total_quantity or 0),
                "total_revenue": round(float(row.total_revenue or 0), 2),
            }
            for row in result.all()
        ]

    async def get_revenue_chart(self, restaurant_id: int, days: int=None, current_user: User=None):
        """Har kunlik daromad (grafik uchun bitta SQL so'rov bilan)"""
        db = self.db
        today_uz = uz_now().date()
        first_day_uz = today_uz - timedelta(days=days - 1)
        start_utc, _ = uz_day_bounds_utc(first_day_uz)

        # Kun bo'yicha guruhlashda func.date(Order.created_at, '+5 hours') ishlatiladi (UZ kuni bo'yicha)
        paid_time = func.coalesce(Order.closed_at, Order.created_at)
        date_col = (func.date(func.timezone('Asia/Tashkent', paid_time))
                    if db.bind.dialect.name == 'postgresql'
                    else func.date(paid_time, "+5 hours")).label("order_date")
        result = await db.execute(
            select(date_col, func.count(Order.id), func.sum(Order.total))
            .where(
                Order.restaurant_id == restaurant_id,
                paid_time >= start_utc,
                paid_time < uz_day_bounds_utc(today_uz)[1],
                Order.is_paid == True,
                Order.status != OrderStatus.CANCELLED,
            )
            .group_by(date_col)
        )
        daily_stats = {
            str(row[0]): {"orders": row[1] or 0, "revenue": round(float(row[2] or 0), 2)}
            for row in result.all()
        }

        data = []
        for i in range(days - 1, -1, -1):
            day_str = (today_uz - timedelta(days=i)).strftime("%Y-%m-%d")
            stats = daily_stats.get(day_str, {"orders": 0, "revenue": 0.0})
            data.append({
                "date": day_str,
                "orders": stats["orders"],
                "revenue": stats["revenue"],
            })

        return data

    async def get_waiter_performance(self, restaurant_id: int, days: int=None, current_user: User=None):
        """Har bir ofitsiantning ishlash statistikasi (tanlangan davr bo'yicha)"""
        db = self.db
        if current_user.role != UserRole.DEVELOPER:
            restaurant_id = current_user.restaurant_id
        today_uz = uz_now().date()
        since_uz = today_uz - timedelta(days=days)
        since_utc, _ = uz_day_bounds_utc(since_uz)

        # Bug 8 fix: Sana filtri JOIN ON shartida to'g'ri qo'llanilgan.
        # OUTER JOIN bilan bu shunday ishlaydi: sana filtridan tashqaridagi buyurtmalar
        # NULL qaytaradi va count(Order.id) ularni 0 sifatida hisoblaydi — BU TO'G'RI.
        # Qo'shimcha tuzatishlar:
        #   1) Order.status filtri — faqat SERVED/PAID buyurtmalar hisoblansin (bekor qilinganlar emas)
        #   2) Review uchun ham sana filtri to'g'ri qo'llanilgan (allaqachon bor edi)
        completed_statuses = [OrderStatus.SERVED, OrderStatus.PAID]
        sales = select(Order.waiter_id.label('waiter_id'),
            func.count(Order.id).label('orders_served'),
            func.sum(Order.total).label('total_revenue')).where(
            Order.restaurant_id == restaurant_id, Order.created_at >= since_utc,
            Order.status.in_(completed_statuses)).group_by(Order.waiter_id).subquery()
        ratings = select(Review.waiter_id.label('waiter_id'),
            func.avg(Review.service_rating).label('avg_rating')).where(
            Review.restaurant_id == restaurant_id, Review.created_at >= since_utc
        ).group_by(Review.waiter_id).subquery()

        result = await db.execute(
            select(
                User.id,
                User.full_name,
                User.username,
                func.coalesce(sales.c.orders_served, 0).label("orders_served"),
                func.coalesce(sales.c.total_revenue, 0.0).label("total_revenue"),
                func.coalesce(ratings.c.avg_rating, 0.0).label("avg_rating"),
            )
            .outerjoin(sales, sales.c.waiter_id == User.id)
            .outerjoin(ratings, ratings.c.waiter_id == User.id)
            .where(
                User.restaurant_id == restaurant_id,
                User.role == UserRole.WAITER,
                User.is_active == True,  # Faqat faol ofitsiantlar
            )
            .order_by(func.coalesce(sales.c.orders_served, 0).desc(), User.id)
        )

        return [
            {
                "id": row.id,
                "name": row.full_name or row.username,
                "orders_served": int(row.orders_served or 0),
                "total_revenue": round(float(row.total_revenue or 0), 2),
                "avg_rating": round(float(row.avg_rating or 0), 2),
                "period_days": days,
            }
            for row in result.all()
        ]

    async def get_payments_report(
        self,
        restaurant_id: int,
        start_date: Optional[str] = None,
        end_date: Optional[str] = None,
        waiter_id: Optional[int] = None,
        limit: int = 50,
        before_id: Optional[int] = None,
        search: str = '',
        waiter_search: str = '',
        current_user: User = None,
    ):
        db = self.db
        from app.core.payment_reports import payment_page, report_scope
        s_date, e_date, start_utc, end_utc = _report_date_bounds(start_date, end_date)
        restaurant_id, waiter_id = report_scope(restaurant_id, waiter_id, current_user)
        result = await payment_page(db, restaurant_id, waiter_id, start_utc, end_utc,
                                    search, waiter_search, limit, before_id)
        return {**result,
            'start_date': (s_date or to_uz(start_utc).date()).isoformat(),
            'end_date': (e_date or (to_uz(end_utc)-timedelta(seconds=1)).date()).isoformat()}

    async def export_payments(
        self,
        restaurant_id: int,
        start_date: Optional[str] = None,
        end_date: Optional[str] = None,
        waiter_id: Optional[int] = None,
        search: str = '',
        waiter_search: str = '',
        current_user: User = None,
    ):
        db = self.db
        from app.core.payment_reports import payment_csv, report_scope
        _, _, start_utc, end_utc = _report_date_bounds(start_date, end_date)
        restaurant_id, waiter_id = report_scope(restaurant_id, waiter_id, current_user)
        return await payment_csv(db, restaurant_id, waiter_id, start_utc, end_utc, search, waiter_search)

    async def get_waiter_kpi_detail(
        self,
        restaurant_id: int,
        start_date: Optional[str] = None,
        end_date: Optional[str] = None,
        staff_status: StaffStatusFilter = 'active',
        current_user: User = None,
        from_at: Optional[str] = None,
        to_at: Optional[str] = None,
    ):
        """Ofitsiantlarning aniq savdosi, xizmat haqi va daromadlari tahlili (bitta SQL query bilan)"""
        db = self.db
        if current_user.role != UserRole.DEVELOPER:
            restaurant_id = current_user.restaurant_id
        if from_at is not None or to_at is not None:
            from app.services.reporting_periods import report_period
            start_utc, end_utc = report_period(from_at=from_at, to_at=to_at)
        else:
            _, _, start_utc, end_utc = _report_date_bounds(start_date, end_date)

        query = (
            select(
                User.id,
                func.coalesce(User.released_username, User.username).label("username"),
                User.full_name,
                User.commission_percent,
                func.count(Order.id).label("orders_count"),
                func.coalesce(func.sum(Order.total), 0.0).label("total_sales"),
                func.coalesce(func.sum(case((Order.delivery_fee_mode.is_(None), Order.service_fee_amount), else_=0)), 0.0).label("total_service_fee"),
                func.coalesce(func.sum(Order.waiter_share_amount), 0.0).label("earned_share"),
                User.employment_status.label("employment_status"),
                func.coalesce(func.sum(case((Order.delivery_fee_mode.is_not(None), Order.service_fee_amount), else_=0)), 0.0).label("total_delivery_fee"),
            )
            .outerjoin(
                Order,
                and_(
                    Order.waiter_id == User.id,
                    Order.restaurant_id == restaurant_id,
                    func.coalesce(Order.closed_at, Order.created_at) >= start_utc,
                    func.coalesce(Order.closed_at, Order.created_at) < end_utc,
                    Order.status.in_([OrderStatus.PAID, OrderStatus.SERVED]),
                    Order.is_paid == True,
                ),
            )
            .where(
                User.restaurant_id == restaurant_id,
                User.role == UserRole.WAITER,
            )
            .group_by(User.id)
            .order_by(User.id)
        )
        if staff_status != "all":
            query = query.where(User.employment_status == staff_status)
        res = await db.execute(query)

        kpi_list = []
        from app.models.audit_log import AuditLog
        cancellation_counts=dict((await db.execute(select(AuditLog.user_id,func.count(AuditLog.id)).where(
            AuditLog.restaurant_id==restaurant_id,AuditLog.created_at>=start_utc,AuditLog.created_at<end_utc,
            AuditLog.action.in_(['delete_kitchen_item','cancel_kitchen_item_qty'])).group_by(AuditLog.user_id))).all())
        for row in res.all():
            kpi_list.append({
                "waiter_id": row[0],
                "username": row[1],
                "full_name": row[2],
                "commission_percent": row[3] or 0.0,
                "orders_count": int(row[4] or 0),
                "total_sales": float(row[5] or 0.0),
                "total_service_fee": float(row[6] or 0.0),
                "total_delivery_fee": float(row.total_delivery_fee or 0.0),
                "earned_share": float(row[7] or 0.0),
                "employment_status": row.employment_status,
                "cancellation_events": int(cancellation_counts.get(row[0],0)),
            })

        return kpi_list
