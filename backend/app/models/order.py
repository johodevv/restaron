from app.core.types import UTCDateTime
"""
Buyurtmalar va Buyurtma Elementlari modellari
"""
import enum
from sqlalchemy import (
    Column, Integer, String, Boolean, Float, DateTime,
    Text, ForeignKey, func, JSON, Enum as SAEnum, Index
)
from sqlalchemy.orm import relationship
from app.core.database import Base


class OrderStatus(str, enum.Enum):
    PENDING = "pending"           # Kutilmoqda (yangi buyurtma)
    CONFIRMED = "confirmed"       # Tasdiqlangan
    PREPARING = "preparing"       # Tayyorlanmoqda (oshpazda)
    READY = "ready"               # Tayyor (ofitsiant olib borishi kerak)
    SERVED = "served"             # Berildi
    CANCELLED = "cancelled"       # Bekor qilingan
    PAID = "paid"                 # To'landi


class OrderType(str, enum.Enum):
    """Buyurtma turlari (Zalda / Olib ketish / Yetkazib berish)"""
    DINE_IN = "dine_in"           # Zalda o'tirib tanovvul qilish (Stol)
    TAKEAWAY = "takeaway"         # Olib ketish (С собой)
    DELIVERY = "delivery"         # Yetkazib berish (Доставка)
    TABLE = "table"               # Legacy / Oldingi POS mosligi


class CallStatus(str, enum.Enum):
    """Ofitsiant chaqirish statusi"""
    PENDING = "pending"
    ACKNOWLEDGED = "acknowledged"  # Ofitsiant ko'rdi
    COMPLETED = "completed"


class Order(Base):
    __tablename__ = "orders"
    __table_args__ = (Index('ix_orders_restaurant_paid_closed','restaurant_id','is_paid','closed_at'),)
    version = Column(Integer, nullable=False, default=1)
    __mapper_args__ = {'version_id_col': version}

    id = Column(Integer, primary_key=True, index=True)
    order_number = Column(String(20), unique=True, nullable=False, index=True)  # #0001

    restaurant_id = Column(Integer, ForeignKey("restaurants.id"), nullable=False)
    table_id = Column(Integer, ForeignKey("tables.id"), nullable=True)  # NULL for delivery/takeaway
    waiter_id = Column(Integer, ForeignKey("users.id"), nullable=True)  # Tayinlangan ofitsiant
    historical_waiter_id = Column(Integer, nullable=True)
    waiter_name_snapshot = Column(String(100), nullable=True)
    merged_into_order_id = Column(Integer, ForeignKey("orders.id"), nullable=True)

    # Mijoz ma'lumoti (ixtiyoriy)
    customer_name = Column(String(100), nullable=True)
    customer_phone = Column(String(30), nullable=True)     # Delivery uchun telefon raqam
    customer_note = Column(Text, nullable=True)
    delivery_address = Column(Text, nullable=True)          # Delivery uchun yetkazib berish manzili

    status = Column(SAEnum(OrderStatus), default=OrderStatus.PENDING, nullable=False)

    # Zakaz turi va joy (dine_in, takeaway, delivery)
    order_type = Column(String(50), default="dine_in")
    hall_name = Column(String(100), nullable=True)       # "Балкон", "Хона", "Тераса", "Куча", "Зал"
    kitchen_note = Column(Text, nullable=True)           # Комент. к кухне
    receipt_note = Column(Text, nullable=True)           # Комент. к чеку

    # Moliyaviy va To'lovlar
    subtotal = Column(Float, default=0.0)                # Taomlar yig'indisi (chegirmasiz)
    service_fee_percent = Column(Float, default=12.0)    # Xizmat haqi foizi (masalan 12%, 13%)
    delivery_fee_mode = Column(String(12), nullable=True)
    service_fee_fixed = Column(Float, nullable=False, default=0, server_default="0")
    # Ochilgandagi sozlama: «С собой» taomlar xizmat haqi foiziga kiradimi
    service_fee_takeaway_items = Column(Boolean, nullable=False, default=False, server_default="0")
    # AliPos «Пречек»: mijoz hisobi chiqarilgan vaqt; `precheck_locked` — hisob qulflangan (admin/kassir ochadi)
    precheck_at = Column(UTCDateTime(), nullable=True)
    precheck_locked = Column(Boolean, nullable=False, default=False, server_default="0")
    # AliPos «Гость N»: stoldagi mehmonlar soni (tablar). Taom `OrderItem.guest_number` bilan mehmonga bog'lanadi.
    guest_count = Column(Integer, nullable=False, default=1, server_default="1")
    service_fee_amount = Column(Float, default=0.0)     # Xizmat haqi summasi
    discount = Column(Float, default=0.0)                # Chegirma
    # O12 «Скидка» foizda berilsa: summa har qayta hisoblashda subtotal'dan olinadi. None — summa qo'lda.
    discount_percent = Column(Float, nullable=True)
    total = Column(Float, default=0.0)                   # Jami to'lov (subtotal + service_fee - discount)
    is_paid = Column(Boolean, default=False)

    # To'lov turlari (Kassa: Naqd, Karta, Click, Nasiya)
    payment_method = Column(String(50), default="cash")  # "cash", "card", "click", "debt", "mixed"
    cash_amount = Column(Float, default=0.0)            # Наличные
    card_amount = Column(Float, default=0.0)            # Карта
    click_amount = Column(Float, default=0.0)           # Click/Payme
    debt_amount = Column(Float, default=0.0)            # Nasiya / Qarz
    advance_amount = Column(Float, default=0.0, nullable=False)

    # Ofitsiant ulushi (KPI / Заработок)
    waiter_share_percent = Column(Float, default=0.0)
    waiter_share_amount = Column(Float, default=0.0)

    # Ofitsiant chaqirish
    call_waiter = Column(Boolean, default=False)
    call_status = Column(SAEnum(CallStatus), nullable=True)
    call_note = Column(String(300), nullable=True)  # Chaqiruv sababi

    # Vaqtlar
    created_at = Column(UTCDateTime(), server_default=func.now())
    confirmed_at = Column(UTCDateTime(), nullable=True)
    preparing_at = Column(UTCDateTime(), nullable=True)
    ready_at = Column(UTCDateTime(), nullable=True)
    served_at = Column(UTCDateTime(), nullable=True)
    closed_at = Column(UTCDateTime(), nullable=True)   # Smena/Stol yopilgan vaqt
    updated_at = Column(UTCDateTime(), onupdate=func.now())

    # Relationships
    restaurant = relationship("Restaurant", back_populates="orders")
    table = relationship("Table", back_populates="orders")
    waiter = relationship("User", back_populates="orders_served", foreign_keys=[waiter_id])
    items = relationship("OrderItem", back_populates="order", cascade="all, delete-orphan")
    reviews = relationship("Review", back_populates="order")

    def __repr__(self):
        return f"<Order {self.order_number} ({self.status})>"


class OrderItem(Base):
    __tablename__ = "order_items"

    id = Column(Integer, primary_key=True, index=True)
    order_id = Column(Integer, ForeignKey("orders.id", ondelete="CASCADE"), nullable=False)
    menu_item_id = Column(Integer, ForeignKey("menu_items.id"), nullable=False)
    name_snapshot = Column(String(200), nullable=True)
    added_by_name = Column(String(100), nullable=True)
    added_by_user_id = Column(Integer, nullable=True)
    category_name_snapshot = Column(String(200), nullable=True)
    kitchen_dispatches = Column(JSON, nullable=True)

    quantity = Column(Float().with_variant(Integer, "sqlite"), nullable=False, default=1)
    unit_price = Column(Float, nullable=False)          # Buyurtma vaqtidagi narx
    total_price = Column(Float, nullable=False)         # quantity * unit_price

    special_note = Column(Text, nullable=True)          # Maxsus talab (masalan: "qalampir kam")
    item_time = Column(String(20), nullable=True)       # Urilgan vaqti (masalan: "19:36")

    # O'lchanadigan taomlar uchun hajm / og'irlik.
    # Ofitsiant kiritadi: "1.5 L", "1.4 kg", "katta kosa".
    # Bo'sh bo'lsa — taom o'lchanmaydi (osh, shashlik va h.k.).
    portion_size = Column(String(50), nullable=True)

    # AliPos «С собой»: shu taom olib ketiladi (stolda yeyilmaydi). Oshxona chekida alohida qatorda,
    # mijoz chekida nom yonida chiqadi. Oshxonaga yuborilgandan keyin o'zgarmaydi.
    is_takeaway = Column(Boolean, nullable=False, default=False, server_default="0")
    # AliPos «Гость N»: qaysi mehmonning taomi (1 dan). Pulga ta'sir qilmaydi.
    guest_number = Column(Integer, nullable=False, default=1, server_default="1")

    # Tortiladigan taomning ANIQ og'irligi (1.35 kg). Narx shunga
    # ko'paytiriladi — chekda mijoz nechchi kg olganini va aynan shuning
    # puli yozilganini ko'radi.
    weight = Column(Float, nullable=True)

    # Tortiladigan taom uchun QO'LDA kiritilgan summa.
    # Ofitsiant baliqni tarozida tortib, kg emas, to'g'ridan-to'g'ri
    # PULINI yozadi. Shu to'ldirilgan bo'lsa narx kg x narx bo'yicha
    # qayta hisoblanmaydi — ofitsiant yozgan summa o'zgarmaydi.
    manual_price = Column(Float, nullable=True)

    # Oshxona yuborilganlik holati (Oshxona begunogi)
    sent_to_kitchen = Column(Boolean, default=False)
    sent_to_kitchen_at = Column(UTCDateTime(), nullable=True)
    # Shu qatordan oshxonaga ALLAQACHON nechta yuborilgan.
    # Ofitsiant 1 somsa yuborgandan keyin yana 1 somsa qo'shsa, oshxonaga
    # faqat YANGI 1 ta chiqishi kerak ("2 somsa" emas). Shuning uchun
    # begunokka `quantity - sent_quantity` chiqadi.
    sent_quantity = Column(Float().with_variant(Integer, "sqlite"), default=0, nullable=False)

    # Oshpaz paneli uchun
    is_prepared = Column(Boolean, default=False)        # Tayyorlandimi
    prepared_quantity = Column(Float().with_variant(Integer, "sqlite"), default=0, nullable=False)
    prepared_at = Column(UTCDateTime(), nullable=True)

    created_at = Column(UTCDateTime(), server_default=func.now())

    # Relationships
    order = relationship("Order", back_populates="items")
    menu_item = relationship("MenuItem", back_populates="order_items")

    def __repr__(self):
        return f"<OrderItem {self.menu_item_id} x{self.quantity}>"
