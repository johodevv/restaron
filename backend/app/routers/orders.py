import asyncio
import uuid
from pydantic import BaseModel, Field
from datetime import datetime, timezone, timedelta
from fastapi import APIRouter, Depends, HTTPException, status, Query, Request
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func, and_, or_, update, text
from sqlalchemy.orm import selectinload, joinedload
from sqlalchemy.exc import IntegrityError
from typing import List, Optional, Any, Set
from app.core.money import money, money_sum, percent, decimal
from app.services.order_repository import OrderRepository, loaded_attribute as _safe_get_attr
from app.services.order_pricing import (
    OrderPricingService, order_fee_percent, line_total, item_is_priced, missing_weight_items,
)
from app.services.kitchen_dispatch import KitchenDispatchService, resolve_kitchen_station
from app.core.order_fees import initial_fees, order_fee_amount

from app.core.database import get_db, release_committed_writer, serialized_sqlite_writer
from app.core.transactions import lock_rows
from app.core.rate_limit import RateLimiter, get_client_ip
from app.core.security import get_current_user, get_optional_current_user, require_role
from app.core.kitchen_permissions import kitchen_sent_quantity, require_kitchen_admin, require_kitchen_item_editor
from app.core.kitchen_stations import kitchen_route, pending_stations
from app.core.kitchen_cancellations import record_kitchen_cancellation, notify_kitchen_cancellation
from app.models.order import Order, OrderItem, OrderStatus, CallStatus
from app.models.menu import MenuItem, Category
from app.models.table import Table, TableStatus
from app.models.user import User, UserRole
from app.models.restaurant import Restaurant, RestaurantSettings
from app.models.debt import Debt
from app.models.receipt import ReceiptArchive
from app.models.notification import Notification, NotificationType, NotificationTarget
from app.schemas.order import (
    OrderCreate, OrderResponse, OrderSummary,
    OrderStatusUpdate, CallWaiterRequest, OrderDeliverRequest,
    OrderItemResponse, WaiterCallResponse,
    WaiterOrderCreate, WaiterAddItemsRequest, UpdateItemQtyRequest,
    UpdateItemDeltaRequest,
    PrepareItemRequest,
    UpdateItemSizeRequest,
    UpdateItemTakeawayRequest,
    UpdateItemNoteRequest,
    OrderDiscountRequest,
    OrderPrepaymentRequest,
    UnmergeTablesRequest,
    UpdateGuestCountRequest,
    MoveItemGuestRequest,
    SplitGuestsRequest,
    MoveOrderTableRequest,
    UpdateItemWeightRequest,
    OrderNoteUpdate, OrderCheckoutRequest, OrderCheckoutResponse, CheckoutPrintRequest,
    StaleOrderResponse
)
from app.core.receipt_styles import layout_settings
from app.core.printer_service import (
    format_kitchen_ticket, format_pre_check,
    DEFAULT_FONT_SIZE, printer_options, receipt_title,
)
import logging
from app.core.printer_queue import (
    enqueue_print_job,
    wake_printer_worker,
)

from app.core.sms_telegram import send_telegram_alert
from app.websockets.manager import manager
from app.core.idempotency import IdempotencyHandler, get_idempotency_handler


from app.services.orders_support import (
    UZ_TZ,
    logger,
    _bg_tasks,
    create_bg_task,
    generate_order_number,
    get_next_order_sequence,
    create_notification,
    auto_assign_waiter,
    load_order_full,
    recalc_order_totals,
    _safe_get_rel,
    build_order_response,
    sanitize_order_response_for_guest,
    call_waiter_table_key,
    call_waiter_ip_key,
    _finish_table_calls,
)
from app.schemas.order import (
    OrderServiceFeeRequest,
    OrderDeliveryFeeRequest,
)
from app.services.order_creation import OrderCreationService
from app.services.order_items import OrderItemService
from app.services.order_payments import OrderPaymentService
from app.services.order_kitchen import OrderKitchenService
from app.services.order_queries import OrderQueryService
from app.services.waiter_calls import WaiterCallService
from app.services.order_status import OrderStatusService

router = APIRouter(prefix="/orders", tags=["📋 Buyurtmalar"])


@router.patch('/{order_id}/service-fee', response_model=OrderResponse)
async def set_order_service_fee(order_id: int, payload: OrderServiceFeeRequest,
    db: AsyncSession = Depends(get_db, scope="function"),
    user: User = Depends(require_role('admin', 'cashier', 'developer'))):
    return await OrderPaymentService(db).set_order_service_fee(order_id=order_id, payload=payload, user=user)


@router.patch('/{order_id}/delivery-fee', response_model=OrderResponse)
async def set_order_delivery_fee(order_id: int, payload: OrderDeliveryFeeRequest,
    db: AsyncSession = Depends(get_db, scope="function"),
    user: User = Depends(require_role('admin', 'cashier', 'developer'))):
    return await OrderPaymentService(db).set_order_delivery_fee(order_id, payload, user)


# ─── Fon vazifalarini kuzatish (Garbage collection'dan himoya) ───────


# ─── Mijoz: Buyurtma berish ────────────────────────────────
@router.post(
    "/",
    response_model=OrderResponse,
    status_code=201,
    summary="Buyurtma berish (mijoz)",
    dependencies=[
        Depends(
            RateLimiter(
                times=5,
                seconds=60,
                detail="Qisqa vaqt ichida juda ko'p buyurtma yuborildi. Iltimos, 1 daqiqadan so'ng qayta urinib ko'ring.",
            )
        )
    ],
)
async def create_order(payload: OrderCreate, db: AsyncSession = Depends(get_db, scope="function"),
                       idempotency: IdempotencyHandler = Depends(get_idempotency_handler)):
    """QR orqali yoki onlayn kirgan mijoz buyurtma beradi (auth talab qilinmaydi, rate-limit va validatsiya bilan)"""
    return await OrderCreationService(db).create_order(payload=payload, idempotency=idempotency)


@router.post("/waiter-create", response_model=OrderResponse, status_code=201, summary="Buyurtma yaratish (Ofitsiant / Kassa POS)")
async def waiter_create_order(
    payload: WaiterOrderCreate,
    db: AsyncSession = Depends(get_db, scope="function"),
    current_user: User = Depends(require_role("waiter", "admin", "developer", "cashier")),
    idempotency: IdempotencyHandler = Depends(get_idempotency_handler),
):
    """Ofitsiant yoki kassir stol, olib ketish (s soboy) yoki yetkazish uchun buyurtma yaratadi"""
    return await OrderCreationService(db).waiter_create_order(
        payload=payload,
        current_user=current_user,
        idempotency=idempotency,
    )


# ─── Ochiq stolga taom qo'shish (Dozakaz) ───────────────────────
@router.post("/{order_id}/add-items", response_model=OrderResponse, summary="Stolga taom qo'shish (Dozakaz)")
async def waiter_add_items(
    order_id: int,
    payload: WaiterAddItemsRequest,
    db: AsyncSession = Depends(get_db, scope="function"),
    current_user: User = Depends(require_role("waiter", "admin", "developer", "cashier")),
    idempotency: IdempotencyHandler = Depends(get_idempotency_handler),
):
    """Ofitsiant faol buyurtmaga qo'shimcha taomlar qo'shadi"""
    return await OrderItemService(db).waiter_add_items(
        order_id=order_id,
        payload=payload,
        current_user=current_user,
        idempotency=idempotency,
    )


# ─── Taom sonini o'zgartirish [- 1 +] ──────────────────────────
@router.patch("/{order_id}/items/{item_id}/quantity", response_model=OrderResponse, summary="Taom sonini o'zgartirish")
async def update_item_quantity(
    order_id: int,
    item_id: int,
    payload: UpdateItemQtyRequest,
    db: AsyncSession = Depends(get_db, scope="function"),
    current_user: User = Depends(require_role("waiter", "admin", "developer", "cashier")),
):
    # 1. Buyurtma qatorini qulflash (race condition oldini olish)
    return await OrderItemService(db).update_item_quantity(
        order_id=order_id,
        item_id=item_id,
        payload=payload,
        current_user=current_user,
    )


# ─── Taom miqdorini nisbiy o'zgartirish (Delta) ───────────────────
@router.patch("/{order_id}/items/{item_id}/delta", response_model=OrderResponse, summary="Taom miqdorini nisbiy o'zgartirish (+1, -1, delta)")
async def update_item_delta(
    order_id: int,
    item_id: int,
    payload: UpdateItemDeltaRequest,
    db: AsyncSession = Depends(get_db, scope="function"),
    current_user: User = Depends(require_role("waiter", "admin", "developer", "cashier")),
    idempotency: IdempotencyHandler = Depends(get_idempotency_handler),
):
    """Taom sonini delta bo'yicha o'zgartirish (+1, -1 va h.k.). Agar natija <= 0 bo'lsa o'chiriladi."""
    return await OrderItemService(db).update_item_delta(
        order_id=order_id,
        item_id=item_id,
        payload=payload,
        current_user=current_user,
        idempotency=idempotency,
    )


# ─── Tortilgan ANIQ og'irlikni kiritish (baliq 1.35 kg) ────────
@router.patch("/{order_id}/items/{item_id}/weight", response_model=OrderResponse,
              summary="Tortiladigan taom narxini (summa yoki og'irlik) kiritish")
async def update_item_weight(
    order_id: int,
    item_id: int,
    payload: UpdateItemWeightRequest,
    db: AsyncSession = Depends(get_db, scope="function"),
    current_user: User = Depends(require_role("waiter", "admin", "developer", "cashier")),
):
    """Tortiladigan taom (baliq, go'sht) narxini belgilash.

    Ofitsiant oshxonaga yuborilgandan keyin ham tarozidagi yakuniy
    summa yoki og'irlikni tuzatadi. Summa berilsa og'irlik undan olinadi;
    faqat og'irlik berilsa summa hisoblanadi. Dona soni o'zgarmaydi.
    """
    return await OrderItemService(db).update_item_weight(
        order_id=order_id,
        item_id=item_id,
        payload=payload,
        current_user=current_user,
    )


# ─── AliPos «С собой»: taom olib ketiladi ─────
@router.patch("/{order_id}/items/{item_id}/takeaway", response_model=OrderResponse,
              summary="Taomni «С собой» (olib ketish) deb belgilash")
async def update_item_takeaway(
    order_id: int,
    item_id: int,
    payload: UpdateItemTakeawayRequest,
    db: AsyncSession = Depends(get_db, scope="function"),
    current_user: User = Depends(require_role("waiter", "admin", "developer", "cashier")),
):
    return await OrderItemService(db).update_item_takeaway(
        order_id=order_id, item_id=item_id, payload=payload, current_user=current_user,
    )


# ─── O11: yuborilmagan taom izohini o'zgartirish ─────
@router.patch("/{order_id}/items/{item_id}/note", response_model=OrderResponse,
              summary="Oshxonaga yuborilmagan taom izohini o'zgartirish")
async def update_item_note(
    order_id: int,
    item_id: int,
    payload: UpdateItemNoteRequest,
    db: AsyncSession = Depends(get_db, scope="function"),
    current_user: User = Depends(require_role("waiter", "admin", "developer", "cashier")),
):
    return await OrderItemService(db).update_item_note(
        order_id=order_id, item_id=item_id, payload=payload, current_user=current_user,
    )


# ─── AliPos «Гость N»: mehmonlar soni va taomni mehmonga o'tkazish ─────
@router.patch("/{order_id}/guests", response_model=OrderResponse, summary="Mehmonlar soni («+ Гость»)")
async def set_guest_count(
    order_id: int,
    payload: UpdateGuestCountRequest,
    db: AsyncSession = Depends(get_db, scope="function"),
    current_user: User = Depends(require_role("waiter", "admin", "developer", "cashier")),
):
    return await OrderItemService(db).set_guest_count(order_id=order_id, payload=payload, current_user=current_user)


@router.patch("/{order_id}/items/{item_id}/guest", response_model=OrderResponse,
              summary="Taomni boshqa mehmonga o'tkazish (admin / kassir)")
async def move_item_guest(
    order_id: int,
    item_id: int,
    payload: MoveItemGuestRequest,
    db: AsyncSession = Depends(get_db, scope="function"),
    current_user: User = Depends(require_role("admin", "developer", "cashier")),
):
    return await OrderItemService(db).move_item_guest(
        order_id=order_id, item_id=item_id, payload=payload, current_user=current_user,
    )


# ─── O8: stolda bir nechta buyurtma ─────
@router.post("/{order_id}/split-guests", summary="Mehmonlar bo'yicha alohida buyurtma (admin / kassir)")
async def split_order_guests(
    order_id: int,
    payload: SplitGuestsRequest,
    db: AsyncSession = Depends(get_db, scope="function"),
    current_user: User = Depends(require_role("admin", "developer", "cashier")),
):
    from app.services.order_split import OrderSplitService
    return await OrderSplitService(db).split_guests(order_id, payload.guest_numbers, current_user)


@router.post("/{order_id}/move-table", summary="Buyurtmani yoki mehmonni boshqa stolga ko'chirish")
async def move_order_table(
    order_id: int,
    payload: MoveOrderTableRequest,
    db: AsyncSession = Depends(get_db, scope="function"),
    current_user: User = Depends(require_role("waiter", "admin", "developer", "cashier")),
):
    from app.services.order_split import OrderSplitService
    return await OrderSplitService(db).move_to_table(order_id, payload.table_id, payload.guest_numbers, current_user)


# ─── O12: «Скидка и действия» — pulga tegadigan amallar (admin / kassir) ─────
@router.put("/{order_id}/discount", response_model=OrderResponse, summary="Buyurtmaga chegirma (foiz yoki summa)")
async def set_order_discount(
    order_id: int,
    payload: OrderDiscountRequest,
    db: AsyncSession = Depends(get_db, scope="function"),
    current_user: User = Depends(require_role("admin", "developer", "cashier")),
):
    from app.services.order_adjustments import OrderAdjustmentService
    return await OrderAdjustmentService(db).set_discount(order_id, payload, current_user)


@router.put("/{order_id}/prepayment", response_model=OrderResponse, summary="Oldindan to'lov (stol avansi, naqd)")
async def set_order_prepayment(
    order_id: int,
    payload: OrderPrepaymentRequest,
    db: AsyncSession = Depends(get_db, scope="function"),
    current_user: User = Depends(require_role("admin", "developer", "cashier")),
):
    from app.services.order_adjustments import OrderAdjustmentService
    return await OrderAdjustmentService(db).set_prepayment(order_id, payload, current_user)


@router.post("/{order_id}/unmerge", summary="Birlashtirilgan stollarni ajratish («Разделить столы»)")
async def unmerge_order_tables(
    order_id: int,
    payload: UnmergeTablesRequest,
    db: AsyncSession = Depends(get_db, scope="function"),
    current_user: User = Depends(require_role("admin", "developer", "cashier")),
):
    from app.services.order_split import OrderSplitService
    return await OrderSplitService(db).unmerge_tables(order_id, payload.source_order_id, current_user)


# ─── O'lchanadigan taom hajmini belgilash (1.5 L / 1.4 kg) ─────
@router.patch("/{order_id}/items/{item_id}/size", response_model=OrderResponse,
              summary="Taom hajmini (o'lchamini) belgilash")
async def update_item_size(
    order_id: int,
    item_id: int,
    payload: UpdateItemSizeRequest,
    db: AsyncSession = Depends(get_db, scope="function"),
    current_user: User = Depends(require_role("waiter", "admin", "developer", "cashier")),
):
    """Ofitsiant o'lchanadigan taomning hajmini kiritadi: "1.5 L", "1.4 kg".

    Bu oshxona begunogida va mijoz chekida ko'rinadi — shunda oshpaz
    qaysi hajmdagi ichimlik yoki necha kilogramm baliq kerakligini biladi.
    """
    return await OrderItemService(db).update_item_size(
        order_id=order_id,
        item_id=item_id,
        payload=payload,
        current_user=current_user,
    )


# ─── Taomni buyurtmadan o'chirish ──────────────────────────────
@router.delete("/{order_id}/items/{item_id}", response_model=OrderResponse, summary="Taomni buyurtmadan o'chirish")
async def delete_order_item(
    order_id: int,
    item_id: int,
    reason_id: Optional[int] = Query(default=None, ge=1),
    reason_comment: Optional[str] = Query(default=None, max_length=255),
    db: AsyncSession = Depends(get_db, scope="function"),
    current_user: User = Depends(require_role("waiter", "admin", "developer", "cashier")),
):
    """A dish the kitchen already has needs `reason_id` (and `reason_comment` when the reason asks)."""
    return await OrderItemService(db).delete_order_item(order_id=order_id, item_id=item_id, current_user=current_user,
                                                        reason_id=reason_id, reason_comment=reason_comment)


# ─── Oshxona va chek izohlarini yangilash ─────────────────────
@router.patch("/{order_id}/notes", response_model=OrderResponse, summary="Izohlarni yangilash (Oshxona / Chek)")
async def update_order_notes(
    order_id: int,
    payload: OrderNoteUpdate,
    db: AsyncSession = Depends(get_db, scope="function"),
    current_user: User = Depends(require_role("waiter", "admin", "developer", "cashier")),
):
    return await OrderItemService(db).update_order_notes(order_id=order_id, payload=payload, current_user=current_user)


@router.post("/{order_id}/print-bill", summary="Buyurtma hisob chekini chiqarish (Kassa / Mijoz)")
async def print_order_bill(
    order_id: int,
    db: AsyncSession = Depends(get_db, scope="function"),
    current_user: User = Depends(require_role("waiter", "admin", "developer", "cashier")),
    idempotency: IdempotencyHandler = Depends(get_idempotency_handler),
):
    """Buyurtma hisob chekini (1-Printer: Mijoz cheki) chop etish"""
    return await OrderPaymentService(db).print_order_bill(
        order_id=order_id,
        current_user=current_user,
        idempotency=idempotency,
    )

@router.post("/{order_id}/precheck/cancel", response_model=OrderResponse, summary="Пречекни bekor qilish (admin / kassir)")
async def cancel_order_precheck(
    order_id: int,
    db: AsyncSession = Depends(get_db, scope="function"),
    current_user: User = Depends(require_role("admin", "cashier", "developer")),
):
    from app.services.precheck_service import PrecheckService
    return await PrecheckService(db).cancel_order_precheck(order_id=order_id, user=current_user)


@router.post("/{order_id}/send-to-kitchen", summary="Oshxonaga yuborish (Xprinter Begunok)")
async def send_to_kitchen(
    order_id: int, reprint: bool = False, pos: bool = False,
    db: AsyncSession = Depends(get_db, scope="function"),
    current_user: User = Depends(require_role("waiter", "admin", "developer", "cashier")),
    idempotency: IdempotencyHandler = Depends(get_idempotency_handler),
):
    return await OrderKitchenService(db).send_to_kitchen(
        order_id=order_id,
        reprint=reprint,
        pos=pos,
        current_user=current_user,
        idempotency=idempotency,
    )


# ─── To'lov va Stolni yopish (К оплате — Kassa) ───────────────
@router.post("/{order_id}/checkout", response_model=OrderCheckoutResponse,
             summary="To'lovni qabul qilish va hisobni yopish (К оплате)")
async def checkout_order(
    order_id: int,
    payload: OrderCheckoutRequest,
    db: AsyncSession = Depends(get_db, scope="function"),
    current_user: User = Depends(require_role("admin", "cashier", "developer")),
    idempotency: IdempotencyHandler = Depends(get_idempotency_handler),
):
    """
    1. To'lov turlarini hisoblaydi (Naqd, Karta, Click, Nasiya)
    2. Agar Nasiya bo'lsa -> Debt jadvalida qarzdor yozuvini yaratadi
    3. Stolni bo'shatadi (AVAILABLE) faqat boshqa ochiq buyurtma bo'lmasa
    4. Xprinter uchun mijoz hisob cheki (Bill / Pre-check) yaratadi
    5. ReceiptArchive ga 3 yilga saqlaydi
    6. WebSocket orqali barchaga hisob yopilganini e'lon qiladi
    """
    return await OrderPaymentService(db).checkout_order(
        order_id=order_id,
        payload=payload,
        current_user=current_user,
        idempotency=idempotency,
    )


@router.post("/{order_id}/checkout-print", summary="Yopilgan hisobning yakuniy chekini yuborish")
async def print_checkout_receipt(
    order_id: int,
    payload: CheckoutPrintRequest,
    db: AsyncSession = Depends(get_db, scope="function"),
    current_user: User = Depends(require_role("admin", "cashier", "developer")),
    idempotency: IdempotencyHandler = Depends(get_idempotency_handler),
):
    from app.services.receipt_archive import ReceiptArchiveService

    return await ReceiptArchiveService(db).print_checkout_receipt(
        order_id, payload.receipt_id, current_user, idempotency,
    )


# ─── Ofitsiant chaqirish ────────────────────────────────────


@router.post(
    "/call-waiter",
    status_code=200,
    summary="Ofitsiant chaqirish",
    dependencies=[
        Depends(
            RateLimiter(
                times=1,
                seconds=20,
                key_func=call_waiter_table_key,
                detail="Ofitsiant chaqirildi, biroz kuting.",
            )
        ),
        Depends(
            RateLimiter(
                times=30,
                seconds=60,
                key_func=call_waiter_ip_key,
                detail="Ofitsiant chaqirildi, biroz kuting.",
            )
        ),
    ],
)
async def call_waiter(payload: CallWaiterRequest, db: AsyncSession = Depends(get_db, scope="function")):
    """Mijoz stolidan ofitsiantni chaqiradi (rate-limit va spam himoyasi bilan)"""
    return await WaiterCallService(db).call_waiter(payload=payload)


# ─── Faol chaqiruvlar ro'yxati (Ofitsiant & Admin) ─────────────
@router.get("/calls", response_model=List[WaiterCallResponse], summary="Faol chaqiruvlar ro'yxati")
async def list_waiter_calls(
    restaurant_id: int,
    db: AsyncSession = Depends(get_db, scope="function"),
    current_user: User = Depends(require_role("waiter", "admin", "developer")),
):
    """Ofitsiant va Admin uchun barcha faol (o'qilmagan / yakunlanmagan) chaqiruvlar"""
    return await WaiterCallService(db).list_waiter_calls(restaurant_id=restaurant_id, current_user=current_user)


# ─── Chaqiruvni yakunlash (Bordim) ───────────────────────────
@router.post("/calls/{call_id}/resolve", summary="Ofitsiant chaqiruvini yakunlash")
async def resolve_waiter_call(
    call_id: int,
    db: AsyncSession = Depends(get_db, scope="function"),
    current_user: User = Depends(require_role("waiter", "admin", "developer")),
):
    """Ofitsiant yoki Admin chaqiruv bo'yicha mijozga xizmat ko'rsatganini tasdiqlaydi"""
    return await WaiterCallService(db).resolve_waiter_call(call_id=call_id, current_user=current_user)


# ─── Stolning faol buyurtmalari (Mijoz & Xodimlar) ─────────────
@router.get(
    "/table/{table_id}/active",
    response_model=List[OrderResponse],
    summary="Stolning faol buyurtmalari",
    dependencies=[
        Depends(
            RateLimiter(
                times=60,
                seconds=60,
                detail="So'rovlar soni me'yordan oshdi. Iltimos biroz kuting.",
            )
        )
    ],
)
async def get_table_active_orders(
    table_id: int,
    qr_token: Optional[str] = Query(None),
    db: AsyncSession = Depends(get_db, scope="function"),
    current_user: Optional[User] = Depends(get_optional_current_user),
):
    """Mijoz yoki xodim ushbu stoldagi barcha faol (to'lanmagan) buyurtmalarni ko'radi"""
    return await OrderQueryService(db).get_table_active_orders(
        table_id=table_id,
        qr_token=qr_token,
        current_user=current_user,
    )


# ─── Buyurtmalar ro'yxati ─────────────────────────────────
@router.get("/", response_model=List[OrderSummary], summary="Buyurtmalar ro'yxati (pagination bilan)")
async def list_orders(
    restaurant_id: Optional[int] = Query(None, description="Restoran ID (faqat developer uchun)"),
    status: Optional[OrderStatus] = None,
    table_id: Optional[int] = None,
    order_type: Optional[str] = None,
    active_only: bool = Query(False),
    ready_for_delivery: bool = Query(False),
    search: Optional[str] = Query(None, max_length=100),
    limit: int = Query(default=100, ge=1, le=300, description="Qaytariladigan buyurtmalar soni"),
    offset: int = Query(default=0, ge=0, description="O'tkazib yuboriladigan buyurtmalar soni"),
    include_items: bool = Query(default=False, description="Tarkibidagi taomlar ro'yxatini ham yuklash"),
    db: AsyncSession = Depends(get_db, scope="function"),
    current_user: User = Depends(require_role("admin", "cashier", "waiter", "chef", "developer")),
):
    return await OrderQueryService(db).list_orders(
        restaurant_id=restaurant_id,
        status=status,
        table_id=table_id,
        order_type=order_type,
        active_only=active_only,
        ready_for_delivery=ready_for_delivery,
        search=search,
        limit=limit,
        offset=offset,
        include_items=include_items,
        current_user=current_user,
    )


@router.get(
    "/stale",
    response_model=List[StaleOrderResponse],
    summary="12 soatdan beri ochiq qolgan buyurtmalar ro'yxati",
)
async def get_stale_orders(
    db: AsyncSession = Depends(get_db, scope="function"),
    current_user: User = Depends(require_role("admin", "cashier", "developer")),
):
    """
    12 soatdan beri ochiq (is_paid=False, status != CANCELLED) qolgan buyurtmalar ro'yxati.
    Faqat admin, cashier va developer rollari uchun.
    """
    return await OrderQueryService(db).get_stale_orders(current_user=current_user)


@router.get(
    "/{order_id}",
    response_model=OrderResponse,
    summary="Buyurtma tafsiloti",
    dependencies=[
        Depends(
            RateLimiter(
                times=60,
                seconds=60,
                detail="So'rovlar soni me'yordan oshdi. Iltimos biroz kuting.",
            )
        )
    ],
)
async def get_order(
    order_id: int,
    qr_token: Optional[str] = Query(None),
    db: AsyncSession = Depends(get_db, scope="function"),
    current_user: Optional[User] = Depends(get_optional_current_user),
):
    """Buyurtma holatini ko'rish (mijoz va xodimlar uchun)"""
    return await OrderQueryService(db).get_order(order_id=order_id, qr_token=qr_token, current_user=current_user)


@router.get("/{order_id}/cancelled-items", summary="Buyurtmadan bekor qilingan taomlar")
async def order_cancelled_items(
    order_id: int,
    db: AsyncSession = Depends(get_db, scope="function"),
    current_user: User = Depends(require_role("admin", "waiter", "cashier", "developer")),
):
    """Dishes the kitchen had that were cut from this bill, so staff still see them (struck through) in the order."""
    from app.models.audit_log import AuditLog
    order = await db.get(Order, order_id)
    role = getattr(current_user.role, "value", current_user.role)
    if not order or (role != "developer" and order.restaurant_id != current_user.restaurant_id):
        raise HTTPException(status_code=404, detail="Buyurtma topilmadi")
    query = select(AuditLog).where(AuditLog.restaurant_id == order.restaurant_id,
                                   AuditLog.action.in_(("delete_kitchen_item", "cancel_kitchen_item_qty")))
    if order.created_at is not None:
        query = query.where(AuditLog.created_at >= order.created_at - timedelta(minutes=1))
    rows = (await db.scalars(query.order_by(AuditLog.id).limit(500))).all()
    result = []
    for row in rows:
        details = row.details or {}
        if details.get("order_id") != order.id:
            continue
        result.append({
            "id": row.id, "dish_name": details.get("dish_name") or "Taom",
            "quantity": details.get("cancelled_qty"), "amount": details.get("amount"),
            "reason": details.get("reason"), "comment": details.get("comment"),
            "by": row.user_name, "at": row.created_at.isoformat() if row.created_at else None,
        })
    return result


# ─── OFITSIANT: 'Yetkazib berdim' tugmasi ─────────────────
@router.patch("/{order_id}/deliver", response_model=OrderResponse, summary="Yetkazib berdim (Ofitsiant)")
async def deliver_order(
    order_id: int,
    payload: Optional[OrderDeliverRequest] = None,
    db: AsyncSession = Depends(get_db, scope="function"),
    current_user: User = Depends(require_role("waiter", "admin", "developer")),
):
    """
    Ofitsiant buyurtma qilingan mahsulotni olib borib bergandan keyin
    'Yetkazib berdim' tugmasini bosadi.
    - Status SERVED ga o'tadi
    - served_at vaqti saqlanadi
    - Agar ofitsiant belgilanmagan bo'lsa, hozirgi ofitsiant belgilanadi
    - Adminga bildirishnoma yuboriladi (DB + WebSocket)
    - Oshpaz, boshqa ofitsiantlar va mijozga WebSocket xabari uzatiladi
    """
    return await OrderStatusService(db).deliver_order(order_id=order_id, payload=payload, current_user=current_user)


# ─── Status yangilash (Oshpaz + Ofitsiant + Admin) ─────────
@router.patch("/{order_id}/status", response_model=OrderResponse, summary="Status yangilash")
async def update_order_status(
    order_id: int,
    payload: OrderStatusUpdate,
    db: AsyncSession = Depends(get_db, scope="function"),
    current_user: User = Depends(require_role("admin", "waiter", "chef", "developer", "cashier")),
):
    return await OrderStatusService(db).update_order_status(order_id=order_id, payload=payload, current_user=current_user)


# ─── Oshpaz: alohida elementni tayyorlash ─────────────────
@router.patch("/{order_id}/items/{item_id}/prepared", summary="Element tayyor (Oshpaz)")
async def mark_item_prepared(
    order_id: int,
    item_id: int,
    payload: PrepareItemRequest,
    db: AsyncSession = Depends(get_db, scope="function"),
    current_user: User = Depends(require_role("chef", "admin")),
):
    return await OrderStatusService(db).mark_item_prepared(
        order_id=order_id,
        item_id=item_id,
        payload=payload,
        current_user=current_user,
    )


# ─── Ofitsiant chaqiruvini yakunlash ──────────────────────
@router.patch("/{order_id}/call/complete", summary="Chaqiruvni yakunlash")
async def complete_waiter_call(
    order_id: int,
    db: AsyncSession = Depends(get_db, scope="function"),
    current_user: User = Depends(require_role("waiter", "admin")),
):
    """Ofitsiant chaqiruv bo'yicha mijoz oldiga bordi va yordam berdi"""
    return await WaiterCallService(db).complete_waiter_call(order_id=order_id, current_user=current_user)
