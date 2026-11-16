from fastapi import APIRouter, Depends, Query, BackgroundTasks, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, update, delete, or_
from typing import List, Optional
from datetime import datetime, timezone, timedelta

from app.core.database import get_db, write_session
from app.core.security import get_current_user
from app.models.notification import Notification, NotificationTarget
from app.models.user import User, UserRole


from app.services.notifications_support import (
    check_restaurant,
    visible_notifications,
    _cleanup_old_notifications,
)
from app.services.notifications import NotificationService

router = APIRouter(prefix="/notifications", tags=["🔔 Bildirishnomalar"])


# -------------------------------------------------------------------
# 🧹 YORDAMCHI: Eski bildirishnomalarni o'chirish (Problem 10)
# -------------------------------------------------------------------


# Har 50-so'rovdan birida eski bildirishnomalarni tozalash uchun counter
import random

@router.get("/", summary="Bildirishnomalar ro'yxati")
async def list_notifications(
    restaurant_id: int,
    background_tasks: BackgroundTasks,
    unread_only: bool = False,
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    db: AsyncSession = Depends(get_db, scope="function"),
    current_user: User = Depends(get_current_user),
):
    return await NotificationService(db).list_notifications(
        restaurant_id=restaurant_id,
        background_tasks=background_tasks,
        unread_only=unread_only,
        limit=limit,
        offset=offset,
        current_user=current_user,
    )


@router.patch("/{notification_id}/read", summary="O'qildi deb belgilash")
async def mark_read(
    notification_id: int,
    db: AsyncSession = Depends(get_db, scope="function"),
    current_user: User = Depends(get_current_user),
):
    return await NotificationService(db).mark_read(notification_id=notification_id, current_user=current_user)


@router.patch("/mark-all-read", summary="Hammasini o'qildi belgilash")
async def mark_all_read(
    restaurant_id: int,
    db: AsyncSession = Depends(get_db, scope="function"),
    current_user: User = Depends(get_current_user),
):
    return await NotificationService(db).mark_all_read(restaurant_id=restaurant_id, current_user=current_user)


@router.delete("/cleanup", summary="Eski bildirishnomalarni tozalash (Admin)")
async def cleanup_old_notifications(
    restaurant_id: int,
    days: int = Query(default=7, ge=1, le=365),
    db: AsyncSession = Depends(get_db, scope="function"),
    current_user: User = Depends(get_current_user),
):
    """
    Admin uchun: O'qilgan va `days` kundan oshgan bildirishnomalarni bazadan o'chiradi.
    Default: 7 kun. Max: 365 kun.
    Faqat admin yoki manager roli uchun.
    """
    return await NotificationService(db).cleanup_old_notifications(
        restaurant_id=restaurant_id,
        days=days,
        current_user=current_user,
    )
