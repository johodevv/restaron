"""
Buyurtma sxemalari (Pydantic)
"""
from app.core.portions import Portion
from pydantic import BaseModel, Field, field_validator, model_validator
from typing import Optional, List, Literal, Any
from datetime import datetime
from app.models.order import OrderStatus, CallStatus, OrderType


# ─── OrderItem ────────────────────────────────────────────
MAX_GUESTS = 50


class OrderItemCreate(BaseModel):
    menu_item_id: int
    quantity: Portion = Field(..., gt=0, le=50)
    special_note: Optional[str] = Field(default=None, max_length=255)
    # O'lchanadigan taom hajmi: "1.5 L", "1.4 kg" (ixtiyoriy)
    portion_size: Optional[str] = Field(default=None, max_length=50)
    # Tortiladigan taomning aniq og'irligi (kg/l). Narx shunga ko'paytiriladi.
    weight: Optional[float] = Field(default=None, gt=0, le=1000)
    # AliPos «С собой» — shu taom olib ketiladi
    is_takeaway: bool = False
    # AliPos «Гость N» — qaysi mehmonga (1 dan). Mehmonlar soni kerak bo'lsa o'zi oshadi.
    guest_number: int = Field(default=1, ge=1, le=MAX_GUESTS)


class OrderItemResponse(BaseModel):
    added_by_name: Optional[str] = None
    added_by_user_id: Optional[int] = None
    id: int
    menu_item_id: int
    quantity: int | float
    unit_price: float
    total_price: float
    special_note: Optional[str] = None
    portion_size: Optional[str] = None
    is_takeaway: bool = False
    guest_number: int = 1
    item_time: Optional[str] = None

    # Tortiladigan taom (baliq, go'sht) ma'lumotlari
    weight: Optional[float] = None          # aniq tortilgan og'irlik
    manual_price: Optional[float] = None    # qo'lda kiritilgan summa (kg o'rniga)
    is_weighted: bool = False               # bu taom tortiladimi
    unit: str = "dona"                      # "kg", "l", "dona"
    sent_to_kitchen: bool = False
    sent_to_kitchen_at: Optional[datetime] = None
    # Shu qatordan oshxonaga allaqachon nechta yuborilgan.
    # quantity > sent_quantity bo'lsa — farqi hali yuborilmagan.
    sent_quantity: int | float = 0
    is_prepared: bool = False
    prepared_quantity: int | float = 0
    kitchen_pending_quantity: int | float = 0
    prepared_at: Optional[datetime] = None

    # Nested menu item info
    menu_item_name: Optional[str] = None
    menu_item_image: Optional[str] = None
    kitchen_station: str = 'hot_kitchen'
    kitchen_stations: List[str] = Field(default_factory=list)

    model_config = {"from_attributes": True}


# ─── Order ────────────────────────────────────────────────
class OrderCreate(BaseModel):
    qr_token: Optional[str] = Field(default=None, max_length=200)
    restaurant_id: Optional[int] = None     # Stolsiz buyurtmalarda (takeaway / delivery) talab qilinadi
    table_id: Optional[int] = None
    order_type: Optional[Literal['dine_in', 'takeaway', 'delivery', 'table']] = None
    customer_name: Optional[str] = Field(default=None, max_length=100)
    customer_phone: Optional[str] = Field(default=None, max_length=30)
    delivery_address: Optional[str] = Field(default=None, max_length=500)
    customer_note: Optional[str] = Field(default=None, max_length=500)
    items: List[OrderItemCreate] = Field(..., min_length=1, max_length=100)


class DeliveryFeeOverride(BaseModel):
    mode: Literal['none', 'percent', 'fixed']
    value: float = Field(default=0, ge=0, le=10_000_000_000, allow_inf_nan=False)

    @model_validator(mode='after')
    def validate_tariff(self):
        if self.mode == 'percent' and self.value > 100:
            raise ValueError('Dastavka foizi 0–100 oralig‘ida bo‘lsin')
        if self.mode == 'none' and self.value != 0:
            raise ValueError('Ustamasiz tarif qiymati 0 bo‘lsin')
        return self


class OrderDeliveryFeeRequest(DeliveryFeeOverride):
    expected_version: int = Field(gt=0)


class WaiterOrderCreate(BaseModel):
    """Ofitsiant yoki kassir yangi zakaz yaratishi (dine_in, takeaway, delivery)"""
    restaurant_id: int
    table_id: Optional[int] = None
    order_type: Literal['dine_in', 'takeaway', 'delivery', 'table'] = "dine_in"
    hall_name: Optional[str] = Field(default=None, max_length=100)         # "Балкон", "Хона", "Тераса"
    customer_name: Optional[str] = Field(default=None, max_length=100)
    customer_phone: Optional[str] = Field(default=None, max_length=30)      # Delivery / Takeaway uchun
    delivery_address: Optional[str] = Field(default=None, max_length=500)   # Delivery manzili
    kitchen_note: Optional[str] = Field(default=None, max_length=500)      # Комент. к кухне
    receipt_note: Optional[str] = Field(default=None, max_length=500)      # Комент. к чеку
    items: List[OrderItemCreate] = Field(default_factory=list, max_length=100)
    draft: bool = False
    delivery_fee: Optional[DeliveryFeeOverride] = None
    send_to_kitchen_immediately: bool = False
    # O8 AliPos «Новый заказ на стол»: band stolda alohida yangi buyurtma ochiladi.
    # Aks holda taom stoldagi birinchi (asosiy) buyurtmaga qo'shiladi.
    new_order: bool = False


class WaiterAddItemsRequest(BaseModel):
    """Ochiq stolga qo'shimcha taomlar qo'shish (Dozakaz)"""
    items: List[OrderItemCreate] = Field(..., min_length=1, max_length=100)
    send_to_kitchen_immediately: bool = False


class PrepareItemRequest(BaseModel):
    expected_sent_quantity: Optional[int | float] = Field(default=None, ge=0)


class UpdateItemQtyRequest(BaseModel):
    """Absolute replacement must name the snapshot it replaces; +/- uses delta."""
    model_config = {'extra': 'forbid'}
    quantity: Portion = Field(..., gt=0, le=500)
    expected_amount: Optional[float] = Field(default=None, ge=0, allow_inf_nan=False)
    expected_version: int = Field(..., ge=1)
    # Required only when the new quantity is below what the kitchen already has (see core/cancel_reasons.py).
    reason_id: Optional[int] = Field(default=None, ge=1)
    reason_comment: Optional[str] = Field(default=None, max_length=255)


class UpdateItemDeltaRequest(BaseModel):
    """Taom miqdorini nisbiy o'zgartirish (delta)"""
    delta: Portion = Field(..., ge=-50, le=50)
    unsent_only: bool = False
    reason_id: Optional[int] = Field(default=None, ge=1)
    reason_comment: Optional[str] = Field(default=None, max_length=255)

    @field_validator("delta")
    @classmethod
    def delta_must_not_be_zero(cls, v: int | float) -> int | float:
        if v == 0:
            raise ValueError("delta 0 bo'lishi mumkin emas")
        return v


class UpdateItemWeightRequest(BaseModel):
    """Tortiladigan taom narxini belgilash.

    Ikki yo'l bilan:
      * `price` — ofitsiant tarozidagi SUMMANI to'g'ridan-to'g'ri yozadi
        (asosiy yo'l: "baliqni kg emas, pulini yoz");
      * `weight` — aniq og'irlik (kg), narx 1 kg narxiga ko'paytiriladi.
    Ikkisi birga berilsa: summa — `price`, chekda esa og'irlik ham
    ko'rinadi (oshxona nechchi kg ekanini bilishi uchun).
    """
    weight: Optional[float] = Field(default=None, gt=0, le=1000)
    price: Optional[float] = Field(default=None, ge=0, le=1_000_000_000)


class UpdateItemTakeawayRequest(BaseModel):
    model_config = {"extra": "forbid"}
    is_takeaway: bool


class UpdateItemNoteRequest(BaseModel):
    """O11: oshxonaga hali yuborilmagan qatorning izohi («Piyozsiz»). Bo'sh matn izohni olib tashlaydi."""
    model_config = {"extra": "forbid"}
    special_note: Optional[str] = Field(default=None, max_length=255)

    @field_validator("special_note")
    @classmethod
    def _clean_note(cls, value):
        text = " ".join((value or "").split())
        return text or None


class OrderDiscountRequest(BaseModel):
    """O12 «Скидка»: foiz (subtotal'dan, taom qo'shilsa qayta hisoblanadi) yoki aniq summa. 0 — chegirmani olib tashlash."""
    model_config = {"extra": "forbid"}
    percent: Optional[float] = Field(default=None, ge=0, le=100, allow_inf_nan=False)
    amount: Optional[float] = Field(default=None, ge=0, le=10_000_000_000, allow_inf_nan=False)

    @model_validator(mode="after")
    def _one_kind(self):
        if (self.percent is None) == (self.amount is None):
            raise ValueError("Chegirmani foizda yoki summada bering (bittasini)")
        return self


class OrderPrepaymentRequest(BaseModel):
    """O12 «Добавить предоплату»: stoldagi avansning yangi summasi (naqd). 0 — avansni qaytarish."""
    model_config = {"extra": "forbid"}
    amount: float = Field(..., ge=0, le=10_000_000_000, allow_inf_nan=False)


class UnmergeTablesRequest(BaseModel):
    """O12 «Разделить столы»: qaysi qo'shilgan stol hisobini ajratish (bo'sh — oxirgisi)."""
    model_config = {"extra": "forbid"}
    source_order_id: Optional[int] = Field(default=None, ge=1)


class UpdateGuestCountRequest(BaseModel):
    """AliPos «+ Гость» / «Кол-во гостей»."""
    model_config = {"extra": "forbid"}
    guest_count: int = Field(..., ge=1, le=MAX_GUESTS)


class MoveItemGuestRequest(BaseModel):
    """AliPos «Разделение блюд»: qatorni boshqa mehmonga o'tkazish."""
    model_config = {"extra": "forbid"}
    guest_number: int = Field(..., ge=1, le=MAX_GUESTS)


class SplitGuestsRequest(BaseModel):
    """O8 AliPos «Разделить заказ по гостям»: tanlangan mehmonlar shu stolda alohida buyurtma bo'ladi."""
    model_config = {"extra": "forbid"}
    guest_numbers: List[int] = Field(..., min_length=1, max_length=MAX_GUESTS)


class MoveOrderTableRequest(BaseModel):
    """O8 AliPos «Перенести на другой стол» (butun buyurtma) yoki «Перенести гостя на другой стол» (guest_numbers)."""
    model_config = {"extra": "forbid"}
    table_id: int
    guest_numbers: Optional[List[int]] = Field(default=None, max_length=MAX_GUESTS)


class UpdateItemSizeRequest(BaseModel):
    """O'lchanadigan taom hajmini belgilash: 1.5 L, 1.4 kg"""
    portion_size: Optional[str] = Field(default=None, max_length=50)


class OrderNoteUpdate(BaseModel):
    """Oshxona yoki chek izohini yangilash"""
    kitchen_note: Optional[str] = Field(default=None, max_length=500)
    receipt_note: Optional[str] = Field(default=None, max_length=500)


class OrderCheckoutRequest(BaseModel):
    """Kassada to'lovni qabul qilish va hisobni yopish"""
    payment_method: Literal["cash", "card", "click", "debt", "mixed"] = "cash"
    expected_version: Optional[int] = Field(None, ge=1)
    cash_amount: float = Field(default=0.0, ge=0, le=10_000_000_000)
    card_amount: float = Field(default=0.0, ge=0, le=10_000_000_000)
    click_amount: float = Field(default=0.0, ge=0, le=10_000_000_000)
    debt_amount: float = Field(default=0.0, ge=0, le=10_000_000_000)
    discount: float = Field(default=0.0, ge=0, le=10_000_000_000, allow_inf_nan=False)
    service_fee_percent: Optional[float] = Field(default=None, ge=0, le=100)
    # Qarz (Nasiya) uchun ma'lumotlar
    debt_customer_name: Optional[str] = Field(default=None, max_length=100)
    debt_customer_phone: Optional[str] = Field(default=None, max_length=30)
    debt_due_date: Optional[datetime] = None
    debt_note: Optional[str] = Field(default=None, max_length=500)
    print_receipt: bool = True


class CallWaiterRequest(BaseModel):
    table_id: int = Field(..., gt=0)
    qr_token: Optional[str] = Field(default=None, max_length=100)
    note: Optional[str] = Field(default=None, max_length=255)


class OrderStatusUpdate(BaseModel):
    status: OrderStatus
    note: Optional[str] = Field(default=None, max_length=255)  # cancel: the reason's comment
    reason_id: Optional[int] = Field(default=None, ge=1)        # cancel: required


class OrderDeliverRequest(BaseModel):
    """Ofitsiant 'Yetkazib berdim' tugmasini bosganda ixtiyoriy izoh"""
    note: Optional[str] = Field(default=None, max_length=255)


class OrderResponse(BaseModel):
    merged_into_order_id: Optional[int] = None
    integrity_warning: Optional[str] = None
    id: int
    version: int = 1
    order_number: str
    restaurant_id: int
    table_id: Optional[int] = None
    table_number: Optional[int] = None
    room: Optional[str] = None
    waiter_id: Optional[int] = None
    waiter_name: Optional[str] = None
    customer_name: Optional[str] = None
    customer_phone: Optional[str] = None
    customer_note: Optional[str] = None
    delivery_address: Optional[str] = None
    order_type: str = "dine_in"
    hall_name: Optional[str] = None
    kitchen_note: Optional[str] = None
    receipt_note: Optional[str] = None
    status: OrderStatus
    subtotal: float
    service_fee_percent: float = 12.0
    service_fee_fixed: float = 0.0
    service_fee_takeaway_items: bool = False
    precheck_at: Optional[datetime] = None
    precheck_locked: bool = False
    guest_count: int = 1
    delivery_fee_mode: Optional[Literal['none', 'percent', 'fixed']] = None
    service_fee_amount: float = 0.0
    discount: float = 0.0
    discount_percent: Optional[float] = None
    total: float
    is_paid: bool
    payment_method: Optional[str] = "cash"
    cash_amount: float = 0.0
    card_amount: float = 0.0
    click_amount: float = 0.0
    debt_amount: float = 0.0
    advance_amount: float = 0.0
    amount_due: float = 0.0
    waiter_share_amount: float = 0.0
    call_waiter: bool = False
    call_status: Optional[CallStatus] = None
    call_note: Optional[str] = None
    items: List[OrderItemResponse] = []
    created_at: datetime
    preparing_at: Optional[datetime] = None
    ready_at: Optional[datetime] = None
    served_at: Optional[datetime] = None
    closed_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None

    model_config = {"from_attributes": True}


class CheckoutPrintRequest(BaseModel):
    receipt_id: int = Field(gt=0)


class OrderCheckoutResponse(BaseModel):
    """The existing checkout/replay payload, serialized by Pydantic directly."""
    success: bool
    payment_status: str
    print_status: str
    print_job_id: Optional[int]
    print_error: Optional[str]
    order_id: int
    receipt_id: Optional[int] = None
    order_number: str
    total: float
    payment_method: str
    cash_received: float
    change_amount: float
    advance_amount: float
    amount_due: float
    raw_text: str
    print_document: Optional[dict[str, Any]]
    debt_created: bool
    kitchen: Optional[dict[str, Any]]
    order: OrderResponse


class OrderSummary(BaseModel):
    """Ro'yxat uchun qisqartirilgan buyurtma (Zal, Olib ketish va Dostavka moslashgan)"""
    id: int
    version: int = 1
    order_number: str
    order_type: str = "dine_in"
    customer_name: Optional[str] = None
    customer_phone: Optional[str] = None
    delivery_address: Optional[str] = None
    kitchen_note: Optional[str] = None
    table_id: Optional[int] = None
    table_number: Optional[int] = None
    waiter_id: Optional[int] = None
    waiter_name: Optional[str] = None
    status: OrderStatus
    total: float
    subtotal: float = 0
    service_fee_percent: float = 0
    service_fee_amount: float = 0
    service_fee_fixed: float = 0
    delivery_fee_mode: Optional[Literal['none', 'percent', 'fixed']] = None
    discount: float = 0
    advance_amount: float = 0
    items_count: int
    items: Optional[List[OrderItemResponse]] = None
    is_paid: Optional[bool] = False
    payment_method: Optional[str] = None
    call_waiter: bool = False
    call_status: Optional[CallStatus] = None
    call_note: Optional[str] = None
    created_at: datetime
    ready_at: Optional[datetime] = None
    served_at: Optional[datetime] = None

    model_config = {"from_attributes": True}


class BillItemSummary(BaseModel):
    menu_item_id: int
    name: str
    portion_size: Optional[str] = None
    is_takeaway: bool = False
    guest_number: int = 1
    weight: Optional[float] = None
    # Ofitsiant qo'lda yozgan summa (baliqning kg i emas, puli)
    manual_price: Optional[float] = None
    unit: str = "dona"
    is_weighted: bool = False
    # Tortiladigan taomni admin panelda tuzatish uchun kerak
    # (masalan 1.5 kg deb olingan baliq 1.7 kg chiqsa).
    order_id: Optional[int] = None
    order_item_id: Optional[int] = None
    # Shu qatorga tegishli BARCHA buyurtma qatorlari (taom qaytarilganda
    # aniq shulardan olib tashlanadi)
    order_item_ids: List[int] = []
    quantity: int | float
    unit_price: float
    total_price: float
    special_notes: List[str] = []


class TableBillResponse(BaseModel):
    table_id: int
    table_number: int
    room: Optional[str] = None
    restaurant_name: str
    restaurant_phone: Optional[str] = None
    restaurant_address: Optional[str] = None
    status: str
    waiter_name: Optional[str] = None
    orders_count: int
    order_numbers: List[str] = []
    items: List[BillItemSummary] = []
    subtotal: float
    service_fee_percent: float = 10.0
    service_fee_amount: float
    mixed_service_fees: bool = False
    discount: float = 0.0
    grand_total: float
    advance_amount: float = 0
    amount_due: float = 0
    has_active_orders: bool
    is_paid: bool
    created_at: Optional[datetime] = None


class WaiterCallResponse(BaseModel):
    id: int  # Positive: Notification.id; negative: legacy Order.id.
    type: str = "call_waiter"
    table_id: int
    table_number: int
    room: Optional[str] = None
    note: Optional[str] = None
    order_id: Optional[int] = None
    created_at: datetime
    is_resolved: bool = False


class StaleOrderResponse(BaseModel):
    id: int
    order_number: str
    stol: Optional[str] = None
    ofitsiant: Optional[str] = None
    summa: float
    yoshi: str



class OrderServiceFeeRequest(BaseModel):
    percent: float = Field(ge=0, le=100, allow_inf_nan=False)
    expected_version: int = Field(gt=0)
