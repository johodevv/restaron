import logging
from fastapi import HTTPException, status
from typing import List, Optional
from pydantic import BaseModel, Field
from app.models.user import User

"""
Foydalanuvchilar API — Admin va Developer tomonidan boshqarish
VAZIFA 10A: foydalanuvchilar boshqaruvi va xavfsizlik cheklovlari
"""


def pos_preferences(user):
    return {'favorite_menu_ids': user.pos_favorites or [],
            'menu_quantities': user.pos_menu_quantities is not False}


async def notify_session_revoked(user):
    # Delivery is best-effort after commit. HTTP and WS auth also check persisted state.
    from app.websockets.manager import manager
    try:
        await manager.send_to_user(user.restaurant_id or 1, user.id, {"type":"session_revoked", "user_id":user.id})
    except Exception:
        logging.getLogger(__name__).warning("Staff session notification could not be delivered", exc_info=True)
    finally:
        await manager.disconnect_user(user.id)


def check_user_access(current_user: User, target_user: User) -> None:
    """
    Ruxsatlarni tekshirish:
    - Developer barcha foydalanuvchilarni ko'radi va boshqaradi.
    - Admin developer rolli foydalanuvchiga tegolmaydi (403).
    - Admin faqat o'z restoranidagi foydalanuvchilarni ko'radi va boshqaradi (403).
    """
    current_role = current_user.role.value if hasattr(current_user.role, "value") else str(current_user.role)
    target_role = target_user.role.value if hasattr(target_user.role, "value") else str(target_user.role)

    if current_role == "developer":
        return

    # Admin developer rolli foydalanuvchiga tegolmasin
    if target_role == "developer":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Admin developer rolli foydalanuvchini ko'rish yoki boshqarish huquqiga ega emas",
        )

    # Admin faqat o'z restoranidagi foydalanuvchilarni boshqara oladi
    if target_user.restaurant_id != current_user.restaurant_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Siz faqat o'z restoraningizdagi foydalanuvchilarni boshqara olasiz",
        )
