"""Retire a login while keeping transactions and display names available."""
from fastapi import HTTPException
from sqlalchemy import delete, func, or_, select, update

from app.core.audit import log_audit_event
from app.models import Order, Table, Review, Notification, ReceiptArchive, ShiftReport
from app.models.audit_log import AuditLog
from app.models.debt import DebtPaymentRecord
from app.models.deposit import DepositMovement
from app.models.idempotency import IdempotencyKey
from app.models.order import OrderStatus
from app.models.user import StaffHistory, User, UserRole


async def retire_staff_account(db, target: User, actor: User):
    if target.id == actor.id or target.role not in (UserRole.WAITER, UserRole.CHEF, UserRole.CASHIER):
        raise HTTPException(403, 'Faqat bo‘shatilgan ofitsiant, oshpaz yoki kassir akkauntini o‘chirsa bo‘ladi')
    if target.is_active or not target.is_dismissed:
        raise HTTPException(409, 'Akkauntni butunlay o‘chirishdan oldin xodimni bo‘shating')

    assigned_orders = select(Table.assigned_order_id).where(Table.assigned_waiter_id == target.id)
    open_counts = (await db.execute(select(
        func.count(Order.id),
        func.count(Order.table_id),
    ).where(
        Order.restaurant_id == target.restaurant_id,
        Order.is_paid.is_(False),
        Order.status.notin_([OrderStatus.PAID, OrderStatus.CANCELLED]),
        or_(Order.waiter_id == target.id, Order.id.in_(assigned_orders)),
    ))).one()
    if open_counts[0]:
        instructions = 'Ochiq stollarni boshqa faol ofitsiantga topshiring.'
        if open_counts[0] > open_counts[1]:
            instructions += ' Ochiq olib ketish yoki yetkazish hisoblarini kassada yakunlang.'
        raise HTTPException(409, f'{open_counts[0]} ta ochiq hisob mavjud. {instructions}')

    name = target.full_name or target.username
    db.add(StaffHistory(id=target.id, restaurant_id=target.restaurant_id, full_name=name, role=target.role))
    # A final archived receipt is evidence of the name at the time of the sale.
    archived_name = select(ReceiptArchive.waiter_name).where(
        ReceiptArchive.restaurant_id == Order.restaurant_id,
        ReceiptArchive.order_id == Order.id,
        ReceiptArchive.receipt_type == 'final_bill',
        ReceiptArchive.waiter_name.is_not(None),
        ReceiptArchive.waiter_name != '',
    ).order_by(ReceiptArchive.id.desc()).limit(1).correlate(Order).scalar_subquery()
    await db.execute(update(Order).where(Order.waiter_id == target.id).values(
        waiter_id=None, historical_waiter_id=target.id,
        waiter_name_snapshot=func.coalesce(Order.waiter_name_snapshot, archived_name, name),
    ))
    for model, live_id, historical_id in (
        (DepositMovement, DepositMovement.user_id, DepositMovement.historical_user_id),
        (DebtPaymentRecord, DebtPaymentRecord.user_id, DebtPaymentRecord.historical_user_id),
        (Review, Review.waiter_id, Review.historical_waiter_id),
        (ShiftReport, ShiftReport.cashier_user_id, ShiftReport.historical_cashier_id),
    ):
        await db.execute(update(model).where(live_id == target.id).values({
            live_id: None, historical_id: target.id,
        }))
    await db.execute(update(Table).where(Table.assigned_waiter_id == target.id).values(
        assigned_waiter_id=None, assigned_order_id=None, assignment_expires_at=None,
    ))
    await db.execute(update(AuditLog).where(AuditLog.user_id == target.id).values(user_id=None))
    await db.execute(update(IdempotencyKey).where(IdempotencyKey.user_id == target.id).values(user_id=None))
    # A personal notification must not become a broadcast to the entire venue.
    await db.execute(delete(Notification).where(Notification.user_id == target.id))
    audit = await log_audit_event(
        db, target.restaurant_id or 1, 'staff_account_deleted', user=actor,
        entity_type='user', entity_id=target.id, details={'full_name': name, 'role': target.role.value},
    )
    if audit is None:
        raise HTTPException(503, 'O‘chirish tarixga yozilmadi. Qayta urinib ko‘ring.')
    await db.execute(delete(User).where(User.id == target.id))
