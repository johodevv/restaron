"""Cancellation reasons: staff read the list; admin adds, renames, sorts and switches reasons off."""
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.audit import log_audit_event
from app.core.cancel_reasons import ensure_default_reasons
from app.core.database import get_db
from app.core.security import require_role
from app.models.cancel_reason import CancelReason
from app.models.user import User
from app.schemas.cancel_reason import CancelReasonCreate, CancelReasonResponse, CancelReasonUpdate

router = APIRouter(prefix="/cancel-reasons", tags=["Bekor qilish sabablari"])
EDITORS = ("admin", "developer")


def _restaurant_of(user: User, asked: Optional[int]) -> int:
    role = user.role.value if hasattr(user.role, "value") else str(user.role)
    if role == "developer" and asked:
        return asked
    return user.restaurant_id or asked or 1


async def _duplicate(db, restaurant_id, name, skip_id=None) -> bool:
    query = select(CancelReason.id).where(CancelReason.restaurant_id == restaurant_id,
                                          CancelReason.is_active.is_(True),
                                          func.lower(CancelReason.name) == name.lower())
    if skip_id:
        query = query.where(CancelReason.id != skip_id)
    return (await db.execute(query)).first() is not None


async def _own_reason(db, reason_id: int, user: User) -> CancelReason:
    reason = await db.get(CancelReason, reason_id)
    if not reason or reason.restaurant_id != _restaurant_of(user, reason.restaurant_id if reason else None):
        raise HTTPException(404, "Sabab topilmadi")
    return reason


@router.get("/", response_model=List[CancelReasonResponse], summary="Bekor qilish sabablari")
async def list_reasons(
    restaurant_id: Optional[int] = None,
    include_inactive: bool = False,
    db: AsyncSession = Depends(get_db, scope="function"),
    current_user: User = Depends(require_role("waiter", "cashier", "admin", "developer")),
):
    rid = _restaurant_of(current_user, restaurant_id)
    if await ensure_default_reasons(db, rid):
        await db.commit()
    query = select(CancelReason).where(CancelReason.restaurant_id == rid)
    role = current_user.role.value if hasattr(current_user.role, "value") else str(current_user.role)
    if not (include_inactive and role in EDITORS):
        query = query.where(CancelReason.is_active.is_(True))
    return (await db.execute(query.order_by(CancelReason.sort_order, CancelReason.id))).scalars().all()


@router.post("/", response_model=CancelReasonResponse, status_code=201, summary="Yangi sabab")
async def create_reason(
    payload: CancelReasonCreate,
    restaurant_id: Optional[int] = None,
    db: AsyncSession = Depends(get_db, scope="function"),
    current_user: User = Depends(require_role(*EDITORS)),
):
    rid = _restaurant_of(current_user, restaurant_id)
    await ensure_default_reasons(db, rid)
    if await _duplicate(db, rid, payload.name):
        raise HTTPException(409, "Bunday sabab ro‘yxatda bor")
    order = payload.sort_order
    if order is None:
        order = ((await db.execute(select(func.max(CancelReason.sort_order))
                                   .where(CancelReason.restaurant_id == rid))).scalar() or 0) + 1
    reason = CancelReason(restaurant_id=rid, name=payload.name, write_off=payload.write_off,
                          comment_required=payload.comment_required, is_active=True, sort_order=order)
    db.add(reason)
    await db.flush()
    await log_audit_event(db=db, restaurant_id=rid, action="cancel_reason_changed", user=current_user,
                          entity_type="cancel_reason", entity_id=reason.id,
                          details={"change": "created", "name": reason.name, "write_off": reason.write_off,
                                   "comment_required": reason.comment_required})
    await db.commit()
    await db.refresh(reason)
    return reason


@router.patch("/{reason_id}", response_model=CancelReasonResponse, summary="Sababni o‘zgartirish")
async def update_reason(
    reason_id: int,
    payload: CancelReasonUpdate,
    db: AsyncSession = Depends(get_db, scope="function"),
    current_user: User = Depends(require_role(*EDITORS)),
):
    reason = await _own_reason(db, reason_id, current_user)
    changes = payload.model_dump(exclude_unset=True)
    name = changes.get("name", reason.name)
    if (changes.get("is_active", reason.is_active) and
            await _duplicate(db, reason.restaurant_id, name, skip_id=reason.id)):
        raise HTTPException(409, "Bunday sabab ro‘yxatda bor")
    before = {key: getattr(reason, key) for key in changes}
    for key, value in changes.items():
        setattr(reason, key, value)
    await log_audit_event(db=db, restaurant_id=reason.restaurant_id, action="cancel_reason_changed",
                          user=current_user, entity_type="cancel_reason", entity_id=reason.id,
                          details={"change": "updated", "before": before, "after": changes})
    await db.commit()
    await db.refresh(reason)
    return reason


@router.delete("/{reason_id}", status_code=204, summary="Sababni o‘chirish (ro‘yxatdan olinadi, tarix qoladi)")
async def delete_reason(
    reason_id: int,
    db: AsyncSession = Depends(get_db, scope="function"),
    current_user: User = Depends(require_role(*EDITORS)),
):
    reason = await _own_reason(db, reason_id, current_user)
    if reason.is_active:
        reason.is_active = False
        await log_audit_event(db=db, restaurant_id=reason.restaurant_id, action="cancel_reason_changed",
                              user=current_user, entity_type="cancel_reason", entity_id=reason.id,
                              details={"change": "switched_off", "name": reason.name})
        await db.commit()
