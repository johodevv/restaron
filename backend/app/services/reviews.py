"""Request-scoped reviews operations. HTTP dependencies are resolved by the router."""
from fastapi import HTTPException
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from typing import Optional
from app.models.review import Review
from app.models.menu import MenuItem
from app.models.order import Order
from app.models import RestaurantSettings, Category, Table
from app.schemas.review import (
    ReviewCreate,
)


class ReviewService:
    def __init__(self, db: AsyncSession):
        self.db = db

    async def create_review(self, payload: ReviewCreate):
        """Mijoz taom va/yoki ofitsiantga baho beradi (auth kerak emas)"""
        db = self.db
        settings = await db.scalar(select(RestaurantSettings).where(
            RestaurantSettings.restaurant_id == payload.restaurant_id))
        if not settings or not settings.allow_reviews:
            raise HTTPException(403, "Baholash o'chirilgan")
        order = await db.scalar(select(Order).where(Order.id == payload.order_id,
            Order.restaurant_id == payload.restaurant_id))
        if not order:
            raise HTTPException(404, "Baholanadigan buyurtma topilmadi")
        table = await db.scalar(select(Table).where(Table.id == order.table_id,
            Table.restaurant_id == payload.restaurant_id, Table.qr_token == payload.qr_token)) if payload.qr_token else None
        if not table:
            raise HTTPException(403, "Baholash uchun stolning QR kodi talab qilinadi")
        if payload.waiter_id is not None and payload.waiter_id != order.waiter_id:
            raise HTTPException(400, "Ofitsiant ushbu buyurtmaga mos emas")
        if payload.menu_item_id is not None:
            from app.models.order import OrderItem
            item_id = await db.scalar(select(MenuItem.id).join(Category).where(
                MenuItem.id == payload.menu_item_id, Category.restaurant_id == payload.restaurant_id,
                MenuItem.id.in_(select(OrderItem.menu_item_id).where(OrderItem.order_id == order.id))))
            if item_id is None:
                raise HTTPException(404, "Taom ushbu buyurtmada topilmadi")
        if await db.scalar(select(Review.id).where(Review.order_id == order.id,
                Review.menu_item_id == payload.menu_item_id).limit(1)):
            raise HTTPException(409, "Bu buyurtmaga baho allaqachon berilgan")
        overall = None
        ratings = [r for r in [payload.food_rating, payload.service_rating] if r]
        if ratings:
            overall = sum(ratings) / len(ratings)

        review = Review(
            restaurant_id=payload.restaurant_id,
            order_id=payload.order_id,
            menu_item_id=payload.menu_item_id,
            food_rating=payload.food_rating,
            food_comment=payload.food_comment or payload.comment,
            waiter_id=payload.waiter_id,
            service_rating=payload.service_rating,
            service_comment=payload.service_comment or payload.comment,
            overall_rating=overall,
            customer_name=payload.customer_name,
        )
        db.add(review)

        # Taom o'rtacha reytingini yangilash
        if payload.menu_item_id and payload.food_rating:
            item_result = await db.execute(
                select(MenuItem).where(MenuItem.id == payload.menu_item_id)
            )
            menu_item = item_result.scalar_one_or_none()
            if menu_item:
                new_count = menu_item.rating_count + 1
                new_avg = (menu_item.avg_rating * menu_item.rating_count + payload.food_rating) / new_count
                menu_item.avg_rating = round(new_avg, 2)
                menu_item.rating_count = new_count

        await db.flush()
        return {"success": True, "message": "Rahmat! Fikringiz qabul qilindi."}

    async def list_reviews(self, restaurant_id: Optional[int]=None, current_user=None):
        db = self.db
        target_id = restaurant_id or current_user.restaurant_id or 1
        result = await db.execute(
            select(Review)
            .where(Review.restaurant_id == target_id, Review.is_published == True)
            .order_by(Review.created_at.desc())
            .limit(100)
        )
        reviews = result.scalars().all()
        return [
            {
                "id": r.id,
                "food_rating": r.food_rating,
                "food_comment": r.food_comment,
                "service_rating": r.service_rating,
                "service_comment": r.service_comment,
                "comment": r.food_comment or r.service_comment,
                "overall_rating": r.overall_rating,
                "customer_name": r.customer_name,
                "created_at": r.created_at,
            }
            for r in reviews
        ]
