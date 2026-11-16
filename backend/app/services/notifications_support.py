from fastapi import HTTPException
from sqlalchemy import delete, or_
from datetime import datetime, timezone, timedelta
from app.core.database import write_session
from app.models.notification import Notification, NotificationTarget
from app.models.user import UserRole

"""
Bildirishnomalar API
"""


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
