"""Shared locking order for order, payment and table mutations."""
from sqlalchemy import select, update, func, or_, and_, text
from fastapi import HTTPException


TABLE_LOCK = 73413


async def lock_table_keys(db, table_ids):
    """PostgreSQL: one transaction at a time per table.

    Table-scoped actions share the restaurant lock (app/core/tenant.py), so this
    key keeps two of them on the same table in line. It is taken in table id
    order and before any row of that table or of its accounts; whoever holds it
    may then lock those rows in any order without a deadlock.
    """
    if db.bind.dialect.name != 'postgresql':
        return
    # Skip keys this transaction already holds. Keyed by the innermost
    # transaction: a rolled-back savepoint releases the keys taken inside it.
    current = db.sync_session.get_nested_transaction() or db.sync_session.get_transaction()
    held = db.info.get('_table_keys')
    if held is None or held[0] is not current:
        held = db.info['_table_keys'] = (current, set())
    for table_id in sorted({int(i) for i in table_ids if i is not None} - held[1]):
        await db.execute(text('SELECT pg_advisory_xact_lock(:kind, :id)'),
                         {'kind': TABLE_LOCK, 'id': table_id})
        held[1].add(table_id)


async def lock_rows(db, model, ids):
    ids = sorted(set(i for i in ids if i is not None))
    if not ids:
        return
    if db.bind.dialect.name == 'sqlite':
        values = {'id': model.id}
        if hasattr(model, 'updated_at'):
            values['updated_at'] = model.updated_at
        if not db.info.get('write_request'):
            await db.execute(update(model).where(model.id.in_(ids)).values(**values))
    else:
        if model.__tablename__ == 'tables':
            await lock_table_keys(db, ids)
        elif model.__tablename__ == 'orders':
            await lock_table_keys(db, await db.scalars(select(model.table_id).where(model.id.in_(ids))))
        # NO KEY UPDATE excludes other writers of these rows but, unlike FOR
        # UPDATE, lets other transactions insert rows that merely reference them.
        await db.execute(select(model.id).where(model.id.in_(ids)).order_by(model.id)
                         .with_for_update(key_share=True))
    # Preserve unexplained legacy amounts. A normal edit must not silently
    # recalculate a damaged historical account from its remaining item rows.
    if model.__tablename__ in ('orders', 'tables'):
        from app.models.order import Order, OrderItem
        line_sum = select(func.coalesce(func.sum(OrderItem.total_price), 0)).where(OrderItem.order_id == Order.id).scalar_subquery()
        tender = sum(func.coalesce(getattr(Order, field), 0) for field in
                     ('cash_amount', 'card_amount', 'click_amount', 'debt_amount', 'advance_amount'))
        scope = Order.id.in_(ids) if model.__tablename__ == 'orders' else and_(Order.table_id.in_(ids), Order.is_paid == False, Order.status.notin_(['PAID','CANCELLED']))
        broken = await db.scalar(select(Order.id).where(scope, or_(
            func.abs(func.coalesce(Order.subtotal, 0) - line_sum) > .01,
            and_(Order.is_paid == True, func.abs(func.coalesce(Order.total, 0) - tender) > .01),
        )).limit(1))
        if broken is not None:
            raise HTTPException(409, f'Hisob #{broken}: eski summalar taomlar yoki to‘lovlarga mos emas. Dalil asosida tekshirish kerak; yozuv o‘zgartirilmadi.')
