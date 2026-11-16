import time
import asyncio
import logging
from uuid import uuid4
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func
from typing import List, Optional
from pydantic import BaseModel, Field

from app.core.database import get_db
from app.core.security import get_password_hash, require_role, get_current_user, revoke_user_tokens
from app.core.audit import log_audit_event
from app.core.transactions import lock_rows
from app.models.user import User, UserRole, StaffStatusFilter
from app.models.restaurant import Restaurant
from app.schemas.user import StaffCredentialsUpdate, UserCreate, UserUpdate, UserResponse, UserPasswordReset
from app.core.usernames import canonical_username
from sqlalchemy.exc import IntegrityError


from app.services.users_support import (
    pos_preferences,
    notify_session_revoked,
    check_user_access,
)
from app.schemas.user import (
    PosPreferencesUpdate,
)
from app.services.staff import StaffService

router = APIRouter(prefix="/users", tags=["👤 Foydalanuvchilar"])


@router.get('/me/pos-preferences')
async def read_pos_preferences(db=Depends(get_db, scope="function"), user=Depends(require_role('waiter', 'admin', 'cashier', 'developer'))):
    return await StaffService(db).read_pos_preferences(user=user)


@router.put('/me/pos-preferences')
async def save_pos_preferences(payload: PosPreferencesUpdate, db=Depends(get_db, scope="function"),
        user=Depends(require_role('waiter', 'admin', 'cashier', 'developer'))):
    return await StaffService(db).save_pos_preferences(payload=payload, user=user)


@router.post(
    "/",
    response_model=UserResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Yangi xodim yaratish",
)
async def create_user(
    payload: UserCreate,
    db: AsyncSession = Depends(get_db, scope="function"),
    current_user: User = Depends(require_role("admin", "developer")),
):
    """
    Yangi xodim yaratish:
    - Admin faqat waiter, chef, cashier yarata oladi.
    - 'admin' va 'developer' rollarini faqat developer yarata oladi (aks holda 403).
    """
    return await StaffService(db).create_user(payload=payload, current_user=current_user)


@router.get("/", response_model=List[UserResponse], summary="Xodimlar ro'yxati")
async def list_users(
    role: Optional[UserRole] = None,
    is_active: Optional[bool] = None,
    staff_status: StaffStatusFilter = "all",
    restaurant_id: Optional[int] = None,
    db: AsyncSession = Depends(get_db, scope="function"),
    current_user: User = Depends(require_role("admin", "developer")),
):
    """Barcha xodimlar ro'yxati (admin faqat o'z restorani va no-developerlarni ko'radi)"""
    return await StaffService(db).list_users(
        role=role,
        is_active=is_active,
        staff_status=staff_status,
        restaurant_id=restaurant_id,
        current_user=current_user,
    )


@router.get("/{user_id}", response_model=UserResponse, summary="Xodim ma'lumoti")
async def get_user(
    user_id: int,
    db: AsyncSession = Depends(get_db, scope="function"),
    current_user: User = Depends(require_role("admin", "developer")),
):
    """Xodim ma'lumotlarini olish (admin faqat o'z restorani, developer emas)"""
    return await StaffService(db).get_user(user_id=user_id, current_user=current_user)


@router.patch("/{user_id}", response_model=UserResponse, summary="Xodimni yangilash")
async def update_user(
    user_id: int,
    payload: UserUpdate,
    db: AsyncSession = Depends(get_db, scope="function"),
    current_user: User = Depends(require_role("admin", "developer")),
):
    """Xodim ma'lumotlarini yangilash"""
    return await StaffService(db).update_user(user_id=user_id, payload=payload, current_user=current_user)


@router.patch("/{user_id}/credentials", response_model=UserResponse)
async def update_staff_credentials(
    user_id: int,
    payload: StaffCredentialsUpdate,
    db: AsyncSession = Depends(get_db, scope="function"),
    current_user: User = Depends(require_role("admin", "developer")),
):
    return await StaffService(db).update_credentials(user_id, payload, current_user)


@router.patch("/{user_id}/password", summary="Foydalanuvchi parolini yangilash (Admin / Developer)")
async def reset_user_password(
    user_id: int,
    payload: UserPasswordReset,
    db: AsyncSession = Depends(get_db, scope="function"),
    current_user: User = Depends(require_role("admin", "developer")),
):
    """
    Foydalanuvchi parolini o'zgartirish:
    - Admin (o'z restorani) yoki Developer;
    - Parol xeshlansin;
    - Foydalanuvchi tokenlari bekor qilinsin (revoke_user_tokens);
    - Audit: 'user_password_reset' (parol log qilinmaydi).
    """
    return await StaffService(db).reset_user_password(user_id=user_id, payload=payload, current_user=current_user)


@router.delete("/{user_id}/account", summary="Bo‘shatilgan xodim akkauntini butunlay o‘chirish")
async def purge_staff_account(
    user_id: int,
    db: AsyncSession = Depends(get_db, scope="function"),
    current_user: User = Depends(require_role("admin", "developer")),
):
    return await StaffService(db).purge_user(user_id, current_user)


@router.delete("/{user_id}", summary="Xodimni nofaol qilish")
async def delete_user(
    user_id: int,
    db: AsyncSession = Depends(get_db, scope="function"),
    current_user: User = Depends(require_role("admin", "developer")),
):
    """
    Xodimni o'chirish:
    - Qattiq o'chirish o'rniga is_active=False va tokenlarni bekor qilish;
    - O'zini o'zi nofaol qila olmasin (400);
    - Restoranning oxirgi faol admin'ini nofaol qilishga yo'l qo'yilmaydi (400);
    - Javob: Foydalanuvchi nofaol qilindi.
    """
    return await StaffService(db).delete_user(user_id=user_id, current_user=current_user)


@router.patch("/{user_id}/approve", response_model=UserResponse, summary="Xodimni tasdiqlash yoki rad etish")
async def approve_user(
    user_id: int,
    is_approved: bool = True,
    db: AsyncSession = Depends(get_db, scope="function"),
    current_user: User = Depends(require_role("admin", "developer")),
):
    """Admin yoki Developer yangi ro'yxatdan o'tgan xodim akkauntini tasdiqlaydi yoki rad etadi"""
    return await StaffService(db).approve_user(user_id=user_id, is_approved=is_approved, current_user=current_user)
