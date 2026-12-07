"""Request-scoped orders operations. HTTP dependencies are resolved by the router."""
from datetime import datetime, timezone
from app.core.portions import portion
from fastapi import HTTPException
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func
from typing import List
from app.services.kitchen_dispatch import KitchenDispatchService
from app.core.database import release_committed_writer
from app.core.transactions import lock_rows
from app.core.kitchen_permissions import kitchen_sent_quantity
from app.models.order import Order, OrderStatus
from app.models.user import User
from app.models.restaurant import RestaurantSettings
from app.models.receipt import ReceiptArchive
from app.core.receipt_styles import layout_settings
from app.core.printer_service import format_kitchen_ticket, printer_options
from app.core.printer_queue import enqueue_print_job, wake_printer_worker
from app.websockets.manager import manager
from app.core.idempotency import IdempotencyHandler
from app.services.orders_support import (
    build_order_response,
    load_order_full,
)


class OrderKitchenService:
    def __init__(self, db: AsyncSession):
        self.db = db

    async def send_to_kitchen(
        self,
        order_id: int,
        reprint: bool = False,
        current_user: User = None,
        idempotency: IdempotencyHandler = None,
        pos: bool = False,
    ):
        db = self.db
        return await self._send_to_kitchen(order_id, reprint, current_user, idempotency, pos=pos)

    async def _send_to_kitchen(
        self,
        order_id,
        reprint,
        current_user,
        idempotency,
        *,
        finalize = True,
        pos = False,
    ):
        """
        Ofitsiant 'На кухню' tugmasini bosadi:
        1. FAQAT yangi qo'shilgan taomlarni (quantity - sent_quantity) yuboradi
        2. Xprinter uchun oshxona begunogi matnini formatlaydi (Rasm 1 dagidek)
        3. ReceiptArchive ga 'kitchen' sifatida saqlaydi
        4. Oshpaz KDS ekraniga WebSocket xabar beradi
        """
        db = self.db
        cached = await idempotency.get_cached_response(current_user.id)
        if cached is not None:
            return cached

        # 0. SQLite'da ikkita bir vaqtdagi so'rov race condition bo'lmasligi uchun qatorni qulflaymiz:
        await lock_rows(db, Order, [order_id])

        order = await load_order_full(db, order_id)
        if not order:
            raise HTTPException(status_code=404, detail="Buyurtma topilmadi")

        if order.status == OrderStatus.CANCELLED or (order.is_paid and not reprint):
            raise HTTPException(409, "Yopilgan buyurtmani oshxonaga yuborib bo'lmaydi")
        if order.is_paid and reprint and current_user.role not in ('admin', 'cashier', 'developer'):
            raise HTTPException(403, "Yopilgan hisobni faqat kassir qayta chiqarishi mumkin")

        # A waiter helping at another waiter's table sends only the lines they added;
        # the table's own waiter decides when the rest of the account goes.
        from app.core.table_assignment import is_helper
        helper = is_helper(current_user, order)
        if helper and reprint:
            raise HTTPException(409, "Begunokni qayta chiqarishni stolning mas’ul ofitsianti bajaradi")

        # Oshxonaga faqat YANGI qo'shilganlar chiqadi.
        pending: List[tuple] = []   # (OrderItem, shu begunokda chiqadigan yangi soni)
        for it in order.items:
            if helper and it.added_by_user_id != current_user.id:
                continue
            qty = it.quantity or 0
            already = kitchen_sent_quantity(it)
            delta = portion(qty - already)
            if delta > 0:
                pending.append((it, delta))

        if not pending and not reprint:
            # Yangi taom yo'q. Bu yerda hech narsa chop etilmaydi — ofitsiant
            # xohlasa "qayta chiqarish" bilan butun begunokni takrorlaydi.
            response = {
                "success": True,
                "order_id": order.id,
                "items_count": 0,
                "nothing_new": True,
                "message": "Yangi taom yo'q — barchasi oshxonaga allaqachon yuborilgan.",
                "tickets": [],
                "raw_text": "",
            }
            await idempotency.save_response(current_user.id, response)
            return response

        if reprint:
            from app.models.print_job import PrintJob
            outstanding = await db.scalar(select(func.count(PrintJob.id)).where(
                PrintJob.order_id == order_id, PrintJob.ticket_type.in_(['kitchen', 'bar']),
                PrintJob.status.in_(['pending', 'printing', 'uncertain', 'paused'])))
            if outstanding:
                raise HTTPException(409, "Chek hali navbatda yoki natijasi noaniq. Printer holatini tekshiring")

        if reprint:
            if pending:
                raise HTTPException(409, "Avval yangi taomlarni oshxonaga yuboring")
            target_items = [(it, it.quantity or 0) for it in order.items if (it.quantity or 0) > 0]
        else:
            target_items = pending

        now_utc = datetime.now(timezone.utc)
        for it, _delta in pending:
            it.is_prepared = False
            it.prepared_at = None
            it.sent_to_kitchen = True
            it.sent_to_kitchen_at = now_utc
            it.sent_quantity = max(it.sent_quantity or 0, it.quantity or 0)

        if pending and order.status in (OrderStatus.PENDING, OrderStatus.CONFIRMED, OrderStatus.READY, OrderStatus.SERVED):
            order.status = OrderStatus.PREPARING
            order.preparing_at = now_utc
            order.ready_at = None
        elif pending:
            # Later kitchen rounds may only change item rows. Give the updated
            # cart a newer version so a delayed pre-send snapshot cannot replace it.
            order.version += 1

        table_num = order.table.number if order.table else "—"
        room_name = order.table.room if order.table else ""
        waiter_display = current_user.full_name or current_user.username

        set_res = await db.execute(select(RestaurantSettings).where(RestaurantSettings.restaurant_id == order.restaurant_id))
        settings = set_res.scalar_one_or_none()
        paper_width = settings.printer_paper_width if settings else 80

        dispatch_service = KitchenDispatchService(db, settings)
        routes = dispatch_service.routes
        popts = printer_options(settings)
        fsize = popts["font_size"]
        auto_print = getattr(settings, "auto_print_kitchen", True)
        if not auto_print and not getattr(settings, 'enable_chef_kds', False):
            raise HTTPException(400, "Oshxona printeri yoki KDS ekranini yoqing")

        station_items_by_route = await dispatch_service.group_items(order, target_items, reprint=reprint)
        # AliPos «Гость N» on the ticket: only with 2+ guests and while the setting is on.
        if not (getattr(settings, "kitchen_ticket_show_guests", True) and (order.guest_count or 1) > 1):
            for station_items in station_items_by_route.values():
                for station_item in station_items:
                    station_item['guest'] = None

        prepared_tickets = []
        combined_texts = []
        kitchen_layout = layout_settings(settings, 'kitchen')

        for (station_key, station_title, station_printer), station_items in station_items_by_route.items():
            prefix = routes[station_key][0]

            ticket_text = format_kitchen_ticket(
                layout=kitchen_layout,
                order_number=order.order_number,
                order_type=order.order_type,
                hall_name=None if order.table else order.hall_name,
                room_name=room_name,
                table_number=order.table.number if order.table else None,
                waiter_name=waiter_display,
                items=station_items,
                kitchen_note=order.kitchen_note,
                order_time=datetime.now(timezone.utc),
                paper_width=paper_width,
                font_size=fsize,
                char_spacing=popts["char_spacing"],
                is_reprint=bool(reprint),
            )
            combined_texts.append(ticket_text)

            archive = ReceiptArchive(
                restaurant_id=order.restaurant_id,
                order_id=order.id,
                receipt_number=f"{prefix}-{order.order_number}",
                receipt_type="kitchen",
                hall_name=order.hall_name or room_name,
                table_name=f"N# {table_num} ({station_title})",
                waiter_name=waiter_display,
                subtotal=order.subtotal or 0.0,
                service_fee_percent=0.0,
                service_fee_amount=0.0,
                total_amount=order.subtotal or 0.0,
                payment_method="kitchen",
                items_json=station_items,
                notes=order.kitchen_note,
                raw_text=ticket_text,
                print_document=getattr(ticket_text, 'print_document', None),
            )
            db.add(archive)

            prepared_tickets.append({
                "archive": archive,
                "station": station_key,
                "station_title": station_title,
                "printer_name": station_printer,
                "items": station_items,
                "ticket_text": ticket_text,
            })

        # Assign archive IDs before inserting jobs. Each job writes its full
        # receipt document once, with the archive link already present.
        await db.flush()
        generated_tickets = []
        ticket_jobs = []
        for item_data in prepared_tickets:
            st_key = item_data["station"]
            st_title = item_data["station_title"]
            st_printer = item_data["printer_name"]
            st_items = item_data["items"]
            ticket_text = item_data["ticket_text"]

            job = None
            print_error = None

            if st_printer:
                t_type = "bar" if st_key == "bar" else "kitchen"
                job = await enqueue_print_job(
                    db,
                    restaurant_id=order.restaurant_id,
                    order_id=order.id,
                    ticket_type=t_type,
                    printer_name=st_printer,
                    raw_text=ticket_text,
                    options={**popts, 'station': st_key, 'station_title': st_title,
                             'is_reprint': bool(reprint), 'archive_id': item_data['archive'].id},
                    flush=False,
                )
            else:
                print_error = None  # Explicit KDS-only delivery mode.

            generated_tickets.append({
                "station": st_key,
                "station_title": st_title,
                "printer_name": st_printer,
                "items": st_items,
                "raw_text": ticket_text,
                "print_document": getattr(ticket_text, 'print_document', None),
                "job_id": None,
                "status": "queued" if job else "display",
                "printed": False,
                "queued": True if job is not None else False,
                "print_error": print_error,
            })
            ticket_jobs.append(job)

        # Persist every station snapshot and job together. IDs are available before
        # the replay response is saved; the caller still owns the atomic commit.
        await db.flush()
        for ticket, job, prepared in zip(generated_tickets, ticket_jobs, prepared_tickets):
            ticket['job_id'] = job.id if job is not None else None
            prepared['archive'].kitchen_dispatch = {
                'station': ticket['station'], 'title': ticket['station_title'],
                'printer': ticket['printer_name'], 'job_id': ticket['job_id'], 'options': popts,
            }

        print_document = None
        documents = [t['print_document'] for t in generated_tickets if t.get('print_document')]
        if documents:
            print_document = {**documents[0], 'blocks': [b for doc in documents for b in doc['blocks']]}
        main_raw_text = "\n------------------------------------------\n".join(combined_texts)
        # This is a note for this kitchen round, not for every later addition.
        # Its exact text is already durable in every archive/job above. Clear it
        # in the same transaction, so a failed enqueue/commit retains the note.
        if pending and generated_tickets and not reprint:
            order.kitchen_note = None
            await db.flush()
        if pos:
            res = {
                "success": True, "nothing_new": False, "order_id": order.id,
                "order": build_order_response(order).model_dump(mode='json'),
                "tickets": [{key: ticket[key] for key in ('station', 'station_title', 'job_id', 'status')}
                            for ticket in generated_tickets],
            }
        else:
            res = {
                "success": True, "order_id": order.id,
                "items_count": sum(q for _it, q in target_items), "nothing_new": False,
                "tickets": generated_tickets, "raw_text": main_raw_text, "print_document": print_document,
            }
        await idempotency.save_response(current_user.id, res)
        # Order, print jobs and replay response commit atomically.
        if finalize:
            await db.commit()
            release_committed_writer(db)
            wake_printer_worker()
            await manager.broadcast_to_roles(
                order.restaurant_id,
                ["chef", "admin", "cashier", "developer"],
                {
                    "type": "kitchen_ticket",
                    "order_id": order.id,
                    "order_number": order.order_number,
                    "table_number": table_num,
                    "hall_name": order.hall_name or room_name,
                    "waiter_name": waiter_display,
                    "tickets": generated_tickets,
                    "raw_text": main_raw_text,
                    "print_document": print_document,
                    "message": f"🔔 Yangi oshxona begunogi: Stol #{table_num}",
                }
            )

        return res
