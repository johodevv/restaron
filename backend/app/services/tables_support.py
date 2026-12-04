from app.schemas.table import TableZoneResponse
import os
import time
import logging
import qrcode
from pydantic import BaseModel, Field
from fastapi import HTTPException, Request
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func
from typing import List, Optional
from app.core.config import settings
from app.core.rate_limit import get_client_ip
from app.models.table import Table, TableStatus, TableZone
from app.models.user import User
from app.models.order import Order, OrderStatus
from app.schemas.table import TableResponse
from app.websockets.manager import manager
from app.core.disk_utils import ensure_disk_space
from app.core.money import money_sum

"""
Stollar API — QR kod generatsiya bilan
"""


logger = logging.getLogger("tables")


def scan_rate_limit_key(request: Request) -> str:
    ip = get_client_ip(request)
    qr_token = request.path_params.get("qr_token", "")
    return f"scan:{ip}:{qr_token}"


def unlock_rate_limit_key(request: Request) -> str:
    ip = get_client_ip(request)
    table_id = request.path_params.get("table_id", "")
    return f"unlock:{ip}:{table_id}"


_cached_qr_base_url: Optional[str] = None


_qr_base_url_cached_at: float = 0.0


def get_qr_base_url() -> str:
    """QR uchun ishlatilgan base URL ni aniqlash (xotirada 60 soniya keshlanadi).
    SERVER_ONLINE_URL.txt mavjud bo'lsa (Cloudflare tunnel aktiv), uni ishlatadi.
    Aks holda settings.QR_BASE_URL ni ishlatadi."""
    global _cached_qr_base_url, _qr_base_url_cached_at
    now = time.time()
    if _cached_qr_base_url and (now - _qr_base_url_cached_at < 60.0):
        return _cached_qr_base_url

    # SERVER_ONLINE_URL.txt ni mumkin bo'lgan yo'llardan qidirish
    possible_paths = [
        os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "..", "..", "SERVER_ONLINE_URL.txt")),
        os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "..", "SERVER_ONLINE_URL.txt")),
        os.path.abspath("SERVER_ONLINE_URL.txt"),
    ]
    resolved = settings.QR_BASE_URL.rstrip("/")
    for p in possible_paths:
        if os.path.exists(p):
            try:
                with open(p, "r", encoding="utf-8") as f:
                    val = f.read().strip()
                if val.startswith("http"):
                    resolved = val.rstrip("/")
                    break
            except Exception:
                pass

    _cached_qr_base_url = resolved
    _qr_base_url_cached_at = now
    return resolved


def generate_qr_image(url: str, token: str) -> str:
    """QR kod rasm yaratish va saqlash"""
    upload_dir = os.path.join(settings.UPLOAD_DIR, "qr_codes")
    os.makedirs(upload_dir, exist_ok=True)

    qr = qrcode.QRCode(
        version=1,
        error_correction=qrcode.constants.ERROR_CORRECT_H,
        box_size=10,
        border=4,
    )
    qr.add_data(url)
    qr.make(fit=True)

    img = qr.make_image(fill_color="black", back_color="white")
    file_name = f"{token}.png"
    file_path = os.path.join(upload_dir, file_name)
    ensure_disk_space(required_mb=5, path=upload_dir)
    img.save(file_path)

    return f"/uploads/qr_codes/{file_name}"


def norm_zone(room: Optional[str]) -> Optional[str]:
    """Zona nomini solishtirish uchun tozalash (bo'sh -> None)"""
    v = (room or "").strip()
    return v or None


async def ensure_table_number_free(
    db: AsyncSession, restaurant_id: int, number: int,
    room: Optional[str], exclude_id: Optional[int] = None,
) -> None:
    """Stol raqami SHU ZONADA bandmi — tekshiradi.

    Raqam butun restoran bo'yicha emas, HAR ZONADA alohida yagona
    bo'lishi kerak: "Ko'cha 8" bo'lsa ham "Zal 8" qo'shsa bo'ladi.
    """
    zone = norm_zone(room)
    q = select(Table).where(
        Table.restaurant_id == restaurant_id,
        Table.number == number,
    )
    if exclude_id is not None:
        q = q.where(Table.id != exclude_id)
    res = await db.execute(q)

    for t in res.scalars().all():
        if norm_zone(t.room) == zone:
            joy = f'"{zone}" zonasida' if zone else "zonasiz stollar orasida"
            raise HTTPException(
                status_code=409,
                detail=f"#{number} raqamli stol {joy} allaqachon mavjud. "
                       f"Boshqa raqam tanlang yoki stolni boshqa zonaga qo'shing.",
            )


async def _zone_rows(db: AsyncSession, restaurant_id: int) -> List[TableZoneResponse]:
    """Zonalar ro'yxati + har birida nechta stol borligi"""
    z_res = await db.execute(
        select(TableZone)
        .where(TableZone.restaurant_id == restaurant_id, TableZone.is_active == True)
        .order_by(TableZone.sort_order.asc(), TableZone.id.asc())
    )
    zones = z_res.scalars().all()

    cnt_res = await db.execute(
        select(Table.room, func.count(Table.id))
        .where(Table.restaurant_id == restaurant_id)
        .group_by(Table.room)
    )
    counts = {(r or "").strip(): c for r, c in cnt_res.all()}

    return [
        TableZoneResponse(
            id=z.id,
            restaurant_id=z.restaurant_id,
            name=z.name,
            sort_order=z.sort_order or 0,
            tables_count=counts.get((z.name or "").strip(), 0),
        )
        for z in zones
    ]


async def table_responses_with_accounts(db, tables):
    """Open accounts determine occupancy even if a historical status is stale.

    Derive the display without rewriting any table, order or money on a GET.
    """
    ids = [table.id for table in tables]
    if not ids:
        return []
    from app.core.table_assignment import open_accounts, owner_id
    accounts = await open_accounts(db, ids, for_display=True)
    owner_ids = {owner_id(table, accounts[table.id]) for table in tables} - {None}
    # Open accounts already join the waiter name. Only empty claims or an
    # explicit assignment differing from the account owner need a lookup.
    names = {row[0].waiter_id: row[1] for rows in accounts.values() for row in rows
             if row[0].waiter_id in owner_ids}
    missing_names = owner_ids - names.keys()
    if missing_names:
        names.update((await db.execute(select(User.id, User.full_name).where(
            User.id.in_(missing_names)))).all())
    responses = []
    for table in tables:
        response = TableResponse.model_validate(table)
        current = accounts[table.id]
        count = len(current)
        response.occupied_since = min((row[0].created_at for row in current if row[0].created_at), default=None)
        # Reuse the account snapshot fetched for all tables; no per-card query
        # or recalculation at today's menu prices, and no writes on GET.
        if current:
            response.open_bill_total = money_sum(row[0].total for row in current)
            response.open_bill_due = max(0, money_sum([
                response.open_bill_total, -(table.deposit_amount or 0),
            ]))
            response.serving_waiter_names = sorted({row[1] for row in current if row[1]})
            printed = [row[0].precheck_at for row in current if row[0].precheck_at]
            response.precheck_at = max(printed) if printed else None
            response.precheck_locked = any(bool(row[0].precheck_locked) for row in current)
        order_id = current[0][0].id if count == 1 else None
        response.assigned_waiter_id = owner_id(table, current)
        response.assigned_waiter_name = names.get(response.assigned_waiter_id)
        if current or response.assigned_waiter_id is None:
            response.assignment_expires_at = None
        response.open_orders_count = count
        response.active_order_id = order_id if count == 1 else None
        response.active_order_version = current[0][0].version if count == 1 else None
        response.is_occupied = count > 0
        if count and table.status == TableStatus.AVAILABLE:
            response.status = TableStatus.OCCUPIED
        elif not count and table.status == TableStatus.OCCUPIED:
            response.status = TableStatus.AVAILABLE
        responses.append(response)
    return responses


async def _assignment_result(db, table, changed):
    response = (await table_responses_with_accounts(db, [table]))[0]
    await db.commit()
    if changed:
        await manager.broadcast_to_restaurant(table.restaurant_id, {
            'type': 'table_assignment_changed', 'table_id': table.id,
            'assigned_waiter_id': response.assigned_waiter_id,
            'assigned_waiter_name': response.assigned_waiter_name,
            'assignment_expires_at': response.assignment_expires_at.isoformat() if response.assignment_expires_at else None,
        })
    return response


async def open_orders_count(db: AsyncSession, table_id: int) -> int:
    """Ochiq (is_paid=False, status CANCELLED/PAID emas) buyurtmalar soni"""
    res = await db.execute(
        select(func.count(Order.id)).where(
            Order.table_id == table_id,
            Order.is_paid == False,
            Order.status.notin_([OrderStatus.PAID, OrderStatus.CANCELLED]),
        )
    )
    return res.scalar() or 0


async def get_open_orders(db: AsyncSession, table_id: int) -> List[Order]:
    """Ochiq (is_paid=False, status CANCELLED/PAID emas) buyurtmalar ro'yxati"""
    res = await db.execute(
        select(Order).where(
            Order.table_id == table_id,
            Order.is_paid == False,
            Order.status.notin_([OrderStatus.PAID, OrderStatus.CANCELLED]),
        )
    )
    return res.scalars().all()
