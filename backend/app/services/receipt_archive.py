"""Request-scoped receipts operations. HTTP dependencies are resolved by the router."""
import asyncio
from datetime import date, datetime, timezone
from fastapi import HTTPException
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, or_, String, cast
from app.core.timeutil import uz_day_bounds_utc, to_uz
from typing import Optional
from app.core.idempotency import IdempotencyHandler
from app.core.kitchen_history import archive_source
from app.models.receipt import ReceiptArchive
from app.models.audit_log import AuditLog
from app.models.order import Order, OrderStatus
from app.models.restaurant import Restaurant, RestaurantSettings
from app.models.user import User
from app.core.printer_service import printer_options, receipt_title
from app.core.printer_queue import enqueue_print_job, wake_printer_worker, get_printer_key
from app.services.receipts_support import (
    _queue_kitchen_reprint,
)


class ReceiptArchiveService:
    def __init__(self, db: AsyncSession):
        self.db = db

    async def list_receipts(
        self,
        restaurant_id: int,
        receipt_type: Optional[str] = None,
        payment_method: Optional[str] = None,
        search: Optional[str] = None,
        start_date: Optional[datetime] = None,
        end_date: Optional[datetime] = None,
        from_day: Optional[date] = None,
        to_day: Optional[date] = None,
        limit: int = 50,
        offset: int = 0,
        current_user: User = None,
        from_at: Optional[str] = None,
        to_at: Optional[str] = None,
    ):
        """Arxivdagi cheklarni qidirish va filtrlash"""
        db = self.db
        query = select(ReceiptArchive).where(ReceiptArchive.restaurant_id == restaurant_id)
        if from_at is not None or to_at is not None:
            from app.services.reporting_periods import report_period
            start, end = report_period(from_at=from_at, to_at=to_at)
            query = query.where(ReceiptArchive.created_at >= start, ReceiptArchive.created_at < end)

        if from_day and to_day and from_day > to_day:
            raise HTTPException(422, 'Boshlanish sanasi tugash sanasidan katta bo‘lmasin')
        if from_day:
            query = query.where(ReceiptArchive.created_at >= uz_day_bounds_utc(from_day)[0])
        if to_day:
            query = query.where(ReceiptArchive.created_at < uz_day_bounds_utc(to_day)[1])

        if receipt_type:
            query = query.where(ReceiptArchive.receipt_type == receipt_type)

        if payment_method:
            query = query.where(ReceiptArchive.payment_method == payment_method)

        if start_date:
            query = query.where(ReceiptArchive.created_at >= start_date)

        if end_date:
            query = query.where(ReceiptArchive.created_at <= end_date)

        if search:
            s_fmt = f"%{search.strip()}%"
            import re
            from sqlalchemy import and_, func
            location = []
            match = re.fullmatch(r"(.+?)\s+#?(\d+)", search.strip())
            if match:
                zone, number = match.groups()
                normalized = func.replace(func.replace(ReceiptArchive.table_name, 'N#', ''), '#', '')
                location.append(or_(normalized.ilike(f"{zone} {number}"),
                    and_(ReceiptArchive.hall_name.ilike(zone), or_(func.trim(normalized) == number,
                    func.trim(normalized).like(f"{number} (%")))))
            query = query.where(
                or_(*location,
                    ReceiptArchive.receipt_number.ilike(s_fmt),
                    *([] if location else [ReceiptArchive.table_name.ilike(s_fmt)]),
                    ReceiptArchive.waiter_name.ilike(s_fmt),
                    ReceiptArchive.hall_name.ilike(s_fmt),
                )
            )

        query = query.order_by(ReceiptArchive.created_at.desc(), ReceiptArchive.id.desc()).offset(offset).limit(limit)
        result = await db.execute(query)
        receipts = result.scalars().all()
        return receipts

    async def get_receipt(self, receipt_id: int, current_user: User=None):
        db = self.db
        result = await db.execute(select(ReceiptArchive).where(ReceiptArchive.id == receipt_id))
        r = result.scalar_one_or_none()
        if not r:
            raise HTTPException(status_code=404, detail="Chek topilmadi")
        return r

    async def reprint_receipt(
        self,
        receipt_id: int,
        paper_width: Optional[int] = None,
        current_user: User = None,
    ):
        """Xprinter uchun chek matnini qayta yuklab berish"""
        db = self.db
        result = await db.execute(select(ReceiptArchive).where(ReceiptArchive.id == receipt_id))
        r = result.scalar_one_or_none()
        if not r:
            raise HTTPException(status_code=404, detail="Chek topilmadi")

        return {
            "receipt_id": r.id,
            "receipt_number": r.receipt_number,
            "receipt_type": r.receipt_type,
            "raw_text": r.raw_text,
            "print_document": r.print_document,
            "items": r.items_json,
            "total": r.total_amount,
            "created_at": r.created_at,
        }

    async def print_checkout_receipt(self, order_id, receipt_id, current_user, idempotency):
        """Print only the final receipt belonging to this operator's checkout."""
        db = self.db
        cached = await idempotency.get_cached_response(current_user.id)
        if cached is not None:
            return cached
        checkout_by_operator = select(AuditLog.id).where(
            AuditLog.restaurant_id == Order.restaurant_id,
            AuditLog.user_id == current_user.id,
            AuditLog.action == 'order_checkout',
            AuditLog.entity_type == 'order',
            AuditLog.entity_id == cast(Order.id, String),
        ).correlate(Order).exists()
        archive = await db.scalar(select(ReceiptArchive).join(Order, Order.id == ReceiptArchive.order_id).where(
            Order.id == order_id, Order.is_paid.is_(True), Order.status == OrderStatus.PAID,
            ReceiptArchive.restaurant_id == Order.restaurant_id,
            ReceiptArchive.id == receipt_id, ReceiptArchive.receipt_type == 'final_bill',
            checkout_by_operator,
        ))
        if archive is None or not archive.raw_text:
            raise HTTPException(404, 'Ushbu to‘lovning yakuniy cheki topilmadi')
        return await self._queue_customer_receipt(archive, None, current_user, idempotency)

    async def print_receipt_usb(
        self,
        receipt_id: int,
        printer_name: Optional[str] = None,
        current_user: User = None,
        idempotency: IdempotencyHandler = None,
    ):
        db = self.db
        cached = await idempotency.get_cached_response(current_user.id)
        if cached is not None:
            return cached
        result = await db.execute(select(ReceiptArchive).where(ReceiptArchive.id == receipt_id))
        r = result.scalar_one_or_none()
        if not r or not r.raw_text:
            raise HTTPException(status_code=404, detail="Chek matni topilmadi")

        if r.receipt_type == 'kitchen':
            source = await archive_source(db, r)
            if source is None:
                raise HTTPException(409, 'Asl printer vazifasi arxivlangan. Buyurtma orqali qayta chiqaring')
            if printer_name and get_printer_key(printer_name) != get_printer_key(source.printer_name):
                raise HTTPException(409, 'Oshxona chekini boshqa printerga yo‘naltirish mumkin emas')
            response = await _queue_kitchen_reprint(db, source, current_user)
            await idempotency.save_response(current_user.id, response)
            await db.commit()
            wake_printer_worker()
            return response

        return await self._queue_customer_receipt(r, printer_name, current_user, idempotency)

    async def _queue_customer_receipt(self, r, printer_name, current_user, idempotency):
        db = self.db

        set_res = await db.execute(
            select(RestaurantSettings).where(RestaurantSettings.restaurant_id == r.restaurant_id)
        )
        settings = set_res.scalar_one_or_none()
        popts = printer_options(settings)

        target_printer = (printer_name or (getattr(settings, "printer_customer_name", None) if settings else None) or "").strip()
        if not target_printer:
            raise HTTPException(400, 'Kassa printeri sozlanmagan. To‘lov saqlangan; chekni arxivdan chiqarish mumkin.')
        if r.print_document:
            popts['print_document'] = r.print_document

        ticket_type = 'kassa' if r.receipt_type in ('x_report', 'z_report') else 'bill'

        job = await enqueue_print_job(
            db,
            restaurant_id=r.restaurant_id,
            order_id=r.order_id,
            ticket_type=ticket_type,
            printer_name=target_printer,
            raw_text=r.raw_text,
            options=popts,
        )
        response = {
            "success": True,
            "job_id": job.id,
            "status": "queued",
            "printer": target_printer,
            "printer_name": target_printer,
            "message": f"Chek {target_printer} printeri navbatiga qo'shildi",
        }
        await idempotency.save_response(current_user.id, response)
        await db.commit()
        wake_printer_worker()
        return response

    async def get_receipt_pdf(self, receipt_id: int, current_user: User=None):
        """Kassa to'lov chekining serverda saqlangan PDF nusxasini qaytaradi"""
        db = self.db
        result = await db.execute(select(ReceiptArchive).where(ReceiptArchive.id == receipt_id))
        r = result.scalar_one_or_none()
        if not r:
            raise HTTPException(status_code=404, detail="Chek arxivi topilmadi")

        if r.print_document:
            from fastapi.responses import Response
            from io import BytesIO
            from reportlab.pdfgen import canvas
            from reportlab.lib.utils import ImageReader
            from app.core.receipt_styles import render_document
            def make_pdf():
                image = render_document(r.print_document)
                width = r.print_document.get('paper_width', 80) * 72 / 25.4
                height = image.height * 72 / 203
                output = BytesIO()
                pdf = canvas.Canvas(output, pagesize=(width, height))
                image_width = image.width * 72 / 203
                pdf.drawImage(ImageReader(image.convert('RGB')), (width - image_width) / 2, 0,
                              width=image_width, height=height)
                pdf.save()
                return output.getvalue()
            return Response(await asyncio.to_thread(make_pdf), media_type='application/pdf')

        import os
        import re
        from app.core.pdf_generator import PDF_ARCHIVE_BASE, generate_checkout_receipt_pdf_sync

        local_time = to_uz(r.created_at or datetime.now(timezone.utc))
        date_str = local_time.strftime("%Y-%m-%d")
        clean_num = re.sub(r"[^\w\-]", "", (r.receipt_number or "BILL").replace("#", ""))
        day_folder = os.path.join(PDF_ARCHIVE_BASE, date_str)

        target_file = None
        if os.path.exists(day_folder):
            for fname in os.listdir(day_folder):
                if fname == f"BILL_{clean_num}_{local_time.strftime('%H%M%S')}.pdf":
                    target_file = os.path.join(day_folder, fname)
                    break

        if not target_file or not os.path.exists(target_file):
            restaurant = await db.scalar(select(Restaurant).where(Restaurant.id == r.restaurant_id))
            settings = await db.scalar(select(RestaurantSettings).where(RestaurantSettings.restaurant_id == r.restaurant_id))
            advance = float(r.advance_amount or 0)
            pdf_payload = {
                "restaurant_name": receipt_title(settings, restaurant),
                "address": getattr(settings, 'receipt_address', None) or getattr(restaurant, 'address', None),
                "phone": getattr(settings, 'receipt_phone', None) or getattr(restaurant, 'phone', None),
                "order_type": (await db.scalar(select(Order.order_type).where(Order.id == r.order_id))) if r.order_id else None,
                "order_number": r.receipt_number,
                "table_name": r.table_name,
                "waiter_name": r.waiter_name,
                "items": r.items_json if isinstance(r.items_json, list) else [],
                "subtotal": r.subtotal,
                "service_fee_percent": r.service_fee_percent,
                "service_fee_amount": r.service_fee_amount,
                "total": r.total_amount,
                "discount": round(max(0, (r.subtotal or 0) + (r.service_fee_amount or 0) - (r.total_amount or 0)), 2),
                "advance_amount": advance,
                "amount_due": round(max(0, (r.total_amount or 0) - advance), 2),
                "payment_method": r.payment_method,
                "cash_amount": r.cash_amount,
                "card_amount": r.card_amount,
                "click_amount": r.click_amount,
                "debt_amount": r.debt_amount,
                "receipt_note": r.notes,
                "created_at": r.created_at,
            }
            target_file = await asyncio.to_thread(generate_checkout_receipt_pdf_sync, pdf_payload)

        from fastapi.responses import FileResponse
        return FileResponse(
            target_file,
            media_type="application/pdf",
            filename=f"Chek_{clean_num}.pdf",
        )
