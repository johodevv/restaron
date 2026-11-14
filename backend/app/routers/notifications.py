"""
Bildirishnomalar API
"""
from fastapi import APIRouter, Depends, Query, BackgroundTasks, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, update, delete, or_
from typing import List, Optional
from datetime import datetime, timezone, timedelta

from app.core.database import get_db, write_session
from app.core.security import get_current_user
from app.models.notification import Notification, NotificationTarget
from app.models.user import User, UserRole

router = APIRouter(prefix="/notifications", tags=["🔔 Bildirishnomalar"])


def check_restaurant(restaurant_id, user):
    if user.role != UserRole.DEVELOPER and restaurant_id != user.restaurant_id:
        raise HTTPException(404, "Restoran topilmadi")


def visible_notifications(user):
    """The same recipient predicate governs listing and both read mutations."""
    roles = {
        UserRole.WAITER: [NotificationTarget.WAITER, NotificationTarget.ALL_STAFF],
        UserRole.CHEF: [NotificationTarget.CHEF, NotificationTarget.ALL_STAFF],
        UserRole.CASHIER: [NotificationTarget.ALL_STAFF],
        UserRole.ADMIN: [NotificationTarget.ADMIN, NotificationTarget.ALL_STAFF,
                         NotificationTarget.WAITER, NotificationTarget.CHEF],
        UserRole.DEVELOPER: list(NotificationTarget),
    }
    predicates = [or_(Notification.user_id.is_(None), Notification.user_id == user.id),
        Notification.target.in_(roles.get(user.role, []))]
    if user.role != UserRole.DEVELOPER:
        predicates.append(Notification.restaurant_id == user.restaurant_id)
    if user.role == UserRole.WAITER:
        predicates.append(or_(Notification.data['waiter_id'].as_integer().is_(None),
                              Notification.data['waiter_id'].as_integer() == user.id))
    return predicates

# -------------------------------------------------------------------
# 🧹 YORDAMCHI: Eski bildirishnomalarni o'chirish (Problem 10)
# -------------------------------------------------------------------
async def _cleanup_old_notifications(
    restaurant_id: int,
    days: int = 7,
) -> int:
    """
    O'qilgan va `days` kundan oshgan bildirishnomalarni bazadan o'chiradi.
    Bu funksiya BackgroundTasks orqali chaqiriladi — alohida AsyncSessionLocal ochadi.
    """
    cutoff = datetime.now(timezone.utc) - timedelta(days=days)
    async with write_session() as bg_db:
        result = await bg_db.execute(
            delete(Notification).where(
                Notification.restaurant_id == restaurant_id,
                Notification.is_read == True,
                Notification.created_at < cutoff,
            )
        )
        await bg_db.commit()
        return result.rowcount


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
    check_restaurant(restaurant_id, current_user)
    query = select(Notification).where(
        Notification.restaurant_id == restaurant_id, *visible_notifications(current_user)
    )

    if unread_only:
        query = query.where(Notification.is_read == False)

    query = query.order_by(Notification.created_at.desc(), Notification.id.desc()).offset(offset).limit(limit)
    result = await db.execute(query)
    notifications = result.scalars().all()

    # 🧹 Avtomatik tozalash: har ~50-so'rovdan birida (2% ehtimollik)
    # Response ni bloklamaydi — fon jarayonida ishlaydi
    if random.random() < 0.02:
        background_tasks.add_task(_cleanup_old_notifications, restaurant_id)

    return [
        {
            "id": n.id,
            "type": n.type,
            "title": n.title,
            "message": n.message,
            "data": n.data,
            "is_read": n.is_read,
            "created_at": n.created_at,
        }
        for n in notifications
    ]


@router.patch("/{notification_id}/read", summary="O'qildi deb belgilash")
async def mark_read(
    notification_id: int,
    db: AsyncSession = Depends(get_db, scope="function"),
    current_user: User = Depends(get_current_user),
):
    result = await db.execute(
        update(Notification)
        .where(Notification.id == notification_id, *visible_notifications(current_user))
        .values(is_read=True, read_at=datetime.now(timezone.utc))
    )
    if not result.rowcount:
        raise HTTPException(404, 'Bildirishnoma topilmadi')
    return {"success": True}


@router.patch("/mark-all-read", summary="Hammasini o'qildi belgilash")
async def mark_all_read(
    restaurant_id: int,
    db: AsyncSession = Depends(get_db, scope="function"),
    current_user: User = Depends(get_current_user),
):
    check_restaurant(restaurant_id, current_user)
    await db.execute(
        update(Notification)
        .where(
            Notification.restaurant_id == restaurant_id,
            Notification.is_read == False,
            *visible_notifications(current_user),
        )
        .values(is_read=True, read_at=datetime.now(timezone.utc))
    )
    return {"success": True}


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
    if current_user.role not in (UserRole.ADMIN, UserRole.DEVELOPER):
        from fastapi import HTTPException, status
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Faqat admin yoki manager tozalash huquqiga ega",
        )

    check_restaurant(restaurant_id, current_user)
    cutoff = datetime.now(timezone.utc) - timedelta(days=days)
    result = await db.execute(delete(Notification).where(
        Notification.restaurant_id == restaurant_id,
        Notification.is_read == True, Notification.created_at < cutoff))
    deleted_count = result.rowcount
    return {
        "success": True,
        "deleted": deleted_count,
        "message": f"{deleted_count} ta eski bildirishnoma o'chirildi",
    }
