"""Request-scoped users operations. HTTP dependencies are resolved by the router."""
import time
import asyncio
from uuid import uuid4
from fastapi import HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func
from typing import Optional
from app.core.security import get_password_hash, revoke_user_tokens
from app.core.audit import log_audit_event
from app.core.transactions import lock_rows
from app.models.user import User, UserRole, StaffStatusFilter, next_sqlite_user_id
from app.models.restaurant import Restaurant
from app.schemas.user import StaffCredentialsUpdate, UserCreate, UserUpdate, StaffResponse, UserResponse, UserPasswordReset
from app.core.usernames import canonical_username
from sqlalchemy.exc import IntegrityError
from app.core.staff_passwords import staff_cipher
from app.services.users_support import (
    check_user_access,
    notify_session_revoked,
    pos_preferences,
)
from app.schemas.user import (
    PosPreferencesUpdate,
)


class StaffService:
    def __init__(self, db: AsyncSession):
        self.db = db

    async def read_pos_preferences(self, user=None):
        db = self.db
        from app.models.menu import MenuItem, Category
        result = pos_preferences(user)
        query = select(MenuItem.id).join(Category).where(MenuItem.id.in_(result['favorite_menu_ids']), MenuItem.is_deleted == False)
        if user.role != UserRole.DEVELOPER:
            query = query.where(Category.restaurant_id == user.restaurant_id)
        valid = set((await db.scalars(query)).all())
        result['favorite_menu_ids'] = [identity for identity in result['favorite_menu_ids'] if identity in valid]
        return result

    async def save_pos_preferences(self, payload: PosPreferencesUpdate, user=None):
        db = self.db
        if payload.favorite_menu_ids is not None:
            from app.models.menu import MenuItem, Category
            ids = list(dict.fromkeys(payload.favorite_menu_ids))
            query = select(MenuItem.id).join(Category).where(MenuItem.id.in_(ids), MenuItem.is_deleted == False)
            if user.role != UserRole.DEVELOPER:
                query = query.where(Category.restaurant_id == user.restaurant_id)
            allowed = set((await db.scalars(query)).all())
            if allowed != set(ids):
                raise HTTPException(422, 'Tez tanlov uchun o‘z restoraningizdagi mavjud taomni tanlang')
            user.pos_favorites = ids
        if payload.menu_quantities is not None:
            user.pos_menu_quantities = payload.menu_quantities
        await db.commit()
        return pos_preferences(user)

    async def create_user(self, payload: UserCreate, current_user: User=None):
        """
        Yangi xodim yaratish:
        - Admin faqat waiter, chef, cashier yarata oladi.
        - 'admin' va 'developer' rollarini faqat developer yarata oladi (aks holda 403).
        """
        db = self.db
        current_role = current_user.role.value if hasattr(current_user.role, "value") else str(current_user.role)
        target_role = payload.role.value if hasattr(payload.role, "value") else str(payload.role)

        if current_role != "developer":
            if target_role in ("admin", "developer") or target_role not in ("waiter", "chef", "cashier"):
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Admin faqat waiter, chef yoki cashier yarata oladi. Admin va developer rollarini faqat developer yarata oladi.",
                )

        # Admin faqat o'z restoraniga xodim qo'sha oladi
        restaurant_id = payload.restaurant_id
        if current_role == "admin":
            restaurant_id = current_user.restaurant_id

        key = canonical_username(payload.username)
        owner = await db.scalar(select(User).where(User.username_key == key).with_for_update())
        if payload.reuse_dismissed_user_id is not None:
            if not owner or owner.id != payload.reuse_dismissed_user_id or owner.restaurant_id != restaurant_id:
                raise HTTPException(409, "Login egasi o‘zgargan. Xodimlar ro‘yxatini yangilang.")
            check_user_access(current_user, owner)
            if owner.employment_status != "dismissed" or owner.released_username:
                raise HTTPException(409, "Faqat bo‘shatilgan xodimning band loginini berish mumkin.")
            owner.released_username = owner.username
            owner.username = f"archived-{uuid4().hex}"
            await db.flush()
        elif owner:
            if owner.restaurant_id == restaurant_id and owner.employment_status == "dismissed" and owner.role != UserRole.DEVELOPER:
                raise HTTPException(409, "Bu login bo‘shatilgan xodimga tegishli. Bo‘shatilganlar ro‘yxatidan «Loginni yangi xodimga berish»ni tanlang.")
            raise HTTPException(409, "Bu username allaqachon mavjud")

        new_user = User(
            id=await next_sqlite_user_id(db),
            username=payload.username,
            full_name=payload.full_name,
            phone=payload.phone,
            hashed_password=await asyncio.to_thread(get_password_hash, payload.password),
            role=payload.role,
            is_approved=True,
            restaurant_id=restaurant_id,
        )
        if new_user.role not in (UserRole.ADMIN, UserRole.DEVELOPER):
            new_user.encrypted_staff_password = staff_cipher(new_user.hashed_password).encrypt(payload.password.encode()).decode()
        db.add(new_user)
        try:
            await db.flush()
        except IntegrityError:
            await db.rollback()
            # A parallel creator can win after the preflight SELECT (PostgreSQL).
            if await db.scalar(select(User.id).where(User.username_key == canonical_username(payload.username))):
                raise HTTPException(409, 'Bu username allaqachon mavjud')
            raise
        if owner:
            audit = await log_audit_event(db, restaurant_id or 1, action="staff_login_reassigned",
                                         user=current_user, entity_type="user", entity_id=owner.id,
                                         details={"released_username": owner.released_username, "new_user_id": new_user.id})
            if audit is None:
                raise HTTPException(503, "Login o‘zgarishini tarixga saqlab bo‘lmadi.")
        await db.commit()
        await db.refresh(new_user)
        return StaffResponse.model_validate(new_user)

    async def list_users(
        self,
        role: Optional[UserRole] = None,
        is_active: Optional[bool] = None,
        staff_status: StaffStatusFilter = 'all',
        restaurant_id: Optional[int] = None,
        current_user: User = None,
    ):
        """Barcha xodimlar ro'yxati (admin faqat o'z restorani va no-developerlarni ko'radi)"""
        db = self.db
        current_role = current_user.role.value if hasattr(current_user.role, "value") else str(current_user.role)
        query = select(User)

        if current_role == "admin":
            query = query.where(
                User.restaurant_id == current_user.restaurant_id,
                User.role != UserRole.DEVELOPER,
            )

        if role:
            query = query.where(User.role == role)
        if current_role == "developer" and restaurant_id is not None:
            query = query.where(User.restaurant_id == restaurant_id)
        if staff_status != "all":
            query = query.where(User.employment_status == staff_status)
        if is_active is not None:
            query = query.where(User.is_active == is_active)

        result = await db.execute(query.order_by(User.created_at.desc()))
        users = result.scalars().all()
        return [StaffResponse.model_validate(u) for u in users]

    async def get_user(self, user_id: int, current_user: User=None):
        """Xodim ma'lumotlarini olish (admin faqat o'z restorani, developer emas)"""
        db = self.db
        result = await db.execute(select(User).where(User.id == user_id))
        user = result.scalar_one_or_none()
        if not user:
            raise HTTPException(status_code=404, detail="Foydalanuvchi topilmadi")

        check_user_access(current_user, user)
        return StaffResponse.model_validate(user)

    async def update_user(self, user_id: int, payload: UserUpdate, current_user: User=None):
        """Xodim ma'lumotlarini yangilash"""
        db = self.db
        await lock_rows(db, User, [user_id])
        result = await db.execute(select(User).where(User.id == user_id))
        user = result.scalar_one_or_none()
        if not user:
            raise HTTPException(status_code=404, detail="Foydalanuvchi topilmadi")

        check_user_access(current_user, user)

        update_data = payload.model_dump(exclude_unset=True)
        reactivation_username = update_data.pop("reactivation_username", None)
        if "is_active" in update_data and update_data["is_active"] is None:
            raise HTTPException(422, "Xodimning holatini tanlang.")
        if reactivation_username and not (update_data.get("is_active") is True and user.released_username):
            raise HTTPException(422, "Yangi login avvalgi logini berilgan xodim ishga qaytganda kiritiladi.")
        previous_status = user.employment_status

        # O'z profilini adashib nofaol qilib qo'yishdan himoya
        if current_user.id == user.id and update_data.get("is_active") is False:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="O'z profilingizni nofaol holatga o'tkaza olmaysiz! Bu tizimga kira olmay qolishingizga sabab bo'ladi.",
            )

        # Restoranning oxirgi faol admin'ini nofaol qilishga yo'l qo'yma (400)
        target_role = user.role.value if hasattr(user.role, "value") else str(user.role)
        if update_data.get("is_active") is False and target_role == "admin" and user.is_active:
            await lock_rows(db, Restaurant, [user.restaurant_id])
            res = await db.execute(
                select(func.count(User.id)).where(
                    User.restaurant_id == user.restaurant_id,
                    User.role == UserRole.ADMIN,
                    User.is_active == True,
                    User.id != user.id,
                )
            )
            remaining_admins = res.scalar() or 0
            if remaining_admins == 0:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Restoranning oxirgi faol adminini nofaol qilib bo'lmaydi",
                )

        if update_data.get("is_active") is True:
            if user.released_username:
                if not reactivation_username:
                    raise HTTPException(409, "Avvalgi login boshqa xodimga berilgan. Ishga qaytarish uchun yangi login kiriting.")
                if await db.scalar(select(User.id).where(User.username_key == canonical_username(reactivation_username))):
                    raise HTTPException(409, "Bu username allaqachon mavjud")
                user.username = reactivation_username
                user.released_username = None
            user.is_dismissed = False
        for field, value in update_data.items():
            setattr(user, field, value)

        # Agar foydalanuvchi faolsizlantirilsa, uning barcha tokenlarini bekor qilish
        if update_data.get("is_active") is False:
            user.tokens_valid_after = time.time()

        try:
            await db.flush()
        except IntegrityError:
            if not reactivation_username:
                raise
            await db.rollback()
            if await db.scalar(select(User.id).where(User.username_key == canonical_username(reactivation_username))):
                raise HTTPException(409, "Bu username allaqachon mavjud")
            raise
        audit = await log_audit_event(
            db=db,
            restaurant_id=user.restaurant_id or 1,
            action="user_updated",
            user=current_user,
            entity_type="user",
            entity_id=user.id,
            details={"updated_fields": list(update_data.keys()), "target_username": user.username,
                     "previous_status": previous_status, "new_status": user.employment_status},
        )
        if audit is None:
            raise HTTPException(503, "Xodim o‘zgarishini tarixga saqlab bo‘lmadi. O‘zgarish bekor qilindi; qayta urinib ko‘ring.")
        await db.commit()
        await db.refresh(user)
        if update_data.get("is_active") is False:
            revoke_user_tokens(user.id)
            await notify_session_revoked(user)

        return StaffResponse.model_validate(user)

    async def reset_user_password(self, user_id: int, payload: UserPasswordReset, current_user: User=None):
        """
        Foydalanuvchi parolini o'zgartirish:
        - Admin (o'z restorani) yoki Developer;
        - Parol xeshlansin;
        - Foydalanuvchi tokenlari bekor qilinsin (revoke_user_tokens);
        - Audit: 'user_password_reset' (parol log qilinmaydi).
        """
        await self._save_credentials(user_id, current_user, password=payload.new_password)
        return {"message": "Parol muvaffaqiyatli yangilandi"}

    async def update_credentials(self, user_id: int, payload: StaffCredentialsUpdate, current_user: User):
        user = await self._save_credentials(user_id, current_user, username=payload.username, password=payload.new_password)
        return StaffResponse.model_validate(user)

    async def update_profile(self, admin: User, payload):
        name = payload.full_name.strip()
        if len(name) < 2:
            raise HTTPException(422, "Ism kamida 2 harfdan iborat bo‘lsin")
        user = await self._save_credentials(admin.id, admin, username=payload.username,
                                            password=payload.new_password, full_name=name)
        return UserResponse.model_validate(user)

    async def _save_credentials(self, user_id: int, current_user: User, *, username=None, password=None, full_name=None):
        db = self.db
        await lock_rows(db, User, [user_id])
        result = await db.execute(select(User).where(User.id == user_id))
        user = result.scalar_one_or_none()
        if not user:
            raise HTTPException(status_code=404, detail="Foydalanuvchi topilmadi")

        check_user_access(current_user, user)
        if username is not None and user.released_username:
            raise HTTPException(409, "Avvalgi login boshqa xodimga berilgan. Ishga qaytarishda yangi login belgilang.")
        login_changed = username is not None and username != user.username
        name_changed = full_name is not None and full_name != user.full_name
        if name_changed:
            user.full_name = full_name
        if not login_changed and password is None and not name_changed:
            return user
        if login_changed:
            existing = await db.scalar(select(User.id).where(
                User.username_key == canonical_username(username), User.id != user.id,
            ))
            if existing is not None:
                raise HTTPException(409, "Bu login allaqachon band")
            user.username = username
        if password is not None:
            user.hashed_password = await asyncio.to_thread(get_password_hash, password)
            user.encrypted_staff_password = None
            if user.role not in (UserRole.ADMIN, UserRole.DEVELOPER):
                user.encrypted_staff_password = staff_cipher(user.hashed_password).encrypt(password.encode()).decode()
        credentials_changed = login_changed or password is not None
        if credentials_changed:
            user.tokens_valid_after = time.time()

        try:
            await db.flush()
        except IntegrityError:
            await db.rollback()
            if login_changed and await db.scalar(select(User.id).where(User.username_key == canonical_username(username))):
                raise HTTPException(409, "Bu login allaqachon band")
            raise
        audit = await log_audit_event(
            db=db,
            restaurant_id=user.restaurant_id or 1,
            action="admin_profile_updated" if full_name is not None else ("staff_credentials_updated" if login_changed else "user_password_reset"),
            user=current_user,
            entity_type="user",
            entity_id=user.id,
            details={"target_username": user.username, "password_changed": password is not None},
        )
        if audit is None:
            raise HTTPException(503, "Xodim o‘zgarishini tarixga saqlab bo‘lmadi")
        await db.commit()
        if credentials_changed:
            revoke_user_tokens(user.id)
            await notify_session_revoked(user)
        return user

    async def purge_user(self, user_id: int, current_user: User):
        from app.services.staff_history import retire_staff_account
        db = self.db
        await lock_rows(db, User, [user_id])
        user = await db.get(User, user_id)
        if user is None:
            raise HTTPException(404, 'Xodim topilmadi')
        check_user_access(current_user, user)
        await retire_staff_account(db, user, current_user)
        await db.commit()
        revoke_user_tokens(user_id)
        await notify_session_revoked(user)
        return {'message': 'Akkaunt o‘chirildi. Savdo va ish tarixi saqlandi.'}

    async def delete_user(self, user_id: int, current_user: User=None):
        """
        Xodimni o'chirish:
        - Qattiq o'chirish o'rniga is_active=False va tokenlarni bekor qilish;
        - O'zini o'zi nofaol qila olmasin (400);
        - Restoranning oxirgi faol admin'ini nofaol qilishga yo'l qo'yilmaydi (400);
        - Javob: Foydalanuvchi nofaol qilindi.
        """
        db = self.db
        await lock_rows(db, User, [user_id])
        result = await db.execute(select(User).where(User.id == user_id))
        user = result.scalar_one_or_none()
        if not user:
            raise HTTPException(status_code=404, detail="Foydalanuvchi topilmadi")

        check_user_access(current_user, user)

        # O'zini o'zi nofaol qila olmasin
        if current_user.id == user.id:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="O'zingizni nofaol qila olmaysiz",
            )

        # Restoranning oxirgi faol admin'ini nofaol qilishga yo'l qo'yma (400)
        target_role = user.role.value if hasattr(user.role, "value") else str(user.role)
        if target_role == "admin" and user.is_active:
            await lock_rows(db, Restaurant, [user.restaurant_id])
            res = await db.execute(
                select(func.count(User.id)).where(
                    User.restaurant_id == user.restaurant_id,
                    User.role == UserRole.ADMIN,
                    User.is_active == True,
                    User.id != user.id,
                )
            )
            remaining_admins = res.scalar() or 0
            if remaining_admins == 0:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Restoranning oxirgi faol adminini nofaol qilib bo'lmaydi",
                )

        if user.is_dismissed:
            return {"message":"Foydalanuvchi nofaol qilindi", "detail":"Foydalanuvchi nofaol qilindi", "user_id":user.id, "is_active":False, "already_inactive":True}

        # Save deactivation and its audit together; preserve historical foreign keys.
        user.is_active = False
        user.is_dismissed = True
        user.tokens_valid_after = time.time()

        await db.flush()
        audit = await log_audit_event(
            db=db,
            restaurant_id=user.restaurant_id or 1,
            action="user_deactivated",
            user=current_user,
            entity_type="user",
            entity_id=user.id,
            details={"deactivated_username": user.username},
        )
        if audit is None:
            raise HTTPException(503, "Bo‘shatishni tarixga saqlab bo‘lmadi. Xodim bo‘shatilmadi; qayta urinib ko‘ring.")
        await db.commit()
        revoke_user_tokens(user.id)
        await notify_session_revoked(user)

        return {"message": "Foydalanuvchi nofaol qilindi", "detail": "Foydalanuvchi nofaol qilindi", "user_id":user.id, "is_active":False}

    async def approve_user(self, user_id: int, is_approved: bool=True, current_user: User=None):
        """Admin yoki Developer yangi ro'yxatdan o'tgan xodim akkauntini tasdiqlaydi yoki rad etadi"""
        db = self.db
        result = await db.execute(select(User).where(User.id == user_id))
        user = result.scalar_one_or_none()
        if not user:
            raise HTTPException(status_code=404, detail="Foydalanuvchi topilmadi")

        check_user_access(current_user, user)

        user.is_approved = is_approved
        if not is_approved:
            revoke_user_tokens(user.id)
            user.tokens_valid_after = time.time()

        await db.flush()
        await db.commit()
        await db.refresh(user)

        await log_audit_event(
            db=db,
            restaurant_id=user.restaurant_id or 1,
            action="user_approval_changed",
            user=current_user,
            entity_type="user",
            details={"is_approved": is_approved, "target_username": user.username},
        )
        await db.commit()

        from app.websockets.manager import manager
        await manager.broadcast_to_restaurant(
            user.restaurant_id or 1,
            {
                "type": "staff_approval_status",
                "user_id": user.id,
                "username": user.username,
                "is_approved": is_approved,
            }
        )

        return StaffResponse.model_validate(user)
