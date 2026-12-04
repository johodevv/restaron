import os
import time
import uuid
import random
import logging
import qrcode
import aiofiles
from io import BytesIO
from datetime import datetime, timezone
from pydantic import BaseModel, Field
from fastapi import APIRouter, Depends, HTTPException, status, Body, Query, Request
from fastapi.responses import FileResponse, StreamingResponse
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func
from sqlalchemy.orm import selectinload
from typing import List, Optional, Dict, Any

from app.core.database import get_db
from app.core.money import money_sum, percent
from app.core.order_fees import combined_fees, initial_fees, order_fee_amount
from app.core.transactions import lock_rows
from app.core.deposits import set_deposit, record_movement
from app.core.security import require_role, get_optional_current_user
from app.core.config import settings
from app.core.rate_limit import RateLimiter, get_client_ip
from app.models.table import Table, TableStatus, TableZone
from app.models.user import User, UserRole
from app.models.order import Order, OrderItem, OrderStatus, CallStatus
from app.models.restaurant import Restaurant, RestaurantSettings
from app.models.receipt import ReceiptArchive
from app.core.receipt_styles import layout_settings
from app.core.printer_service import (
    format_pre_check, DEFAULT_FONT_SIZE,
    printer_options, receipt_title,
)
from app.core.printer_queue import enqueue_print_job, wake_printer_worker

from app.schemas.table import TableCreate, TableUpdate, TableResponse, TablePublic, TableReserveRequest
from app.schemas.order import TableBillResponse, BillItemSummary
from app.websockets.manager import manager
from app.core.disk_utils import ensure_disk_space
from app.core.audit import log_audit_event
from app.core.idempotency import get_idempotency_handler, IdempotencyHandler
from app.core.table_merge import MergeAccountsRequest, read_merge, merge_accounts


from app.services.tables_support import (
    logger,
    scan_rate_limit_key,
    unlock_rate_limit_key,
    _cached_qr_base_url,
    _qr_base_url_cached_at,
    get_qr_base_url,
    generate_qr_image,
    norm_zone,
    ensure_table_number_free,
    _zone_rows,
    table_responses_with_accounts,
    _assignment_result,
    open_orders_count,
    get_open_orders,
)
from app.schemas.table import (
    TableZoneCreate,
    TableZoneUpdate,
    TableZoneResponse,
    TableAssignmentRequest,
    TableCheckoutRequest,
    RemoveBillItemsRequest,
    TableServiceFeeRequest,
)
from app.services.table_management import TableManagementService
from app.services.table_zones import TableZoneService
from app.services.table_access import TableAccessService
from app.services.table_qr import TableQrService
from app.services.table_accounts import TableAccountService
from app.services.table_relocation import TableRelocationService
from app.schemas.table import TableSwapRequest, TableTransferRequest

router = APIRouter(prefix="/tables", tags=["🪑 Stollar"])


@router.get('/qr-image/{qr_token}')
async def qr_image(qr_token: str, base_url: str = Query(..., max_length=512), db=Depends(get_db, scope="function")):
    return await TableQrService(db).qr_image(qr_token=qr_token, base_url=base_url)


@router.post(
    "/",
    response_model=TableResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Yangi stol qo'shish",
)
async def create_table(
    payload: TableCreate,
    db: AsyncSession = Depends(get_db, scope="function"),
    current_user: User = Depends(require_role("admin", "developer")),
):
    """Yangi stol yaratish va avtomatik QR kod generatsiya"""
    return await TableManagementService(db).create_table(payload=payload, current_user=current_user)


# ═══════════════════════════════════════════════════════════════
#  ZONALAR (Stol kategoriyalari): Zal, Terrassa, 2-qavat, VIP
#  DIQQAT: bu yo'llar "/{table_id}" dan OLDIN turishi shart,
#  aks holda "zones" so'zi stol ID deb o'qiladi.
# ═══════════════════════════════════════════════════════════════


@router.get("/zones", response_model=List[TableZoneResponse], summary="Zonalar (stol kategoriyalari) ro'yxati")
async def list_zones(restaurant_id: int = 1, db: AsyncSession = Depends(get_db, scope="function")):
    """Zonalar ro'yxati.

    Eski stollarda zona nomi faqat matn sifatida saqlangan edi. Shuning
    uchun bu yerda ular bir marta ro'yxatga ham qo'shiladi — shunda admin
    ularni panelda ko'radi va boshqara oladi. Amal takrorlansa ham yangi
    yozuv yaratmaydi.
    """
    return await TableZoneService(db).list_zones(restaurant_id=restaurant_id)


@router.post("/zones", response_model=TableZoneResponse, status_code=201, summary="Yangi zona qo'shish")
async def create_zone(
    payload: TableZoneCreate,
    db: AsyncSession = Depends(get_db, scope="function"),
    current_user: User = Depends(require_role("admin", "developer")),
):
    return await TableZoneService(db).create_zone(payload=payload, current_user=current_user)


@router.patch("/zones/{zone_id}", response_model=TableZoneResponse, summary="Zona nomini o'zgartirish")
async def update_zone(
    zone_id: int,
    payload: TableZoneUpdate,
    db: AsyncSession = Depends(get_db, scope="function"),
    current_user: User = Depends(require_role("admin", "developer")),
):
    return await TableZoneService(db).update_zone(zone_id=zone_id, payload=payload, current_user=current_user)


@router.delete("/zones/{zone_id}", status_code=204, summary="Zonani o'chirish")
async def delete_zone(
    zone_id: int,
    db: AsyncSession = Depends(get_db, scope="function"),
    current_user: User = Depends(require_role("admin", "developer")),
):
    return await TableZoneService(db).delete_zone(zone_id=zone_id, current_user=current_user)


@router.get("/", response_model=List[TableResponse], summary="Stollar ro'yxati")
async def list_tables(
    restaurant_id: int,
    db: AsyncSession = Depends(get_db, scope="function"),
    current_user: User = Depends(require_role("admin", "waiter", "developer", "cashier")),
):
    return await TableManagementService(db).list_tables(restaurant_id=restaurant_id, current_user=current_user)


@router.get('/waiters')
async def assignment_waiters(restaurant_id: int, db=Depends(get_db, scope="function"),
        user=Depends(require_role('admin', 'cashier', 'developer'))):
    return await TableAccessService(db).assignment_waiters(restaurant_id=restaurant_id, user=user)


@router.post('/{table_id}/claim', response_model=TableResponse)
async def claim_table(table_id: int, db=Depends(get_db, scope="function"), user=Depends(require_role('waiter'))):
    return await TableAccessService(db).claim_table(table_id=table_id, user=user)


@router.post('/{table_id}/open', summary='Stolni bir so‘rovda ochish va mavjud hisobini olish')
async def open_waiter_table(table_id: int, db=Depends(get_db, scope="function"), user=Depends(require_role('waiter'))):
    return await TableAccessService(db).open_waiter_table(table_id=table_id, user=user)


@router.post('/{table_id}/release-claim', response_model=TableResponse)
async def release_table_claim(table_id: int, db=Depends(get_db, scope="function"), user=Depends(require_role('waiter'))):
    return await TableAccessService(db).release_table_claim(table_id=table_id, user=user)


@router.post('/{table_id}/assignment', response_model=TableResponse)
async def reassign_table(table_id: int, payload: TableAssignmentRequest, db=Depends(get_db, scope="function"),
                         user=Depends(require_role('admin', 'cashier', 'developer'))):
    return await TableAccessService(db).reassign_table(table_id=table_id, payload=payload, user=user)


@router.get(
    "/scan/{qr_token}",
    response_model=TablePublic,
    summary="QR kodni skanerlash",
    dependencies=[
        Depends(
            RateLimiter(
                times=30,
                seconds=60,
                key_func=scan_rate_limit_key,
                detail="QR skanerlash bo'yicha so'rovlar limiti oshdi. Birozdan so'ng qayta urinib ko'ring.",
            )
        )
    ],
)
async def scan_qr(qr_token: str, db: AsyncSession = Depends(get_db, scope="function")):
    # Faqat noyob UUID qr_token bo'yicha qidirish (raqam bilan skan qilish xavfsizlik sababli o'chirildi)
    return await TableQrService(db).scan_qr(qr_token=qr_token)


@router.post(
    "/{table_id}/unlock",
    summary="Ofitsiant tomonidan stolni tasdiqlash / faollashtirish",
    dependencies=[
        Depends(
            RateLimiter(
                times=20,
                seconds=60,
                key_func=unlock_rate_limit_key,
                detail="Stolni ochish bo'yicha so'rovlar limiti oshdi. Birozdan so'ng qayta urinib ko'ring.",
            )
        )
    ],
)
async def unlock_table(
    table_id: int,
    db: AsyncSession = Depends(get_db, scope="function"),
    current_user: User = Depends(require_role("waiter", "admin", "cashier", "developer")),
):
    """Ofitsiant stolga borib kodni ko'rib stolni faollashtiradi"""
    return await TableAccessService(db).unlock_table(table_id=table_id, current_user=current_user)


@router.post("/{table_id}/lock", summary="Stolni qayta qulflash va yangi PIN berish")
async def lock_table(
    table_id: int,
    db: AsyncSession = Depends(get_db, scope="function"),
    current_user: User = Depends(require_role("waiter", "admin", "developer")),
):
    """Ofitsiant yoki Admin stolni qayta bloklaydi va yangi PIN generatsiya qiladi"""
    return await TableAccessService(db).lock_table(table_id=table_id, current_user=current_user)


@router.get("/{table_id}/bill", response_model=TableBillResponse, summary="Stol hisobi (Chek)")
async def get_table_bill(
    table_id: int,
    qr_token: Optional[str] = Query(None),
    db: AsyncSession = Depends(get_db, scope="function"),
    current_user: Optional[User] = Depends(get_optional_current_user),
):
    """Mijoz, Ofitsiant yoki Admin stol hisobi va chekini ko'radi"""
    return await TableAccountService(db).get_table_bill(table_id=table_id, qr_token=qr_token, current_user=current_user)


@router.post("/{table_id}/checkout", response_model=TableResponse, summary="Stolni hisob-kitob qilish va bo'shatish")
async def checkout_table(
    table_id: int,
    payload: Optional[TableCheckoutRequest] = None,
    db: AsyncSession = Depends(get_db, scope="function"),
    current_user: User = Depends(require_role("admin", "cashier", "developer")),
):
    return await TableAccountService(db).checkout_table(table_id=table_id, payload=payload, current_user=current_user)


@router.post("/{table_id}/remove-items", summary="Hisobdan taomni olib tashlash (qaytarilgan taom)")
async def remove_bill_items(
    table_id: int,
    payload: RemoveBillItemsRequest,
    db: AsyncSession = Depends(get_db, scope="function"),
    current_user: User = Depends(require_role("admin", "developer")),
):
    """Mijoz taomni qaytarib bersa — uni hisobdan olib tashlash.

    `quantity` berilmasa qator butunlay o'chiriladi. Berilsa shuncha
    dona olib tashlanadi (masalan 3 somsadan 1 tasi qaytarildi).

    Bir xil taom bir nechta buyurtma qatorida bo'lishi mumkin, shuning
    uchun `order_item_ids` ro'yxati yuboriladi va kerakli soni
    oxirgisidan boshlab ayriladi.
    """
    return await TableAccountService(db).remove_bill_items(table_id=table_id, payload=payload, current_user=current_user)


@router.patch("/{table_id}/service-fee", summary="Stol hisobidagi xizmat haqi foizini o'zgartirish")
async def set_table_service_fee(
    table_id: int,
    payload: TableServiceFeeRequest,
    db: AsyncSession = Depends(get_db, scope="function"),
    current_user: User = Depends(require_role("admin", "cashier", "developer")),
):
    """Shu stolning OCHIQ hisobiga boshqa xizmat haqi foizini qo'yish.

    Har stol uchun har xil foiz kerak bo'ladi (masalan VIP xonaga 15%,
    ko'chaga 0%). Sukut bo'yicha sozlamalardagi foiz (12%) ishlatiladi —
    kassir hech narsa qilmasa shu qoladi. O'zgartirsa esa shu stolning
    hisobida ham, chekda ham aynan shu foiz chiqadi.

    Restoranning umumiy sozlamasiga TEGILMAYDI: boshqa stollar
    avvalgidek ishlayveradi.
    """
    return await TableAccountService(db).set_table_service_fee(table_id=table_id, payload=payload, current_user=current_user)


@router.post("/{table_id}/precheck/cancel", summary="Stol пречекини bekor qilish (admin / kassir)")
async def cancel_table_precheck(
    table_id: int,
    db: AsyncSession = Depends(get_db, scope="function"),
    current_user: User = Depends(require_role("admin", "cashier", "developer")),
):
    from app.services.precheck_service import PrecheckService
    return await PrecheckService(db).cancel_table_precheck(table_id=table_id, user=current_user)


@router.post("/{table_id}/print-bill", summary="Stol hisob chekini Printer 1 ga chop etish (Kassa / Mijoz)")
async def print_table_bill(
    table_id: int,
    db: AsyncSession = Depends(get_db, scope="function"),
    current_user: User = Depends(require_role("waiter", "admin", "developer", "cashier")),
):
    """Admin yoki ofitsiant stol hisob chekini (1-Printer: Mijoz cheki) to'g'ridan-to'g'ri chop etadi"""
    return await TableAccountService(db).print_table_bill(table_id=table_id, current_user=current_user)


@router.get("/{table_id}", response_model=TableResponse, summary="Stol ma'lumoti")
async def get_table(
    table_id: int,
    db: AsyncSession = Depends(get_db, scope="function"),
    current_user: User = Depends(require_role("admin", "waiter", "developer")),
):
    return await TableManagementService(db).get_table(table_id=table_id, current_user=current_user)


@router.patch("/{table_id}", response_model=TableResponse, summary="Stolni yangilash")
async def update_table(
    table_id: int,
    payload: TableUpdate,
    db: AsyncSession = Depends(get_db, scope="function"),
    current_user: User = Depends(require_role("admin", "developer")),
):
    return await TableManagementService(db).update_table(table_id=table_id, payload=payload, current_user=current_user)


@router.post("/{table_id}/reserve", response_model=TableResponse, summary="Stolni bron qilish (Zakalat/Avans bilan)")
async def reserve_table(
    table_id: int,
    payload: TableReserveRequest,
    db: AsyncSession = Depends(get_db, scope="function"),
    current_user: User = Depends(require_role("waiter", "admin", "developer", "cashier")),
):
    """Stolni bron qilish va mijoz ma'lumotlari hamda zakalat summasini saqlash"""
    return await TableManagementService(db).reserve_table(table_id=table_id, payload=payload, current_user=current_user)


@router.patch("/{table_id}/status", response_model=TableResponse, summary="Stol holatini o'zgartirish")
async def update_table_status(
    table_id: int,
    table_status: Optional[str] = Query(None),
    payload: Optional[Dict[str, Any]] = Body(None),
    force: bool = Query(False),
    db: AsyncSession = Depends(get_db, scope="function"),
    current_user: User = Depends(require_role("waiter", "admin", "developer", "cashier")),
):
    """Ofitsiant yoki Admin stol holatini (available, occupied, reserved) o'zgartiradi"""
    return await TableManagementService(db).update_table_status(
        table_id=table_id,
        table_status=table_status,
        payload=payload,
        force=force,
        current_user=current_user,
    )


@router.get('/{from_table_id}/merge-preview/{to_table_id}')
async def preview_table_merge(from_table_id: int, to_table_id: int, db: AsyncSession = Depends(get_db, scope="function"),
    user: User = Depends(require_role('waiter', 'admin', 'developer', 'cashier'))):
    return await TableAccountService(db).preview_table_merge(from_table_id=from_table_id, to_table_id=to_table_id, user=user)


@router.post('/{from_table_id}/merge/{to_table_id}')
async def merge_table_accounts(from_table_id: int, to_table_id: int, payload: MergeAccountsRequest,
    db: AsyncSession = Depends(get_db, scope="function"), user: User = Depends(require_role('waiter', 'admin', 'developer', 'cashier')),
    idempotency: IdempotencyHandler = Depends(get_idempotency_handler)):
    return await TableAccountService(db).merge_table_accounts(
        from_table_id=from_table_id,
        to_table_id=to_table_id,
        payload=payload,
        user=user,
        idempotency=idempotency,
    )


@router.get('/{from_table_id}/swap-preview/{to_table_id}')
async def preview_table_swap(from_table_id: int, to_table_id: int,
    db: AsyncSession = Depends(get_db, scope="function"),
    user: User = Depends(require_role('admin', 'cashier', 'developer'))):
    return await TableRelocationService(db).preview_swap(from_table_id, to_table_id, user)


@router.post('/{from_table_id}/swap/{to_table_id}')
async def swap_table_accounts(from_table_id: int, to_table_id: int, payload: TableSwapRequest,
    db: AsyncSession = Depends(get_db, scope="function"),
    user: User = Depends(require_role('admin', 'cashier', 'developer')),
    idempotency: IdempotencyHandler = Depends(get_idempotency_handler)):
    return await TableRelocationService(db).swap_tables(from_table_id, to_table_id, payload, user, idempotency)


@router.post("/{from_table_id}/transfer/{to_table_id}", summary="Stolni boshqa stolga ko'chirish (Transfer)")
async def transfer_table(
    from_table_id: int,
    to_table_id: int,
    payload: Optional[TableTransferRequest] = None,
    db: AsyncSession = Depends(get_db, scope="function"),
    current_user: User = Depends(require_role("waiter", "admin", "developer", "cashier")),
    idempotency: IdempotencyHandler = Depends(get_idempotency_handler),
):
    """Buyurtmalarni boshqa stolga ko'chirish va stollar holatini sinxronlash"""
    return await TableAccountService(db).transfer_table(
        from_table_id=from_table_id,
        to_table_id=to_table_id,
        current_user=current_user,
        payload=payload,
        idempotency=idempotency,
    )


@router.post("/{table_id}/clear", response_model=TableResponse, summary="Stolni tozalash / bo'shatish")
async def clear_table(
    table_id: int,
    force: bool = Query(False),
    db: AsyncSession = Depends(get_db, scope="function"),
    current_user: User = Depends(require_role("waiter", "admin", "developer", "cashier")),
):
    """Mijoz ketganidan keyin stolni bo'sh deb belgilash"""
    return await TableManagementService(db).clear_table(table_id=table_id, force=force, current_user=current_user)


@router.post("/{table_id}/regenerate-qr", response_model=TableResponse, summary="QR kodni yangilash")
async def regenerate_qr(
    table_id: int,
    db: AsyncSession = Depends(get_db, scope="function"),
    current_user: User = Depends(require_role("admin", "developer")),
):
    """Stol uchun yangi QR kod generatsiya"""
    return await TableQrService(db).regenerate_qr(table_id=table_id, current_user=current_user)


@router.delete("/{table_id}", status_code=204, summary="Stolni o'chirish")
async def delete_table(
    table_id: int,
    db: AsyncSession = Depends(get_db, scope="function"),
    current_user: User = Depends(require_role("admin", "developer")),
):
    return await TableManagementService(db).delete_table(table_id=table_id, current_user=current_user)
