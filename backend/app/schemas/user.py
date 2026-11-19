"""
Foydalanuvchi sxemalari (Pydantic)
"""
from pydantic import BaseModel, EmailStr, Field, AfterValidator
from typing import Optional, Annotated
from datetime import datetime
from app.models.user import UserRole


def validate_password_bytes(value: str) -> str:
    if len(value.encode('utf-8')) > 72:
        raise ValueError('Parol UTF-8 formatida 72 baytdan oshmasligi kerak')
    return value


Password = Annotated[str, AfterValidator(validate_password_bytes)]


def validate_username(value: str) -> str:
    from app.core.usernames import canonical_username, MAX_USERNAME_KEY_LENGTH
    value = value.strip()
    key = canonical_username(value)
    if len(value) < 3 or not key:
        raise ValueError('Username kamida 3 ta belgidan iborat bo‘lishi kerak')
    if len(key) > MAX_USERNAME_KEY_LENGTH:
        raise ValueError('Username yozilishi juda uzun. Qisqaroq nom tanlang')
    return value


Username = Annotated[str, Field(min_length=3, max_length=50), AfterValidator(validate_username)]


class UserBase(BaseModel):
    username: Username
    full_name: str = Field(..., min_length=2, max_length=100)
    phone: Optional[str] = None
    role: UserRole = UserRole.WAITER


class UserCreate(UserBase):
    password: Password = Field(..., min_length=6, max_length=100)
    restaurant_id: Optional[int] = None
    reuse_dismissed_user_id: Optional[int] = Field(default=None, gt=0)


class UserUpdate(BaseModel):
    reactivation_username: Optional[Username] = None
    full_name: Optional[str] = None
    phone: Optional[str] = None
    is_active: Optional[bool] = None
    is_approved: Optional[bool] = None
    avatar_url: Optional[str] = None


class UserPasswordChange(BaseModel):
    old_password: Password
    new_password: Password = Field(..., min_length=6)


class UserPasswordReset(BaseModel):
    new_password: Password = Field(..., min_length=8, max_length=100)


class StaffCredentialsUpdate(BaseModel):
    username: Username
    new_password: Optional[Password] = Field(default=None, min_length=8, max_length=100)


class UserResponse(UserBase):
    id: int
    is_active: bool
    employment_status: str
    released_username: Optional[str] = None
    is_approved: bool = True
    avatar_url: Optional[str] = None
    restaurant_id: Optional[int] = None
    created_at: datetime

    model_config = {"from_attributes": True}


class StaffResponse(UserResponse):
    has_viewable_credentials: bool


class UserPublic(BaseModel):
    """Umumiy foydalanuvchi ma'lumoti"""
    id: int
    full_name: str
    role: UserRole
    avatar_url: Optional[str] = None

    model_config = {"from_attributes": True}


class LoginRequest(BaseModel):
    username: str
    password: Password


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserResponse

from typing import List

class PosPreferencesUpdate(BaseModel):
    favorite_menu_ids: Optional[List[int]] = Field(default=None, max_length=8)
    menu_quantities: Optional[bool] = None
