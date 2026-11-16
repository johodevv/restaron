from datetime import timedelta
import asyncio
from fastapi import APIRouter, Depends, HTTPException, status, Request
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func

from fastapi.security import HTTPAuthorizationCredentials
from app.core.database import get_db
from app.core.rate_limit import RateLimiter, get_client_ip
from app.core.security import (
    verify_password, get_password_hash, create_access_token, get_current_user, security
)
from app.core.config import settings
from app.models.user import User, UserRole
from app.schemas.user import LoginRequest, TokenResponse, UserResponse
from app.core.usernames import canonical_username


from app.services.auth_support import (
    login_rate_limit_key,
    login_ip_budget_key,
)
from app.services.authentication import AuthenticationService

router = APIRouter(prefix="/auth", tags=["🔐 Auth"])


@router.post(
    "/login",
    response_model=TokenResponse,
    summary="Login qilish",
    dependencies=[
        Depends(RateLimiter(times=120, seconds=60, key_func=login_ip_budget_key,
            detail='Bu tarmoqdan kirish urinishlari meʼyordan oshdi. Bir daqiqa kuting.')),
        Depends(
            RateLimiter(
                times=10,
                seconds=60,
                key_func=login_rate_limit_key,
                detail="Kirish urinishlari me'yoridan oshdi. Xavfsizlik yuzasidan 1 daqiqa kuting.",
            )
        )
    ],
)
async def login(payload: LoginRequest, db: AsyncSession = Depends(get_db, scope="function")):
    """Username va parol bilan login (brute-force himoyasi bilan)"""
    return await AuthenticationService(db).login(payload=payload)


@router.get("/me", response_model=UserResponse, summary="Joriy foydalanuvchi")
async def get_me(current_user: User = Depends(get_current_user)):
    """Hozirgi kirgan foydalanuvchi ma'lumoti"""
    return await AuthenticationService().get_me(current_user=current_user)


@router.post("/logout", summary="Tizimdan chiqish va tokenni bekor qilish (Token Blacklist)")
async def logout(
    credentials: HTTPAuthorizationCredentials = Depends(security),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db, scope="function"),
):
    """Foydalanuvchi tokenni qora ro'yxatga kiritib tizimdan chiqadi"""
    return await AuthenticationService(db).logout(credentials=credentials, current_user=current_user)
