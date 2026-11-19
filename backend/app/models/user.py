from app.core.types import UTCDateTime
"""
Foydalanuvchilar modeli
Rollar: developer, admin, waiter, chef
"""
import enum
from datetime import datetime
from sqlalchemy import (
    Column, Integer, String, Boolean, Float, DateTime,
    Enum as SAEnum, ForeignKey, func, JSON, false, case, select
)
from sqlalchemy.orm import relationship, validates
from sqlalchemy.ext.hybrid import hybrid_property
from typing import Literal
from app.core.usernames import canonical_username
from app.core.database import Base


class UserRole(str, enum.Enum):
    DEVELOPER = "developer"   # Superadmin / Dasturchi
    ADMIN = "admin"           # Restoran egasi/admin
    CASHIER = "cashier"       # Kassir (AliPoster kassa boshqaruvi)
    WAITER = "waiter"         # Ofitsiant
    CHEF = "chef"             # Oshpaz


StaffStatusFilter = Literal["active", "paused", "dismissed", "all"]


class User(Base):
    __tablename__ = "users"
    tokens_valid_after = Column(Float, nullable=False, default=0)
    pos_favorites = Column(JSON, nullable=True)
    pos_menu_quantities = Column(Boolean, nullable=False, default=True)

    id = Column(Integer, primary_key=True, index=True)
    username = Column(String(50), unique=True, nullable=False, index=True)
    username_key = Column(String(150), unique=True, nullable=False, index=True)
    full_name = Column(String(100), nullable=False)
    phone = Column(String(20), nullable=True)
    encrypted_staff_password = Column(String(1024), nullable=True)
    hashed_password = Column(String(255), nullable=False)
    role = Column(SAEnum(UserRole), nullable=False, default=UserRole.WAITER)
    is_active = Column(Boolean, default=True)
    is_dismissed = Column(Boolean, nullable=False, default=False, server_default=false())
    released_username = Column(String(50), nullable=True)
    is_approved = Column(Boolean, default=False, nullable=False)
    avatar_url = Column(String(500), nullable=True)
    # Ofitsiant xizmat haqi ulushi / komissiya foizi (masalan: 3.0%)
    commission_percent = Column(Float, default=0.0)

    # Admin va xodimlar bitta restoranga tegishli
    restaurant_id = Column(Integer, ForeignKey("restaurants.id"), nullable=True)

    created_at = Column(UTCDateTime(), server_default=func.now())
    updated_at = Column(UTCDateTime(), onupdate=func.now())

    # Relationships
    restaurant = relationship("Restaurant", back_populates="users", foreign_keys=[restaurant_id])
    orders_served = relationship("Order", back_populates="waiter", foreign_keys="Order.waiter_id")
    notifications = relationship("Notification", back_populates="user")
    reviews_received = relationship("Review", back_populates="waiter", foreign_keys="Review.waiter_id")

    def __repr__(self):
        return f"<User {self.username} ({self.role})>"

    @property
    def has_viewable_credentials(self):
        return bool(self.encrypted_staff_password) and self.role not in (UserRole.ADMIN, UserRole.DEVELOPER)

    @hybrid_property
    def employment_status(self):
        if self.is_active:
            return "active"
        return "dismissed" if self.is_dismissed else "paused"

    @employment_status.expression
    def employment_status(cls):
        return case((cls.is_active.is_(True), "active"), (cls.is_dismissed.is_(True), "dismissed"), else_="paused")

    @validates('username')
    def set_username_key(self, name, value):
        self.username_key = canonical_username(value)
        return value


class StaffHistory(Base):
    """Personnel identity retained for accounting after the login is deleted."""
    __tablename__ = 'staff_history'

    id = Column(Integer, primary_key=True, autoincrement=False)
    restaurant_id = Column(Integer, ForeignKey('restaurants.id'), nullable=True)
    full_name = Column(String(100), nullable=False)
    role = Column(SAEnum(UserRole), nullable=False)
    deleted_at = Column(UTCDateTime(), nullable=False, server_default=func.now())


async def next_sqlite_user_id(db):
    """Old SQLite users tables can otherwise reuse the deleted largest ID."""
    if db.bind.dialect.name != 'sqlite':
        return None
    latest = await db.execute(select(
        select(func.max(User.id)).scalar_subquery(),
        select(func.max(StaffHistory.id)).scalar_subquery(),
    ))
    return max((value or 0 for value in latest.one())) + 1
