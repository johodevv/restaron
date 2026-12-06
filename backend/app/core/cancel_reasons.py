"""Cancellation reasons (AliPos «Причины отмены»): one checked reason for every cut of a dish the
kitchen already has and for every cancelled order. The reason is stored with the audit record."""
from fastapi import HTTPException
from sqlalchemy import func, select

from app.models.cancel_reason import CancelReason

# Seeded once per restaurant, the first time its list is read; the admin edits or switches them off.
DEFAULT_REASONS = (
    # name, write_off (dish already made), comment_required
    ("Mehmon fikrini o‘zgartirdi", False, False),
    ("Ofitsiant xatosi", False, False),
    ("Taom tugagan (stop-list)", False, False),
    ("Uzoq tayyorlandi", True, False),
    ("Taom sifatsiz yoki buzilgan", True, False),
    ("Boshqa", False, True),
)
MIN_COMMENT = 3
MISSING_REASON = ("Oshxonaga yuborilgan taomni bekor qilish uchun sabab tanlang. "
                  "Sabab oynasi chiqmasa, sahifani yangilang.")


async def ensure_default_reasons(db, restaurant_id: int) -> bool:
    """Create the default list for a restaurant that has never had one. Returns True when added."""
    count = (await db.execute(select(func.count(CancelReason.id))
                              .where(CancelReason.restaurant_id == restaurant_id))).scalar() or 0
    if count:
        return False
    for order, (name, write_off, comment_required) in enumerate(DEFAULT_REASONS):
        db.add(CancelReason(restaurant_id=restaurant_id, name=name, write_off=write_off,
                            comment_required=comment_required, is_active=True, sort_order=order))
    await db.flush()
    return True


async def resolve_cancel_reason(db, restaurant_id: int, reason_id, comment, *, dish: bool = False) -> dict:
    """Check the chosen reason before anything changes; returns what the audit record stores.

    `dish`: a cut of one dish (owner, 2026-12-06): the reason and the comment are optional, the admin is not
    asked at all. A whole cancelled order still needs a reason."""
    text = (comment or "").strip()
    if reason_id is None:
        if dish:
            return {"reason_id": None, "reason": None, "write_off": False, "comment": text or None}
        raise HTTPException(422, MISSING_REASON)
    reason = await db.get(CancelReason, reason_id)
    if not reason or reason.restaurant_id != restaurant_id or not reason.is_active:
        raise HTTPException(422, "Bu sabab endi ro‘yxatda yo‘q. Ro‘yxatni yangilab, boshqa sabab tanlang.")
    if reason.comment_required and not dish and len(text) < MIN_COMMENT:
        raise HTTPException(422, f"«{reason.name}» uchun izoh yozing (kamida {MIN_COMMENT} belgi).")
    return {"reason_id": reason.id, "reason": reason.name, "write_off": bool(reason.write_off),
            "comment": text or None}


def cut_amount(item, cancelled_qty) -> float:
    """Bill value of the cancelled part of a line, before the line changes."""
    quantity = item.quantity or 0
    if not quantity or not cancelled_qty:
        return 0.0
    return round((item.total_price or 0.0) * min(cancelled_qty, quantity) / quantity, 2)
