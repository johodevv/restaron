"""Request-scoped notifications operations. HTTP dependencies are resolved by the router."""
from fastapi import BackgroundTasks, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, update, delete
from datetime import datetime, timezone, timedelta
from app.models.notification import Notification
from app.models.user import User, UserRole
import random
from app.services.notifications_support import (
    _cleanup_old_notifications,
    check_restaurant,
    visible_notifications,
)


class NotificationService:
    def __init__(self, db: AsyncSession):
        self.db = db

    async def list_notifications(
        self,
        restaurant_id: int,
        background_tasks: BackgroundTasks,
        unread_only: bool = False,
        limit: int = None,
        offset: int = None,
        current_user: User = None,
    ):
        db = self.db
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

    async def mark_read(self, notification_id: int, current_user: User=None):
        db = self.db
        result = await db.execute(
            update(Notification)
            .where(Notification.id == notification_id, *visible_notifications(current_user))
            .values(is_read=True, read_at=datetime.now(timezone.utc))
        )
        if not result.rowcount:
            raise HTTPException(404, 'Bildirishnoma topilmadi')
        return {"success": True}

    async def mark_all_read(self, restaurant_id: int, current_user: User=None):
        db = self.db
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

    async def cleanup_old_notifications(self, restaurant_id: int, days: int=None, current_user: User=None):
        """
        Admin uchun: O'qilgan va `days` kundan oshgan bildirishnomalarni bazadan o'chiradi.
        Default: 7 kun. Max: 365 kun.
        Faqat admin yoki manager roli uchun.
        """
        db = self.db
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
