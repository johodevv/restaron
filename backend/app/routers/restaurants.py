from datetime import datetime, timezone
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func
from sqlalchemy.orm import selectinload
from pydantic import BaseModel, Field
from typing import Optional, List, Literal

from app.core.database import get_db
from app.core.security import require_role, get_optional_current_user
from app.models.restaurant import Restaurant, RestaurantSettings
from app.models.commission import CommissionLog
from app.models.order import Order, OrderStatus
from app.models.user import User
from app.core.receipt_styles import ReceiptAppearance, layout_settings, validate_fonts


from app.schemas.restaurant import (
    RestaurantCreate,
    RestaurantUpdate,
    SettingsUpdate,
    CommissionPayRequest,
    CommissionRateUpdate,
)
from app.services.restaurant import RestaurantService

router = APIRouter(prefix="/restaurants", tags=["🏪 Restoran"])


@router.post("/", status_code=201, summary="Yangi restoran yaratish")
async def create_restaurant(
    payload: RestaurantCreate,
    db: AsyncSession = Depends(get_db, scope="function"),
    current_user: User = Depends(require_role("developer")),
):
    """Faqat developer yangi restoran qo'sha oladi"""
    return await RestaurantService(db).create_restaurant(payload=payload, current_user=current_user)


@router.get("/", summary="Restoranlar ro'yxati")
async def list_restaurants(
    db: AsyncSession = Depends(get_db, scope="function"),
    current_user: User = Depends(require_role("developer")),
):
    return await RestaurantService(db).list_restaurants(current_user=current_user)


@router.get("/{restaurant_id}", summary="Restoran ma'lumoti")
async def get_restaurant(
    restaurant_id: int,
    db: AsyncSession = Depends(get_db, scope="function"),
    current_user = Depends(get_optional_current_user),
):
    return await RestaurantService(db).get_restaurant(restaurant_id=restaurant_id, current_user=current_user)


@router.patch("/{restaurant_id}", summary="Restoran ma'lumotlarini yangilash")
async def update_restaurant(
    restaurant_id: int,
    payload: RestaurantUpdate,
    db: AsyncSession = Depends(get_db, scope="function"),
    current_user: User = Depends(require_role("admin", "developer")),
):
    return await RestaurantService(db).update_restaurant(
        restaurant_id=restaurant_id,
        payload=payload,
        current_user=current_user,
    )


@router.patch("/{restaurant_id}/settings", summary="Restoran sozlamalari")
async def update_settings(
    restaurant_id: int,
    payload: SettingsUpdate,
    db: AsyncSession = Depends(get_db, scope="function"),
    current_user: User = Depends(require_role("admin", "developer")),
):
    return await RestaurantService(db).update_settings(
        restaurant_id=restaurant_id,
        payload=payload,
        current_user=current_user,
    )


# ─── Developer: Komissiya va Platforma Monitoringi ─────────


@router.get("/commissions/summary", summary="Platforma komissiyalari xulosasi (Developer)")
async def get_commissions_summary(
    db: AsyncSession = Depends(get_db, scope="function"),
    current_user: User = Depends(require_role("developer")),
):
    """Barcha restoranlar bo'yicha umumiy aylanma va komissiyalar hisoboti"""
    return await RestaurantService(db).get_commissions_summary(current_user=current_user)


@router.post("/{restaurant_id}/commission/pay", summary="Komissiya to'lovini qayd etish (Developer)")
async def record_commission_payment(
    restaurant_id: int,
    payload: CommissionPayRequest,
    db: AsyncSession = Depends(get_db, scope="function"),
    current_user: User = Depends(require_role("developer")),
):
    """Restoran dasturchiga komissiya to'laganini qayd qilish"""
    return await RestaurantService(db).record_commission_payment(
        restaurant_id=restaurant_id,
        payload=payload,
        current_user=current_user,
    )


@router.patch("/{restaurant_id}/commission-rate", summary="Komissiya foizini o'zgartirish (Developer)")
async def update_commission_rate(
    restaurant_id: int,
    payload: CommissionRateUpdate,
    db: AsyncSession = Depends(get_db, scope="function"),
    current_user: User = Depends(require_role("developer")),
):
    return await RestaurantService(db).update_commission_rate(
        restaurant_id=restaurant_id,
        payload=payload,
        current_user=current_user,
    )


@router.patch("/{restaurant_id}/toggle-status", summary="Restoran holatini yoqish/o'chirish (Developer)")
async def toggle_restaurant_status(
    restaurant_id: int,
    db: AsyncSession = Depends(get_db, scope="function"),
    current_user: User = Depends(require_role("developer")),
):
    return await RestaurantService(db).toggle_restaurant_status(restaurant_id=restaurant_id, current_user=current_user)
