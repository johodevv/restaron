"""AliPos «Пречек»: once the guest's bill (pre-check) is printed the order is locked, so the printed bill and the
bill that gets paid are the same. Admin or cashier cancels the pre-check to change it (logged)."""
from datetime import datetime, timezone

from fastapi import HTTPException

PRECHECK_LOCKED = ("Пречек chiqarilgan — hisob qulflangan. Taom qo'shish yoki o'zgartirish uchun "
                   "admin yoki kassir пречекни bekor qilsin.")
UNLOCK_ROLES = ("admin", "cashier", "developer")


def ensure_not_prechecked(*orders) -> None:
    """Refuse any change to the bill of an open order whose pre-check locked it."""
    for order in orders:
        if order is not None and getattr(order, "precheck_locked", False) and not order.is_paid:
            raise HTTPException(status_code=409, detail=PRECHECK_LOCKED)


def mark_prechecked(order, settings) -> None:
    """Called when the guest's bill is printed. A reprint keeps the first time."""
    if order.is_paid:
        return
    if not order.precheck_at:
        order.precheck_at = datetime.now(timezone.utc)
    order.precheck_locked = bool(getattr(settings, "lock_after_precheck", True))


def clear_precheck(order) -> bool:
    if not order.precheck_at and not order.precheck_locked:
        return False
    order.precheck_at = None
    order.precheck_locked = False
    return True
