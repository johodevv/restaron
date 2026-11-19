import time
import asyncio
import logging
from uuid import uuid4
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func
from typing import List, Optional
from pydantic import BaseModel, Field, SecretStr
from fastapi.responses import JSONResponse
from cryptography.fernet import InvalidToken
from app.core.staff_passwords import staff_cipher
from app.core.rate_limit import rate_limiter_storage
from app.core.security import verify_password

from app.core.database import get_db
from app.core.security import get_password_hash, require_role, get_current_user, revoke_user_tokens
from app.core.audit import log_audit_event
from app.core.transactions import lock_rows
from app.models.user import User, UserRole, StaffStatusFilter
from app.models.restaurant import Restaurant
from app.schemas.user import StaffCredentialsUpdate, UserCreate, UserUpdate, StaffResponse, UserResponse, UserPasswordReset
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
    response_model=StaffResponse,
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


@router.get("/", response_model=List[StaffResponse], summary="Xodimlar ro'yxati")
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


@router.get("/{user_id}", response_model=StaffResponse, summary="Xodim ma'lumoti")
async def get_user(
    user_id: int,
    db: AsyncSession = Depends(get_db, scope="function"),
    current_user: User = Depends(require_role("admin", "developer")),
):
    """Xodim ma'lumotlarini olish (admin faqat o'z restorani, developer emas)"""
    return await StaffService(db).get_user(user_id=user_id, current_user=current_user)


@router.patch("/{user_id}", response_model=StaffResponse, summary="Xodimni yangilash")
async def update_user(
    user_id: int,
    payload: UserUpdate,
    db: AsyncSession = Depends(get_db, scope="function"),
    current_user: User = Depends(require_role("admin", "developer")),
):
    """Xodim ma'lumotlarini yangilash"""
    return await StaffService(db).update_user(user_id=user_id, payload=payload, current_user=current_user)


@router.patch("/{user_id}/credentials", response_model=StaffResponse)
async def update_staff_credentials(
    user_id: int,
    payload: StaffCredentialsUpdate,
    db: AsyncSession = Depends(get_db, scope="function"),
    current_user: User = Depends(require_role("admin", "developer")),
):
    return await StaffService(db).update_credentials(user_id, payload, current_user)


class StaffPasswordConfirmation(BaseModel):
    admin_password: SecretStr = Field(min_length=1, max_length=100)


class OwnStaffPassword(BaseModel):
    current_password: SecretStr = Field(min_length=1, max_length=100)


@router.post("/me/credentials/share", status_code=204)
async def share_own_staff_password(payload: OwnStaffPassword,
        db: AsyncSession = Depends(get_db, scope="function"),
        staff: User = Depends(require_role("waiter", "chef", "cashier"))):
    limited, _ = rate_limiter_storage.is_rate_limited(f"staff-share:{staff.id}", 8, 60)
    if limited:
        raise HTTPException(429, "Biroz kutib qayta urinib ko‘ring")
    await lock_rows(db, User, [staff.id])
    await db.refresh(staff)
    password = payload.current_password.get_secret_value()
    if not await asyncio.to_thread(verify_password, password, staff.hashed_password):
        raise HTTPException(403, "Joriy parol noto‘g‘ri")
    staff.encrypted_staff_password = staff_cipher(staff.hashed_password).encrypt(password.encode()).decode()
    audit = await log_audit_event(db=db, restaurant_id=staff.restaurant_id, user=staff,
        action="staff_password_shared", entity_type="user", entity_id=staff.id, details={})
    if audit is None:
        raise HTTPException(503, "Tasdiqni tarixga yozib bo‘lmadi")
    await db.commit()


async def confirm_admin_password(admin: User, payload: StaffPasswordConfirmation):
    if admin.role != UserRole.ADMIN:
        raise HTTPException(403, "Faqat restoran administratori ko‘ra oladi")
    limited, _ = rate_limiter_storage.is_rate_limited(f"credential-reveal:{admin.id}", 8, 60)
    if limited:
        raise HTTPException(429, "Biroz kutib qayta urinib ko‘ring")
    if not await asyncio.to_thread(verify_password, payload.admin_password.get_secret_value(), admin.hashed_password):
        raise HTTPException(403, "Admin paroli noto‘g‘ri")


class AdminProfileUpdate(StaffCredentialsUpdate, StaffPasswordConfirmation):
    full_name: str = Field(min_length=2, max_length=100)


@router.post("/me/profile/confirm")
async def confirm_own_password(payload: StaffPasswordConfirmation, admin: User = Depends(require_role("admin"))):
    await confirm_admin_password(admin, payload)
    return JSONResponse({"confirmed": True}, headers={"Cache-Control": "no-store"})


@router.patch("/me/profile", response_model=UserResponse)
async def update_own_profile(payload: AdminProfileUpdate, db: AsyncSession = Depends(get_db, scope="function"),
                             admin: User = Depends(require_role("admin"))):
    await lock_rows(db, User, [admin.id])
    await db.refresh(admin)
    await confirm_admin_password(admin, payload)
    return await StaffService(db).update_profile(admin, payload)


@router.post("/{user_id}/credentials/reveal")
async def reveal_staff_password(user_id: int, payload: StaffPasswordConfirmation,
        db: AsyncSession = Depends(get_db, scope="function"),
        admin: User = Depends(require_role("admin"))):
    await confirm_admin_password(admin, payload)
    target = await db.get(User, user_id)
    if not target or target.restaurant_id != admin.restaurant_id or target.role in (UserRole.ADMIN, UserRole.DEVELOPER):
        raise HTTPException(404, "Xodim topilmadi")
    if not target.encrypted_staff_password:
        raise HTTPException(409, "Xodim o‘z profilida joriy parolini tasdiqlashi kerak")
    try:
        password = staff_cipher(target.hashed_password).decrypt(target.encrypted_staff_password.encode()).decode()
    except InvalidToken:
        raise HTTPException(409, "Xodim o‘z profilida joriy parolini qayta tasdiqlashi kerak")
    audit = await log_audit_event(db=db, restaurant_id=target.restaurant_id, user=admin,
        action="staff_password_viewed", entity_type="user", entity_id=target.id, details={})
    if audit is None:
        raise HTTPException(503, "Ko‘rishni tarixga yozib bo‘lmadi")
    await db.commit()
    return JSONResponse({"password": password}, headers={"Cache-Control": "no-store"})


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


@router.patch("/{user_id}/approve", response_model=StaffResponse, summary="Xodimni tasdiqlash yoki rad etish")
async def approve_user(
    user_id: int,
    is_approved: bool = True,
    db: AsyncSession = Depends(get_db, scope="function"),
    current_user: User = Depends(require_role("admin", "developer")),
):
    """Admin yoki Developer yangi ro'yxatdan o'tgan xodim akkauntini tasdiqlaydi yoki rad etadi"""
    return await StaffService(db).approve_user(user_id=user_id, is_approved=is_approved, current_user=current_user)
