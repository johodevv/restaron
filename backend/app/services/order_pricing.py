"""Order pricing rules and recalculation using the caller's session."""
from typing import List, Optional

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.money import decimal, money, money_sum, percent
from app.core.order_fees import order_fee_amount
from app.models.menu import MenuItem
from app.models.order import Order, OrderItem
from app.services.order_repository import loaded_attribute

DEFAULT_SERVICE_FEE = 12.0


def order_fee_percent(order: Order, fallback: Optional[float] = None) -> float:
    """Buyurtmaning xizmat haqi foizi.

    MUHIM: 0% ham HAQIQIY qiymat. Ilgari `order.service_fee_percent or 12`
    deb yozilgandi va kassir "xizmat haqi olinmasin" deb 0% qo'yganda
    u jimgina 12% ga aylanib ketardi — mijozdan ortiqcha pul olinardi.
    """
    if order.order_type == "takeaway" and not order.is_paid:
        return 0.0
    v = loaded_attribute(order, "service_fee_percent")
    if v is None:
        v = fallback if fallback is not None else DEFAULT_SERVICE_FEE
    return float(v)


def line_total(menu_item: MenuItem, quantity: int | float, weight: Optional[float],
               manual_price: Optional[float] = None, unit_price: Optional[float] = None) -> float:
    """Bitta qator summasi.

    Tortiladigan taom (baliq, go'sht) uchun ikki yo'l bor:

    1. Ofitsiant SUMMANI o'zi yozadi (`manual_price`) — asosiy yo'l.
       Tarozi pulni ko'rsatadi, ofitsiant shuni kiritadi va summa
       boshqa hech qayerda qayta hisoblanmaydi.
    2. Og'irlik (kg) kiritiladi — summa 1 kg narxiga ko'paytiriladi.

    Ikkisi ham bo'lmasa 0 qaytariladi: narxni taxmin qilib yozib qo'yish
    mijoz bilan nizoga olib keladi.
    """
    if manual_price is not None and manual_price >= 0:
        return money(manual_price)

    price = menu_item.price if unit_price is None else unit_price
    price = price or 0.0
    if getattr(menu_item, "is_weighted", False):
        if not weight or weight <= 0:
            return 0.0
        return money(decimal(price) * decimal(weight) * decimal(quantity))
    return money(decimal(price) * decimal(quantity))


def item_is_priced(it: OrderItem) -> bool:
    """Tortiladigan taomning narxi aniqmi (summa yoki og'irlik kiritilganmi)."""
    if it.manual_price is not None and it.manual_price >= 0:
        return True
    return bool(it.weight and it.weight > 0)


def missing_weight_items(order: Order) -> List[str]:
    """Narxi hali aniqlanmagan tortiladigan taomlar ro'yxati.

    Ofitsiant summani yozgan bo'lsa (manual_price) — taom tayyor,
    og'irlik kiritilishi SHART EMAS.
    """
    names = []
    for it in order.items:
        mi = it.menu_item
        if mi and getattr(mi, "is_weighted", False) and not item_is_priced(it):
            names.append(mi.name)
    return names


class OrderPricingService:
    def __init__(self, db: AsyncSession):
        self.db = db

    async def recalculate(self, order: Order) -> None:
        """Buyurtma summalarini qatorlardan qayta hisoblash (xotiradagi items tekshiriladi)"""
        from sqlalchemy import inspect as sa_inspect
        insp = sa_inspect(order)
        if insp and "items" in insp.dict and order.items is not None:
            items = list(order.items)
        else:
            res = await self.db.execute(select(OrderItem).where(OrderItem.order_id == order.id))
            items = res.scalars().all()
        subtotal = sum((i.total_price or 0.0) for i in items)
        fee_pct = order_fee_percent(order)
        order.subtotal = money(subtotal)
        order.service_fee_amount = order_fee_amount(order, order.subtotal, fee_pct, items=items)
        gross = money_sum([order.subtotal, order.service_fee_amount])
        if not order.is_paid:
            # O12: foizli chegirma taomlar bilan birga o'zgaradi; qo'lda yozilgan summa hisobdan oshmaydi.
            pct = getattr(order, "discount_percent", None)
            if pct:
                order.discount = min(percent(order.subtotal, pct), gross)
            elif (order.discount or 0) > gross:
                order.discount = gross
        order.total = money_sum([gross, -(order.discount or 0)])
        if order.waiter_share_percent and order.waiter_share_percent > 0:
            order.waiter_share_amount = round(order.subtotal * (order.waiter_share_percent / 100.0), 2)
