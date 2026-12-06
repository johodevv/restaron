"""Persistent table ownership, enforced inside the request transaction.

Every waiter may open any table. The waiter whose order opens the account
serves it until checkout or an audited reassignment; an empty-table claim only
shows who is seating guests and never closes the table to others. At another
waiter's table a waiter may add, change and remove dishes and send their own
dishes to the kitchen; closing, printing, moving and notes stay with the
account's waiter. Closing/moving an account makes its old marker inert.
SQLite writers and PostgreSQL tenant writers are serialized before auth checks,
so two waiters ordering at once still share one account.
"""
import re
from datetime import datetime, timedelta, timezone
from fastapi import HTTPException
from pydantic import TypeAdapter, ValidationError
from sqlalchemy import select
from sqlalchemy.orm import joinedload, load_only
from app.models import Table, Order, User
from app.models.order import OrderStatus
from app.models.user import UserRole
from app.core.transactions import lock_rows
from app.core.audit import log_audit_event

CLAIM_SECONDS = 120
_resource_id = TypeAdapter(int)
_ITEM_CHANGE = re.compile(r'/orders/[^/]+/items/[^/]+/(?:quantity|delta|weight|size|takeaway|note)$')
_ITEM_DELETE = re.compile(r'/orders/[^/]+/items/[^/]+$')


async def waiter_name(db, waiter_id):
    owner = await db.get(User, waiter_id)
    return (owner.full_name or owner.username) if owner else 'Boshqa ofitsiant'


async def waiter_access_message(db, waiter_id):
    return f'Bu stolga kira olmaysiz. Mas’ul ofitsiant: {await waiter_name(db, waiter_id)}.'


async def owner_only_message(db, waiter_id):
    return (f'Bu amalni stolning mas’ul ofitsianti bajaradi: {await waiter_name(db, waiter_id)}. '
            'Siz taom qo‘shib, o‘zgartirib, oshxonaga yubora olasiz.')


def helper_operation(request):
    """What a waiter may do at another waiter's occupied table."""
    path = request.url.path.rstrip('/')
    if request.method in ('GET', 'HEAD'):
        return 'read'
    if request.method == 'POST' and path.endswith(('/orders/waiter-create', '/add-items', '/send-to-kitchen')):
        return 'add'
    if request.method == 'PATCH' and path.endswith('/guests'):
        return 'add'  # O7 «+ Гость» at another waiter's table
    if (request.method == 'PATCH' and _ITEM_CHANGE.search(path)) or (
            request.method == 'DELETE' and _ITEM_DELETE.search(path)):
        return 'item'
    return None


def is_helper(user, order):
    """A waiter working on an account that belongs to another waiter."""
    role = getattr(getattr(user, 'role', None), 'value', getattr(user, 'role', None))
    return role == 'waiter' and order.waiter_id is not None and order.waiter_id != user.id


async def open_accounts(db, table_ids, *, for_display=False):
    query = (select(Order, User.full_name, User.role)
        .outerjoin(User, User.id == Order.waiter_id)
        .where(Order.table_id.in_(table_ids), Order.is_paid == False,
               Order.status.notin_([OrderStatus.PAID, OrderStatus.CANCELLED]))
        .order_by(Order.id))
    if for_display:
        query = query.options(load_only(Order.id, Order.table_id, Order.waiter_id,
                                        Order.created_at, Order.total, Order.version,
                                        Order.precheck_at, Order.precheck_locked))
    rows = (await db.execute(query)).all()
    result = {identity: [] for identity in table_ids}
    for row in rows:
        result[row[0].table_id].append(row)
    return result


def owner_id(table, accounts, now=None):
    now = now or datetime.now(timezone.utc)
    if accounts:
        if table.assigned_order_id in {row[0].id for row in accounts}:
            return table.assigned_waiter_id
        owners = {row[0].waiter_id for row in accounts if row[2] == UserRole.WAITER}
        return next(iter(owners)) if len(owners) == 1 else None
    if table.assigned_order_id is None and table.assignment_expires_at:
        expires = table.assignment_expires_at
        if expires.tzinfo is None:
            expires = expires.replace(tzinfo=timezone.utc)
        if expires > now:
            return table.assigned_waiter_id
    return None


async def assignment_audit(db, table, user, before, after):
    event = await log_audit_event(db, table.restaurant_id, 'table_waiter_assigned', user=user,
        entity_type='table', entity_id=table.id,
        details={'before_waiter_id': before, 'after_waiter_id': after})
    if event is None:
        raise HTTPException(500, 'Ofitsiant biriktirish tarixi saqlanmadi')


async def assign_table(db, table_id, user, *, waiter_id=None, admin=False, release=False, helper=False):
    """Claim, keep or hand over a table.

    `helper` decides whether a waiter may work at another waiter's open account
    without taking it over: a bool, or an async callable given the owner's id
    (it may raise its own refusal).
    """
    from app.core.database import serialized_sqlite_writer
    if serialized_sqlite_writer(db):
        # BEGIN IMMEDIATE already excludes every other SQLite writer, including
        # other processes. Reuse the authenticated table read and inspect its
        # complete account set once; retain the financial-integrity check.
        table = await db.get(Table, table_id)
        if table is None:
            raise HTTPException(404, 'Stol topilmadi')
        accounts = (await open_accounts(db, [table_id]))[table_id]
        await lock_rows(db, Order, [row[0].id for row in accounts])
    else:
        # PostgreSQL and sessions without the original SQLite lock must recheck
        # membership after acquiring row locks. The table key comes first, so a
        # parallel action on this table cannot change the accounts in between.
        from app.core.transactions import lock_table_keys
        await lock_table_keys(db, [table_id])
        initial = (await open_accounts(db, [table_id]))[table_id]
        await lock_rows(db, Order, [row[0].id for row in initial])
        await lock_rows(db, Table, [table_id])
        table = await db.scalar(select(Table).where(Table.id == table_id).execution_options(populate_existing=True))
        if table is None:
            raise HTTPException(404, 'Stol topilmadi')
        accounts = (await open_accounts(db, [table_id]))[table_id]
        if [row[0].id for row in initial] != [row[0].id for row in accounts]:
            raise HTTPException(409, 'Stol hisobi o‘zgardi. Ro‘yxatni yangilab qayta kiring')
    if not admin and not accounts and (not table.is_active or table.status.value == 'maintenance'):
        raise HTTPException(409, 'Bu stol hozir buyurtma olish uchun ochiq emas')
    if serialized_sqlite_writer(db):
        # Reuse only inside this same BEGIN IMMEDIATE transaction. It excludes
        # other writers; no data is cached across requests/commit/rollback.
        db.info.setdefault('_validated_table_accounts', {})[table_id] = (
            db.sync_session.get_transaction(), [row[0].id for row in accounts])
    previous = owner_id(table, accounts)
    if not admin and previous not in (None, user.id):
        if not accounts:
            # Another waiter's empty-table claim does not close the table:
            # whoever orders first serves it, and later orders join that account.
            return table, False
        if await helper(previous) if callable(helper) else helper:
            # The account keeps its waiter; this waiter only works on it.
            return table, False
        raise HTTPException(409, await waiter_access_message(db, previous))
    if release and accounts:
        # Navigating away never releases an account that already has an order.
        return table, False
    target = waiter_id if admin else (None if release else user.id)
    if target is not None:
        if (serialized_sqlite_writer(db) and target == user.id and user.role == UserRole.WAITER
                and user.restaurant_id == table.restaurant_id
                and getattr(user, 'is_active', False) and getattr(user, 'is_approved', False)):
            waiter = user
        else:
            waiter = await db.scalar(select(User).where(User.id == target,
                User.restaurant_id == table.restaurant_id, User.role == UserRole.WAITER,
                User.is_active == True, User.is_approved == True))
        if waiter is None:
            raise HTTPException(422, 'Shu restoranga tegishli faol, tasdiqlangan ofitsiantni tanlang')
    elif not admin and previous is None:
        return table, False
    table.assigned_waiter_id = target
    table.assigned_order_id = accounts[0][0].id if accounts else None
    table.assignment_expires_at = (datetime.now(timezone.utc) + timedelta(seconds=CLAIM_SECONDS)
                                     if target is not None and not accounts else None)
    order_changed = False
    for order, _, _ in accounts:
        if (admin or previous != target) and order.waiter_id != target:
            order.waiter_id = target
            order_changed = True
    changed = previous != target or order_changed
    if changed:
        await assignment_audit(db, table, user, previous, target)
    await db.flush()
    return table, changed


async def enforce_waiter_access(request, db, user):
    if user.role != UserRole.WAITER:
        return
    # These endpoints implement claim/release themselves in one transaction.
    if request.url.path.endswith(('/claim', '/release-claim', '/assignment', '/open')):
        return
    table_id = request.path_params.get('table_id', request.path_params.get('from_table_id'))
    order_id = request.path_params.get('order_id')
    order = None
    if order_id is not None:
        try:
            order_id = _resource_id.validate_python(order_id)
        except ValidationError:
            return
        from app.core.database import serialized_sqlite_writer
        if serialized_sqlite_writer(db) and request.url.path.rstrip('/').endswith('/send-to-kitchen'):
            from app.services.order_repository import OrderRepository
            order = await OrderRepository(db).get_full(order_id)
            # Keep this graph alive for the kitchen handler in this same writer transaction.
            db.info['kitchen_access_order'] = order
        else:
            order = await db.scalar(select(Order).options(joinedload(Order.table)).where(Order.id == order_id))
        table_id = order.table_id if order else None
        if order and order.historical_waiter_id is not None:
            raise HTTPException(409, 'Bu tarixiy hisob boshqa xodimga tegishli')
        if order and not table_id and order.waiter_id not in (None, user.id):
            raise HTTPException(409, 'Buyurtma boshqa ofitsiantga biriktirilgan')
    if request.url.path.rstrip('/').endswith('/orders/waiter-create'):
        body = await request.json()
        table_id = body.get('table_id') if isinstance(body, dict) else None
    if table_id is None:
        return
    try:
        table_id = _resource_id.validate_python(table_id)
    except ValidationError:
        return
    table = await db.get(Table, table_id)
    if table is None:
        return  # Existing handlers return the tenant-safe 404.
    if (order is not None and table.assigned_order_id == order.id
            and table.assigned_waiter_id == user.id and order.waiter_id == user.id):
        # Already-bound accounts need no repeat assignment queries/audit writes.
        # Writer serialization remains held through the endpoint's own locks.
        return
    operation = helper_operation(request)

    async def helper_allowed(owner):
        # Runs only when another waiter holds this table's open account.
        if operation in ('read', 'add', 'item'):
            return True
        raise HTTPException(409, await owner_only_message(db, owner))

    if db.info.get('write_request') and (order is not None or request.url.path.rstrip('/').endswith('/orders/waiter-create')):
        await assign_table(db, table_id, user, helper=helper_allowed)
    else:
        accounts = (await open_accounts(db, [table_id]))[table_id]
        assigned = owner_id(table, accounts)
        if assigned not in (None, user.id) and accounts and not await helper_allowed(assigned):
            raise HTTPException(409, await waiter_access_message(db, assigned))
    destination = request.path_params.get('to_table_id')
    if destination is not None:
        try:
            destination = _resource_id.validate_python(destination)
        except ValidationError:
            return
        target = await db.scalar(select(Table).where(Table.id == destination))
        if target:
            target_accounts = (await open_accounts(db, [target.id]))[target.id]
            # Only another waiter's open account is closed; an empty claimed table is not.
            if target_accounts and owner_id(target, target_accounts) not in (None, user.id):
                raise HTTPException(409, 'Tanlangan stol boshqa ofitsiantga biriktirilgan')
