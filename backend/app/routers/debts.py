from datetime import datetime, timezone
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func, and_, or_
from typing import List, Optional

from app.core.database import get_db
from app.core.security import require_role
from app.models.debt import Debt, DebtPaymentRecord
from app.core.transactions import lock_rows
from app.core.idempotency import IdempotencyHandler, get_idempotency_handler
from app.models.restaurant import Restaurant, RestaurantSettings
from app.models.user import User
from app.schemas.debt import (
    DebtCreate, DebtUpdate, DebtPayment,
    DebtResponse, DebtStatsResponse, SendSMSRequest
)
from app.core.sms_telegram import send_sms


from app.services.debts_support import (
    validate_debt_customer,
)
from app.services.debts import DebtService

router = APIRouter(prefix="/debts", tags=["📒 Qarzlar (Nasiya Daftari)"])


@router.get("/", response_model=List[DebtResponse], summary="Qarzlar ro'yxati")
async def list_debts(
    restaurant_id: int,
    status_filter: Optional[str] = Query(None, description="unpaid, partially_paid, paid"),
    search: Optional[str] = Query(None, description="Mijoz ismi yoki telefon raqami"),
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    db: AsyncSession = Depends(get_db, scope="function"),
    current_user: User = Depends(require_role("admin", "cashier", "waiter", "developer")),
):
    """Qarzlar ro'yxatini filtrlash va qidirish bilan olish"""
    return await DebtService(db).list_debts(
        restaurant_id=restaurant_id,
        status_filter=status_filter,
        search=search,
        limit=limit,
        offset=offset,
        current_user=current_user,
    )


@router.get("/stats", response_model=DebtStatsResponse, summary="Qarzlar bo'yicha umumiy statistika")
async def get_debt_stats(
    restaurant_id: int,
    db: AsyncSession = Depends(get_db, scope="function"),
    current_user: User = Depends(require_role("admin", "cashier", "developer")),
):
    """Umumiy qarz summasi, yig'ilgan summa va qarzdorlar soni"""
    return await DebtService(db).get_debt_stats(restaurant_id=restaurant_id, current_user=current_user)


@router.post("/", response_model=DebtResponse, status_code=201, summary="Yangi qarz qo'shish")
async def create_debt(
    payload: DebtCreate,
    db: AsyncSession = Depends(get_db, scope="function"),
    current_user: User = Depends(require_role("admin", "cashier", "developer")),
    idempotency: IdempotencyHandler = Depends(get_idempotency_handler),
):
    """Yangi qarzdor qaydini yaratish (faqat admin, cashier, developer)"""
    return await DebtService(db).create_debt(payload=payload, current_user=current_user, idempotency=idempotency)


@router.get("/{debt_id}", response_model=DebtResponse, summary="Alohida qarz ma'lumoti")
async def get_debt(
    debt_id: int,
    db: AsyncSession = Depends(get_db, scope="function"),
    current_user: User = Depends(require_role("admin", "cashier", "waiter", "developer")),
):
    return await DebtService(db).get_debt(debt_id=debt_id, current_user=current_user)


@router.get("/{debt_id}/payments")
async def debt_payment_history(
    debt_id: int, db: AsyncSession = Depends(get_db, scope="function"),
    current_user: User = Depends(require_role("admin", "cashier", "developer")),
):
    debt = await DebtService(db).get_debt(debt_id, current_user)
    rows = await db.execute(
        select(DebtPaymentRecord.created_at, DebtPaymentRecord.amount)
        .where(DebtPaymentRecord.debt_id == debt.id, DebtPaymentRecord.restaurant_id == debt.restaurant_id)
        .order_by(DebtPaymentRecord.created_at.desc(), DebtPaymentRecord.id.desc())
    )
    return [dict(row) for row in rows.mappings()]


@router.patch("/{debt_id}/pay", response_model=DebtResponse, summary="Qarzni to'lash (qisman yoki to'liq)")
async def pay_debt(
    debt_id: int,
    payload: DebtPayment,
    db: AsyncSession = Depends(get_db, scope="function"),
    current_user: User = Depends(require_role("admin", "cashier", "developer")),
    idempotency: IdempotencyHandler = Depends(get_idempotency_handler),
):
    """Qarzga to'lov kiritish (faqat admin, cashier, developer)"""
    return await DebtService(db).pay_debt(
        debt_id=debt_id,
        payload=payload,
        current_user=current_user,
        idempotency=idempotency,
    )


@router.post("/{debt_id}/send-sms", summary="Qarzdorga SMS eslatma yuborish")
async def send_debt_sms(
    debt_id: int,
    payload: Optional[SendSMSRequest] = None,
    db: AsyncSession = Depends(get_db, scope="function"),
    current_user: User = Depends(require_role("admin", "developer")),
):
    """Admin qarzdorning telefon raqamiga eslatma SMS yuboradi"""
    return await DebtService(db).send_debt_sms(debt_id=debt_id, payload=payload, current_user=current_user)


@router.delete("/{debt_id}", status_code=204, summary="Qarzni o'chirish")
async def delete_debt(
    debt_id: int,
    db: AsyncSession = Depends(get_db, scope="function"),
    current_user: User = Depends(require_role("admin", "developer")),
):
    return await DebtService(db).delete_debt(debt_id=debt_id, current_user=current_user)
