from app.core.types import UTCDateTime
"""
Stollar modeli — QR kod bilan birga
"""
import enum
from sqlalchemy import (
    Column, Integer, String, Boolean, Float, Text, DateTime,
    ForeignKey, func, Enum as SAEnum
)
from sqlalchemy.orm import relationship
from app.core.database import Base


class TableStatus(str, enum.Enum):
    AVAILABLE = "available"       # Bo'sh
    OCCUPIED = "occupied"         # Band (mijoz bor)
    RESERVED = "reserved"         # Rezerv qilingan
    MAINTENANCE = "maintenance"   # Ta'mirat


class TableZone(Base):
    """Stollar zonasi (kategoriyasi): Zal, Terrassa, 2-qavat, VIP xona.

    Stolning `room` ustuni shu zonaning nomini saqlaydi — shuning uchun
    eski ma'lumotlar o'zgarishsiz ishlayveradi.
    """
    __tablename__ = "table_zones"

    id = Column(Integer, primary_key=True, index=True)
    restaurant_id = Column(Integer, ForeignKey("restaurants.id", ondelete="CASCADE"), nullable=False)

    name = Column(String(100), nullable=False)      # "Zal", "Terrassa", "VIP"
    sort_order = Column(Integer, default=0)
    is_active = Column(Boolean, default=True)

    created_at = Column(UTCDateTime(), server_default=func.now())
    updated_at = Column(UTCDateTime(), onupdate=func.now())

    def __repr__(self):
        return f"<TableZone {self.name} ({self.restaurant_id})>"


class Table(Base):
    __tablename__ = "tables"

    id = Column(Integer, primary_key=True, index=True)
    restaurant_id = Column(Integer, ForeignKey("restaurants.id", ondelete="CASCADE"), nullable=False)

    # Stol identifikatsiyasi
    number = Column(Integer, nullable=False)                 # Stol raqami (1, 2, 3...)
    name = Column(String(100), nullable=True)               # Masalan: "VIP Xona 1"
    room = Column(String(100), nullable=True)               # Xona nomi
    capacity = Column(Integer, default=4)                   # O'rindiqlar soni

    # QR Kod
    qr_token = Column(String(200), unique=True, nullable=False, index=True)  # Noyob token
    qr_image_url = Column(String(500), nullable=True)       # QR rasm URL

    status = Column(SAEnum(TableStatus), default=TableStatus.AVAILABLE)
    is_active = Column(Boolean, default=True)

    # Xavfsizlik va ofitsiant tasdiqlashi
    assigned_waiter_id = Column(Integer, ForeignKey("users.id"), nullable=True)
    # This marker deliberately survives closing/moving an account. It lets us
    # ignore an old assignment without rewriting receipts or relying on timers.
    assigned_order_id = Column(Integer, nullable=True)
    assignment_expires_at = Column(UTCDateTime(), nullable=True)
    current_pin = Column(String(10), nullable=True)          # 4 xonali tasdiqlash kodi
    is_unlocked = Column(Boolean, default=False)             # Ofitsiant tasdiqlaganligi

    # Bron (Rezervatsiya) va Zakalat (Avans)
    reserved_by_name = Column(String(100), nullable=True)
    reserved_by_phone = Column(String(50), nullable=True)
    reserved_time = Column(String(50), nullable=True)
    reserved_guests = Column(Integer, nullable=True)
    deposit_amount = Column(Float, default=0.0)
    reservation_note = Column(Text, nullable=True)

    created_at = Column(UTCDateTime(), server_default=func.now())
    updated_at = Column(UTCDateTime(), onupdate=func.now())

    # Relationships
    restaurant = relationship("Restaurant", back_populates="tables")
    orders = relationship("Order", back_populates="table")

    def __repr__(self):
        return f"<Table #{self.number} ({self.restaurant_id})>"
