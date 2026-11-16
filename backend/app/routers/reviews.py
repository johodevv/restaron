from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, update
from pydantic import BaseModel, Field
from typing import Optional, List

from app.core.database import get_db
from app.core.security import require_role
from app.models.review import Review
from app.models.menu import MenuItem
from app.models.order import Order
from app.models import RestaurantSettings, Category, Table
from app.models.user import User, UserRole
from app.core.rate_limit import RateLimiter


from app.schemas.review import (
    ReviewCreate,
)
from app.services.reviews import ReviewService

router = APIRouter(prefix="/reviews", tags=["⭐ Baholash"])


@router.post("/", status_code=201, summary="Baho qo'yish (mijoz)", dependencies=[Depends(RateLimiter(times=20, seconds=60))])
async def create_review(payload: ReviewCreate, db: AsyncSession = Depends(get_db, scope="function")):
    """Mijoz taom va/yoki ofitsiantga baho beradi (auth kerak emas)"""
    return await ReviewService(db).create_review(payload=payload)


@router.get("/", summary="Restoran reytinglari (query param)")
@router.get("/restaurant/{restaurant_id}", summary="Restoran reytinglari (path param)")
async def list_reviews(
    restaurant_id: Optional[int] = None,
    db: AsyncSession = Depends(get_db, scope="function"),
    current_user=Depends(require_role("admin", "developer")),
):
    return await ReviewService(db).list_reviews(restaurant_id=restaurant_id, current_user=current_user)
