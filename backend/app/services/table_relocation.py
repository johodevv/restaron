"""Swap two occupied tables atomically without changing money or reprinting food."""
from fastapi import HTTPException
from sqlalchemy import select
from app.core.audit import log_audit_event
from app.core.deposits import record_movement
from app.core.transactions import lock_rows
from app.core.table_assignment import open_accounts, owner_id
from app.models import Order, Table
from app.models.table import TableStatus
from app.websockets.manager import manager


class TableRelocationService:
    def __init__(self, db):
        self.db = db

    async def preview_swap(self, source_id, target_id, user):
        return (await self._read_swap(source_id, target_id, user))[-1]

    async def _read_swap(self, source_id, target_id, user):
        if getattr(user.role, 'value', user.role) not in ('admin', 'cashier', 'developer'):
            raise HTTPException(403, 'Stollarni faqat admin yoki kassir almashtiradi')
        if source_id == target_id:
            raise HTTPException(400, 'Ikkita boshqa stol tanlang')
        tables = list((await self.db.scalars(select(Table).where(
            Table.id.in_([source_id, target_id])).execution_options(populate_existing=True))).all())
        by_id = {table.id: table for table in tables}
        if len(by_id) != 2:
            raise HTTPException(404, 'Stol topilmadi')
        source_table, target_table = by_id[source_id], by_id[target_id]
        if source_table.restaurant_id != target_table.restaurant_id or (
            getattr(user.role, 'value', user.role) != 'developer' and source_table.restaurant_id != user.restaurant_id
        ):
            raise HTTPException(403, 'Boshqa restoran stollarini almashtirib bo‘lmaydi')
        if any(not table.is_active or table.status in (TableStatus.RESERVED, TableStatus.MAINTENANCE) for table in tables):
            raise HTTPException(409, 'Faqat faol, bron va ta’mirda bo‘lmagan band stollarni tanlang')
        accounts = await open_accounts(self.db, [source_id, target_id])
        if any(len(accounts[identity]) != 1 for identity in (source_id, target_id)):
            raise HTTPException(409, 'Har ikkala stolda bittadan ochiq hisob bo‘lishi kerak')
        source, target = accounts[source_id][0][0], accounts[target_id][0][0]
        if any(order.order_type not in ('table', 'dine_in') for order in (source, target)):
            raise HTTPException(409, 'Faqat stoldagi buyurtmalarni almashtirish mumkin')
        preview = dict(source_table_id=source_id, target_table_id=target_id,
            source_order_id=source.id, target_order_id=target.id,
            source_version=source.version, target_version=target.version,
            source_number=source.order_number, target_number=target.order_number,
            source_total=source.total, target_total=target.total,
            source_deposit=source_table.deposit_amount or 0, target_deposit=target_table.deposit_amount or 0)
        owners = (owner_id(source_table, accounts[source_id]), owner_id(target_table, accounts[target_id]))
        return source_table, target_table, source, target, owners, preview

    async def swap_tables(self, source_id, target_id, payload, user, idempotency):
        cached = await idempotency.get_cached_response(user.id)
        if cached is not None:
            return cached
        await lock_rows(self.db, Order, [payload.source_order_id, payload.target_order_id])
        await lock_rows(self.db, Table, [source_id, target_id])
        source_table, target_table, source, target, owners, before = await self._read_swap(source_id, target_id, user)
        if (source.id, target.id, source.version, target.version) != (
            payload.source_order_id, payload.target_order_id, payload.source_version, payload.target_version
        ):
            raise HTTPException(409, 'Hisoblar o‘zgargan. Stollarni yangilab qayta tekshiring')

        # The deposit and guest information follow the account. Ledger entries
        # transfer balances only; swapping never receives/refunds cash.
        for old, new in ((source_table, target_table), (target_table, source_table)):
            amount = old.deposit_amount or 0
            if amount:
                await record_movement(self.db, old, user, -amount, 'transfer_out')
                await record_movement(self.db, new, user, amount, 'transfer_in')
                await self.db.flush()
        for name in ('deposit_amount', 'reserved_by_name', 'reserved_by_phone',
                     'reserved_time', 'reserved_guests', 'reservation_note'):
            previous_source = getattr(source_table, name)
            setattr(source_table, name, getattr(target_table, name))
            setattr(target_table, name, previous_source)
        # The startup partial UNIQUE index forbids temporarily putting both
        # open accounts on one table. Vacate one slot inside this transaction;
        # readers see the old committed pair until all three updates commit.
        source.table_id = None
        await self.db.flush()
        target.table_id = source_id
        target.hall_name = source_table.room
        target.version += 1
        await self.db.flush()
        source.table_id = target_id
        source.hall_name = target_table.room
        source.version += 1
        for table, order, owner in ((target_table, source, owners[0]), (source_table, target, owners[1])):
            table.status = TableStatus.OCCUPIED
            table.assigned_order_id = order.id
            table.assigned_waiter_id = owner
            table.assignment_expires_at = None
            # Old QR unlock/PIN does not grant access to the arriving account.
            table.is_unlocked = False
            table.current_pin = None
        await self.db.flush()
        result = dict(success=True, source_table_id=source_id, target_table_id=target_id,
            source_order_id=source.id, target_order_id=target.id,
            source_version=source.version, target_version=target.version)
        audit = await log_audit_event(self.db, source.restaurant_id, 'table_accounts_swapped',
            user=user, entity_type='table', entity_id=source_id, details=dict(before=before, after=result))
        if audit is None:
            raise HTTPException(500, 'Almashtirish tarixi saqlanmadi; hisoblar o‘zgartirilmadi')
        await idempotency.save_response(user.id, result)
        await self.db.commit()
        # Existing kitchen dispatch snapshots and archives are untouched. Only
        # future additions are routed with the order's new table relationship.
        for table_id in (source_id, target_id):
            await manager.broadcast_to_restaurant(source.restaurant_id,
                dict(type='table_status_updated', table_id=table_id, status='occupied', new_status='occupied'))
            await manager.broadcast_to_table(source.restaurant_id, table_id,
                dict(type='order_updated', table_id=table_id))
        for order in (source, target):
            await manager.broadcast_to_restaurant(source.restaurant_id,
                dict(type='order_updated', order_id=order.id, table_id=order.table_id))
        return result
