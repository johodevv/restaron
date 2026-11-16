"""Request-scoped auth operations. HTTP dependencies are resolved by the router."""
from datetime import timedelta
import asyncio
from fastapi import HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from fastapi.security import HTTPAuthorizationCredentials
from app.core.security import verify_password, create_access_token
from app.core.config import settings
from app.models.user import User
from app.schemas.user import LoginRequest, TokenResponse, UserResponse
from app.core.usernames import canonical_username

class AuthenticationService:
    def __init__(self, db: AsyncSession | None = None):
        self.db = db

    async def login(self, payload: LoginRequest):
        """Username va parol bilan login (brute-force himoyasi bilan)"""
        db = self.db
        username_clean = canonical_username(payload.username)
        result = await db.execute(
            select(User).where(User.username_key == username_clean)
        )
        user = result.scalar_one_or_none()

        if not user or not await asyncio.to_thread(verify_password, payload.password, user.hashed_password):
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Username yoki parol noto'g'ri",
            )

        user_id, verified_hash = user.id, user.hashed_password
        await db.rollback()
        user = await db.scalar(select(User).where(User.id == user_id))
        if user is None or user.username_key != username_clean or user.hashed_password != verified_hash:
            raise HTTPException(401, 'Akkaunt o‘zgargan. Qaytadan kiring.')

        if not user.is_active:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Akkaunt faol emas. Admin bilan bog'laning.",
            )

        role_val = user.role.value if hasattr(user.role, "value") else str(user.role)
        if role_val in ("waiter", "chef", "cashier") and not getattr(user, "is_approved", False):
            try:
                from app.websockets.manager import manager
                await manager.broadcast_to_roles(
                    user.restaurant_id or 1,
                    ["admin", "developer"],
                    {
                        "type": "staff_login_request",
                        "user_id": user.id,
                        "username": user.username,
                        "full_name": user.full_name,
                        "role": role_val,
                    },
                )
            except Exception:
                pass
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Kirish so'rovi Adminga yuborildi! Admin tasdiqlashini kuting...",
            )

        access_token = create_access_token(
            data={"sub": str(user.id), "role": role_val, 'auth_version': user.tokens_valid_after or 0},
            expires_delta=timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES),
        )

        return TokenResponse(
            access_token=access_token,
            user=UserResponse.model_validate(user),
        )

    async def get_me(self, current_user: User=None):
        """Hozirgi kirgan foydalanuvchi ma'lumoti"""
        return UserResponse.model_validate(current_user)

    async def logout(self, credentials: HTTPAuthorizationCredentials=None, current_user: User=None):
        """Foydalanuvchi tokenni qora ro'yxatga kiritib tizimdan chiqadi"""
        db = self.db
        token = credentials.credentials
        from app.core.security import revoke_token
        revoke_token(token)
        from app.core.security import decode_token
        from app.models.token_revocation import TokenRevocation
        import jwt
        from app.core.config import settings
        payload = jwt.decode(token, settings.SECRET_KEY, algorithms=[settings.ALGORITHM])
        if payload.get('jti') and await db.get(TokenRevocation, payload['jti']) is None:
            db.add(TokenRevocation(jti=payload['jti'], expires_at=float(payload.get('exp') or 0)))

        from app.core.audit import log_audit_event
        await log_audit_event(
            db=db,
            restaurant_id=current_user.restaurant_id or 1,
            action="user_logout",
            user=current_user,
            entity_type="user",
            entity_id=current_user.id,
        )
        await db.commit()
        from app.websockets.manager import manager
        await manager.disconnect_user(current_user.id)
        return {"success": True, "message": "Muvaffaqiyatli chiqildi, sessiya bekor qilindi"}
