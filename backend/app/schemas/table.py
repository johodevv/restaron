"""
Stol sxemalari (Pydantic)
"""
from app.core.portions import Portion
from pydantic import BaseModel, Field, model_validator
from typing import Optional
from datetime import datetime
from app.models.table import TableStatus


class TableBase(BaseModel):
    number: int = Field(..., gt=0)
    name: Optional[str] = None
    room: Optional[str] = None
    capacity: int = Field(default=4, gt=0)


class TableCreate(TableBase):
    restaurant_id: int


class TableUpdate(BaseModel):
    number: Optional[int] = Field(None, gt=0)
    name: Optional[str] = None
    room: Optional[str] = None
    capacity: Optional[int] = Field(None, gt=0)
    status: Optional[TableStatus] = None
    is_active: Optional[bool] = None
    reserved_by_name: Optional[str] = None
    reserved_by_phone: Optional[str] = None
    reserved_time: Optional[str] = None
    reserved_guests: Optional[int] = None
    deposit_amount: Optional[float] = Field(None, ge=0, le=10_000_000_000, allow_inf_nan=False)
    reservation_note: Optional[str] = None


class TableReserveRequest(BaseModel):
    name: Optional[str] = None
    phone: Optional[str] = None
    time: Optional[str] = None
    guests: Optional[int] = None
    reserved_by_name: Optional[str] = None
    reserved_by_phone: Optional[str] = None
    reserved_time: Optional[str] = None
    reserved_guests: Optional[int] = None
    deposit_amount: Optional[float] = Field(0.0, ge=0, le=10_000_000_000, allow_inf_nan=False)
    note: Optional[str] = None
    reservation_note: Optional[str] = None


class TableResponse(TableBase):
    id: int
    restaurant_id: int
    qr_token: str
    qr_image_url: Optional[str] = None
    status: TableStatus
    is_occupied: bool = False
    active_order_id: Optional[int] = None
    active_order_version: Optional[int] = None
    open_orders_count: int = 0
    occupied_since: Optional[datetime] = None
    open_bill_total: Optional[float] = None
    # AliPos «Пречек»: stoldagi ochiq hisob chiqarilgan (karta to'q sariq)
    precheck_at: Optional[datetime] = None
    precheck_locked: bool = False
    open_bill_due: Optional[float] = None
    serving_waiter_names: list[str] = Field(default_factory=list)
    assigned_waiter_id: Optional[int] = None
    assigned_waiter_name: Optional[str] = None
    assignment_expires_at: Optional[datetime] = None
    is_active: bool
    is_unlocked: bool = False
    current_pin: Optional[str] = None
    reserved_by_name: Optional[str] = None
    reserved_by_phone: Optional[str] = None
    reserved_time: Optional[str] = None
    reserved_guests: Optional[int] = None
    deposit_amount: Optional[float] = 0.0
    reservation_note: Optional[str] = None
    created_at: datetime

    model_config = {"from_attributes": True}


class TablePublic(BaseModel):
    """QR kod skanerlagandan keyin mijozga beriladigan ma'lumot"""
    id: int
    number: int
    name: Optional[str] = None
    room: Optional[str] = None
    capacity: int
    restaurant_id: int
    is_unlocked: bool = False
    pin: Optional[str] = None
    current_pin: Optional[str] = None

    model_config = {"from_attributes": True}

from typing import List

class TableZoneCreate(BaseModel):
    restaurant_id: int = 1
    name: str

class TableZoneUpdate(BaseModel):
    name: Optional[str] = None
    sort_order: Optional[int] = None

class TableZoneResponse(BaseModel):
    id: int
    restaurant_id: int
    name: str
    sort_order: int = 0
    tables_count: int = 0

    model_config = {"from_attributes": True}

class TableAssignmentRequest(BaseModel):
    waiter_id: Optional[int] = Field(default=None, gt=0)

class TableCheckoutRequest(BaseModel):
    """Stolni yopishda to'lov turi (ko'rsatilmasa — naqd)"""
    payment_method: str = "cash"


class TableSwapRequest(BaseModel):
    source_order_id: int = Field(gt=0)
    target_order_id: int = Field(gt=0)
    source_version: int = Field(gt=0)
    target_version: int = Field(gt=0)


class TableTransferRequest(BaseModel):
    source_order_id: Optional[int] = Field(default=None, gt=0)
    source_version: Optional[int] = Field(default=None, gt=0)

    @model_validator(mode='after')
    def require_paired_snapshot(self):
        if (self.source_order_id is None) != (self.source_version is None):
            raise ValueError('Hisob raqami va versiyasini birga yuboring')
        return self

class RemoveBillItemsRequest(BaseModel):
    """Hisobdan taomni olib tashlash (mijoz qaytarib berdi)"""
    order_item_ids: List[int] = Field(..., min_length=1)
    quantity: Optional[Portion] = Field(default=None, gt=0)

class TableServiceFeeRequest(BaseModel):
    """Shu stol hisobidagi xizmat haqi foizini o'zgartirish"""
    percent: float = Field(..., ge=0, le=100)
