"""Request-scoped restaurants operations. HTTP dependencies are resolved by the router."""
from datetime import datetime, timezone
from fastapi import HTTPException
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func
from sqlalchemy.orm import selectinload
from app.models.restaurant import Restaurant, RestaurantSettings
from app.models.commission import CommissionLog
from app.models.order import Order, OrderStatus
from app.models.user import User
from app.core.receipt_styles import layout_settings, validate_fonts
from app.schemas.restaurant import (
    CommissionPayRequest,
    CommissionRateUpdate,
    RestaurantCreate,
    RestaurantUpdate,
    SettingsUpdate,
)


class RestaurantService:
    def __init__(self, db: AsyncSession):
        self.db = db

    async def create_restaurant(self, payload: RestaurantCreate, current_user: User=None):
        """Faqat developer yangi restoran qo'sha oladi"""
        db = self.db
        # Slug tekshirish
        result = await db.execute(select(Restaurant).where(Restaurant.slug == payload.slug))
        if result.scalar_one_or_none():
            raise HTTPException(status_code=409, detail="Bu slug allaqachon mavjud")

        restaurant = Restaurant(**payload.model_dump())
        db.add(restaurant)
        await db.flush()

        # Default sozlamalar
        settings_obj = RestaurantSettings(restaurant_id=restaurant.id)
        db.add(settings_obj)

        await db.flush()
        await db.refresh(restaurant)
        return {"id": restaurant.id, "name": restaurant.name, "slug": restaurant.slug}

    async def list_restaurants(self, current_user: User=None):
        db = self.db
        result = await db.execute(select(Restaurant).order_by(Restaurant.created_at.desc()))
        restaurants = result.scalars().all()
        return [
            {
                "id": r.id,
                "name": r.name,
                "slug": r.slug,
                "is_active": r.is_active,
                "total_revenue": r.total_revenue,
                "commission_percent": r.commission_percent,
                "created_at": r.created_at,
            }
            for r in restaurants
        ]

    async def get_restaurant(self, restaurant_id: int, current_user=None):
        db = self.db
        result = await db.execute(
            select(Restaurant)
            .options(selectinload(Restaurant.settings))
            .where(Restaurant.id == restaurant_id)
        )
        r = result.scalar_one_or_none()
        if not r:
            raise HTTPException(status_code=404, detail="Restoran topilmadi")
        public_fields = ('id', 'name', 'slug', 'description', 'logo_url', 'address', 'phone', 'email', 'is_active')
        result = {field: getattr(r, field) for field in public_fields}
        public_settings = ('show_prices', 'allow_orders', 'allow_orders_from_qr', 'allow_call_waiter',
                           'allow_reviews', 'language', 'service_fee_percent', 'delivery_fee_mode', 'delivery_fee_value', 'direct_qr_access',
                           'allow_debt_payment', 'enable_chef_kds')
        private = current_user is not None and current_user.role in ('admin', 'developer')
        if r.settings:
            fields = [c.name for c in RestaurantSettings.__table__.columns] if private else public_settings
            result['settings'] = {field: getattr(r.settings, field) for field in fields
                                  if field not in ('telegram_bot_token', 'sms_provider_api_key')}
            result['settings']['active_themes'] = (r.settings.extra_settings or {}).get('active_themes', ['elegant-dark', 'fresh-green'])
            if private:
                for field in ('telegram_bot_token', 'sms_provider_api_key'):
                    result['settings'][field + '_configured'] = bool(getattr(r.settings, field))
        else:
            result['settings'] = None
        return result

    async def update_restaurant(self, restaurant_id: int, payload: RestaurantUpdate, current_user: User=None):
        db = self.db
        result = await db.execute(select(Restaurant).where(Restaurant.id == restaurant_id))
        r = result.scalar_one_or_none()
        if not r:
            raise HTTPException(status_code=404, detail="Restoran topilmadi")
        for field, value in payload.model_dump(exclude_unset=True).items():
            setattr(r, field, value)
        await db.flush()
        return {"success": True}

    async def update_settings(self, restaurant_id: int, payload: SettingsUpdate, current_user: User=None):
        db = self.db
        result = await db.execute(
            select(RestaurantSettings).where(RestaurantSettings.restaurant_id == restaurant_id)
        )
        settings = result.scalar_one_or_none()
        if not settings:
            raise HTTPException(status_code=404, detail="Sozlamalar topilmadi")
        for field, value in payload.model_dump(exclude_unset=True).items():
            if value is None:
                continue
            if field in ('telegram_bot_token', 'sms_provider_api_key') and not value:
                continue
            if field == 'active_themes':
                settings.extra_settings = {**(settings.extra_settings or {}), 'active_themes': list(dict.fromkeys(value))}
                continue
            setattr(settings, field, value)
        if settings.delivery_fee_mode == 'percent' and settings.delivery_fee_value > 100:
            raise HTTPException(422, 'Yetkazib berish foizi 100 dan oshmasligi kerak')
        try:
            for kind in ('customer', 'kitchen'):
                layout = layout_settings(settings, kind)
                if layout:
                    validate_fonts(layout)
        except ValueError as exc:
            raise HTTPException(422, str(exc))
        await db.flush()
        return {"success": True}

    async def get_commissions_summary(self, current_user: User=None):
        """Barcha restoranlar bo'yicha umumiy aylanma va komissiyalar hisoboti"""
        db = self.db
        restaurants_res = await db.execute(select(Restaurant).order_by(Restaurant.created_at.desc()))
        restaurants = restaurants_res.scalars().all()

        total_platform_revenue = 0.0
        total_platform_commission = 0.0
        total_paid_commission = 0.0

        breakdown = []
        for r in restaurants:
            # Ushbu restoran uchun buyurtmalar summasi
            rev_res = await db.execute(
                select(
                    func.coalesce(func.sum(Order.total), 0.0),
                    func.count(Order.id)
                ).where(
                    Order.restaurant_id == r.id,
                    Order.status.in_([OrderStatus.SERVED, OrderStatus.PAID]),
                )
            )
            rev_row = rev_res.first()
            r_revenue = float(rev_row[0]) if rev_row else 0.0
            r_orders = int(rev_row[1]) if rev_row else 0

            # Hisoblangan komissiya
            r_commission = r_revenue * (r.commission_percent / 100.0)

            # To'langan komissiya
            paid_res = await db.execute(
                select(func.coalesce(func.sum(CommissionLog.commission_amount), 0.0)).where(
                    CommissionLog.restaurant_id == r.id,
                    CommissionLog.is_paid == True
                )
            )
            r_paid = float(paid_res.scalar() or 0.0)

            total_platform_revenue += r_revenue
            total_platform_commission += r_commission
            total_paid_commission += r_paid

            breakdown.append({
                "id": r.id,
                "name": r.name,
                "slug": r.slug,
                "address": r.address,
                "phone": r.phone,
                "is_active": r.is_active,
                "commission_percent": r.commission_percent,
                "total_orders": r_orders,
                "total_revenue": r_revenue,
                "total_commission": r_commission,
                "paid_commission": r_paid,
                "pending_commission": max(0.0, r_commission - r_paid),
                "created_at": r.created_at,
            })

        return {
            "total_restaurants": len(restaurants),
            "total_platform_revenue": total_platform_revenue,
            "total_platform_commission": total_platform_commission,
            "total_paid_commission": total_paid_commission,
            "total_pending_commission": max(0.0, total_platform_commission - total_paid_commission),
            "restaurants": breakdown,
        }

    async def record_commission_payment(
        self,
        restaurant_id: int,
        payload: CommissionPayRequest,
        current_user: User = None,
    ):
        """Restoran dasturchiga komissiya to'laganini qayd qilish"""
        db = self.db
        result = await db.execute(select(Restaurant).where(Restaurant.id == restaurant_id))
        restaurant = result.scalar_one_or_none()
        if not restaurant:
            raise HTTPException(status_code=404, detail="Restoran topilmadi")

        now = datetime.now(timezone.utc)
        log = CommissionLog(
            restaurant_id=restaurant_id,
            period_start=restaurant.created_at or now,
            period_end=now,
            total_revenue=restaurant.total_revenue or 0.0,
            commission_percent=restaurant.commission_percent,
            commission_amount=payload.amount,
            total_orders=0,
            is_paid=True,
            paid_at=now,
            payment_note=payload.note or "Komissiya to'lovi qabul qilindi",
        )
        db.add(log)
        restaurant.total_commission = (restaurant.total_commission or 0.0) + payload.amount
        await db.flush()
        return {"success": True, "message": "Komissiya to'lovi muvaffaqiyatli qayd etildi"}

    async def update_commission_rate(
        self,
        restaurant_id: int,
        payload: CommissionRateUpdate,
        current_user: User = None,
    ):
        db = self.db
        result = await db.execute(select(Restaurant).where(Restaurant.id == restaurant_id))
        restaurant = result.scalar_one_or_none()
        if not restaurant:
            raise HTTPException(status_code=404, detail="Restoran topilmadi")

        restaurant.commission_percent = payload.commission_percent
        await db.flush()
        return {
            "success": True,
            "restaurant_id": restaurant_id,
            "new_commission_percent": payload.commission_percent
        }

    async def toggle_restaurant_status(self, restaurant_id: int, current_user: User=None):
        db = self.db
        result = await db.execute(select(Restaurant).where(Restaurant.id == restaurant_id))
        restaurant = result.scalar_one_or_none()
        if not restaurant:
            raise HTTPException(status_code=404, detail="Restoran topilmadi")

        restaurant.is_active = not restaurant.is_active
        await db.flush()
        return {
            "success": True,
            "restaurant_id": restaurant_id,
            "is_active": restaurant.is_active
        }
