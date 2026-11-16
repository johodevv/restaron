"""Kitchen dispatch planning and cancellation within the caller's transaction."""
from typing import Optional

from fastapi import HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.kitchen_history import restore_legacy_routes
from app.core.kitchen_permissions import kitchen_sent_quantity
from app.core.kitchen_stations import kitchen_route
from app.core.printer_queue import enqueue_print_job
from app.core.printer_service import format_kitchen_ticket, printer_options
from app.core.receipt_styles import layout_settings
from app.models.order import Order, OrderItem
from app.models.restaurant import RestaurantSettings


def resolve_kitchen_station(value):
    station = kitchen_route(value)
    if not station:
        raise HTTPException(400, 'Taomning oshxona stansiyasi aniqlanmadi. Menyuda stansiyani tanlang')
    return station


class KitchenDispatchService:
    def __init__(self, db: AsyncSession, settings: Optional[RestaurantSettings]):
        self.db = db
        self.settings = settings
        cashier = (getattr(settings, 'printer_customer_name', '') or '').strip()
        self.routes = {
            'hot_kitchen': ('KITCHEN1', (getattr(settings, 'kitchen1_title', '') or '').strip() or '1-Oshxona (Qozon taomlari)',
                            (getattr(settings, 'printer_kitchen1_name', '') or '').strip()),
            'cold_kitchen': ('KITCHEN2', (getattr(settings, 'kitchen2_title', '') or '').strip() or '2-Oshxona (Baliq / Somsa)',
                             (getattr(settings, 'printer_kitchen2_name', '') or '').strip()),
            'bar': ('BAR', (getattr(settings, 'bar_title', '') or '').strip() or 'BAR (Ichimliklar)',
                    (getattr(settings, 'printer_bar_name', '') or '').strip() or cashier),
            'kassa': ('KASSA', 'KASSA (Mijozga berish)', cashier),
        }


    @staticmethod
    def dispatch_batches(item, quantity, *, consume=False):
        """Return most recent outstanding portions first, including both destinations of a dual ticket."""
        remaining = quantity
        retained = list(item.kitchen_dispatches or [])
        batches = []
        while remaining and retained:
            batch = retained.pop()
            take = min(remaining, batch['quantity'])
            batches.append((take, batch['targets']))
            remaining -= take
            if take < batch['quantity']:
                retained.append({**batch, 'quantity': batch['quantity'] - take})
        if remaining:
            raise HTTPException(409, 'Eski chekda taomning asl printeri qayd etilmagan. Oshxona va chek arxivini tekshiring')
        if consume:
            item.kitchen_dispatches = retained
        return batches


    async def group_items(self, order: Order, target_items, *, reprint: bool):
        db = self.db
        routes = self.routes
        auto_print = getattr(self.settings, "auto_print_kitchen", True)
        station_items_by_route = {}
        for it, send_qty in target_items:
            if reprint:
                await restore_legacy_routes(db, order, it, send_qty)
                batches = self.dispatch_batches(it, send_qty)
            else:
                station = resolve_kitchen_station(getattr(it.menu_item, 'kitchen_station', None))
                keys = ('hot_kitchen', 'cold_kitchen') if station == 'all' else (station,)
                targets = []
                for key in keys:
                    _, title, printer = routes[key]
                    if auto_print and not printer:
                        raise HTTPException(400, "Printer sozlanmagan: " + title)
                    targets.append({'station': key, 'title': title, 'printer': printer if auto_print else ''})
                history = list(it.kitchen_dispatches or [])
                if history and history[-1]['targets'] == targets:
                    history[-1] = {**history[-1], 'quantity': history[-1]['quantity'] + send_qty}
                else:
                    history.append({'quantity': send_qty, 'targets': targets})
                it.kitchen_dispatches = history
                batches = [(send_qty, targets)]

            quantities = {}
            for quantity, targets in batches:
                for target in targets:
                    route = (target['station'], target['title'], target['printer'])
                    quantities[route] = quantities.get(route, 0) + quantity
            for route, quantity in quantities.items():
                station_items_by_route.setdefault(route, []).append({
                    'name': it.name_snapshot or getattr(it.menu_item, 'name', 'Таом'),
                    'quantity': quantity, 'note': it.special_note, 'size': it.portion_size,
                    'weight': it.weight, 'manual_price': it.manual_price,
                    'unit': getattr(it.menu_item, 'unit', None) or 'kg',
                    'is_weighted': bool(getattr(it.menu_item, 'is_weighted', False)),
                })

        return station_items_by_route

    async def send_cancellation(
        self,
        order: Order,
        order_item: OrderItem,
        cancelled_qty: int,
        waiter_name: str,
    ):
        routes = self.routes
        db, settings = self.db, self.settings
        totals = {}
        if cancelled_qty > sum(batch['quantity'] for batch in (order_item.kitchen_dispatches or [])):
            await restore_legacy_routes(db, order, order_item, kitchen_sent_quantity(order_item))
        for quantity, targets in self.dispatch_batches(order_item, cancelled_qty, consume=True):
            for target in targets:
                if target['printer']:
                    if not routes[target['station']][2]:
                        raise HTTPException(400, "Bekor qilish chekini yuborish uchun oshxona printerini sozlang")
                    key = (target['station'], target['title'], target['printer'])
                    totals[key] = totals.get(key, 0) + quantity
        dish_name = order_item.name_snapshot or getattr(order_item.menu_item, 'name', 'Taom')
        layout = layout_settings(settings, 'kitchen')
        options = printer_options(settings)
        for (station, title, printer), quantity in totals.items():
            text = format_kitchen_ticket(
                hall_name=None if order.table else order.hall_name,
                room_name=order.table.room if order.table else None,
                table_number=order.table.number if order.table else None,
                waiter_name=waiter_name, items=[{'name': dish_name, 'quantity': -quantity}],
                notice='БЕКОР ҚИЛИНДИ (ОТМЕНА)', order_number=order.order_number, order_type=order.order_type,
                paper_width=getattr(settings, 'printer_paper_width', 80) or 80, layout=layout,
                font_size=options['font_size'], char_spacing=options['char_spacing'])
            await enqueue_print_job(db, restaurant_id=order.restaurant_id, order_id=order.id,
                ticket_type='cancel', printer_name=printer, raw_text=text,
                options={**options, 'station': station, 'station_title': title})
