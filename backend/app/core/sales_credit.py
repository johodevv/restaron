"""Waiter sales credit: every waiter is credited for the dishes they added.

Dishes added by guests (QR menu), the cashier, the admin, or before authors
were recorded belong to the account's waiter. Order-level amounts (the total
with its service fee and discount, the delivery fee and the waiter share) are
split in proportion to the dish amounts, rounded to the tiyin, so the parts
always add up to the order's own amount.
"""
from collections import defaultdict
from decimal import Decimal, ROUND_HALF_UP

from sqlalchemy import select

from app.models import Order, OrderItem
from app.models.user import StaffHistory, User, UserRole

CENT = Decimal('0.01')


def _decimal(value):
    return Decimal(str(value or 0))


def order_owner(order):
    return order.historical_waiter_id or order.waiter_id


async def waiter_names(db, restaurant_id):
    """Every waiter who can hold sales credit, including deleted accounts."""
    rows = (await db.execute(select(User.id, User.full_name, User.username).where(
        User.restaurant_id == restaurant_id, User.role == UserRole.WAITER))).all()
    names = {row.id: row.full_name or row.username for row in rows}
    retired = (await db.execute(select(StaffHistory.id, StaffHistory.full_name).where(
        StaffHistory.restaurant_id == restaurant_id, StaffHistory.role == UserRole.WAITER))).all()
    for row in retired:
        names.setdefault(row.id, row.full_name)
    return names


def split(amount, weights, owner):
    """Split `amount` by the positive weights; the rounding remainder goes to the largest part."""
    amount = _decimal(amount)
    parts = {key: weight for key, weight in weights.items() if weight > 0}
    base = sum(parts.values())
    if not base:
        return {owner: amount}
    shares = {key: (amount * weight / base).quantize(CENT, ROUND_HALF_UP) for key, weight in parts.items()}
    largest = max(parts, key=lambda key: (parts[key], key == owner))
    shares[largest] += amount - sum(shares.values())
    return shares


def credit_order(owner, lines, waiters, **amounts):
    """Each credited waiter's part of the named order amounts.

    `lines` are (added_by_user_id, total_price) pairs; `waiters` holds the ids of
    accounts that earn credit. Keys of the result are waiter ids (None when an
    order has no waiter at all).
    """
    weights = defaultdict(Decimal)
    for author, amount in lines:
        weights[author if author in waiters else owner] += _decimal(amount)
    result = defaultdict(dict)
    for name, amount in amounts.items():
        for waiter, part in split(amount, weights, owner).items():
            result[waiter][name] = part
    return dict(result)


async def waiter_sales(db, filters, waiters):
    """Credited orders and amounts per waiter for the orders matching `filters`."""
    orders = (await db.execute(select(Order.id, Order.waiter_id, Order.historical_waiter_id, Order.total,
        Order.service_fee_amount, Order.delivery_fee_mode, Order.waiter_share_amount).where(*filters))).all()
    lines = defaultdict(list)
    for row in (await db.execute(select(OrderItem.order_id, OrderItem.added_by_user_id, OrderItem.total_price)
            .join(Order, Order.id == OrderItem.order_id).where(*filters))).all():
        lines[row.order_id].append((row.added_by_user_id, row.total_price))
    totals = defaultdict(lambda: defaultdict(Decimal))
    for order in orders:
        delivery = order.delivery_fee_mode is not None
        parts = credit_order(order_owner(order), lines[order.id], waiters, sales=order.total,
            service_fee=0 if delivery else order.service_fee_amount,
            delivery_fee=order.service_fee_amount if delivery else 0,
            share=order.waiter_share_amount)
        for waiter, amounts in parts.items():
            if waiter is None:
                continue
            entry = totals[waiter]
            entry['orders'] += 1
            for name, value in amounts.items():
                entry[name] += value
    return totals
