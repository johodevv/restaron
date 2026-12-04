"""Request-scoped receipts operations. HTTP dependencies are resolved by the router."""
import asyncio
from datetime import datetime
from fastapi import HTTPException
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from app.core.timeutil import UZ_TZ
from typing import Optional
from app.core.idempotency import IdempotencyHandler
from app.core.kitchen_history import archive_source
from app.models.receipt import ReceiptArchive
from app.models.restaurant import Restaurant, RestaurantSettings
from app.models.user import User, UserRole
from app.core.printer_service import scan_network_printers, get_installed_printers, DEFAULT_FONT_SIZE, printer_options, receipt_title, detect_transport, get_printer_health, receipt_columns, _center_line, _pad_line
from app.core.printer_queue import enqueue_print_job, wake_printer_worker, get_printer_key
from app.core.receipt_styles import ReceiptAppearance, layout_settings, validate_fonts, appearance_defaults
from app.services.receipts_support import (
    _queue_kitchen_reprint,
    sample_ticket,
)
from app.schemas.receipt import (
    CodepageTestRequest,
    DirectPrintRequest,
    PrinterTestPrintRequest,
)


class PrinterToolService:
    def __init__(self, db: AsyncSession | None = None):
        self.db = db

    async def list_installed_printers(self, current_user: User=None):
        """Kompyuterdagi barcha drayveri o'rnatilgan printerlar"""
        printers = get_installed_printers()
        return {"printers": printers, "count": len(printers)}

    async def get_printer_queue_status(self, current_user: User=None):
        """Printer o'chiq bo'lganda navbatga tushgan cheklar ro'yxati va holati"""
        from app.core.printer_queue import printer_queue
        return printer_queue.get_status()

    async def codepage_test(self, payload: CodepageTestRequest, current_user: User=None):
        """
        Bitta chekda bir nechta kod sahifasini sinab chiqaradi.

        Chek tushunarsiz belgilar yoki IEROGLIF (yaponcha/xitoycha) bo'lib
        chiqsa, qaysi raqam to'g'ri ekanini bilish qiyin. Bu funksiya har bir
        raqam uchun bir xil kirill matnni chop etadi va yoniga raqamini
        yozadi. Qog'ozdan qaysi qator TO'G'RI o'qilsa, o'sha raqamni
        Sozlamalarda "Kirill kod sahifasi" maydoniga yozasiz.
        """
        db = self.db
        from app.core.printer_service import build_escpos_payload, clean_for_cp866

        pages = payload.codepages or [17, 6, 7, 55, 2, 16, 0]
        sample = "АБВГДЕЁЖЗИЙКЛМНОПРСТУФХЦЧШЪЫЬЭЮЯ"

        set_res = await db.execute(select(RestaurantSettings))
        st = set_res.scalar_one_or_none()
        target = (payload.printer_name or (getattr(st, "printer_customer_name", None) if st else None) or "").strip()
        if not target:
            raise HTTPException(status_code=400, detail="Printer sozlanmagan: printer_name ko'rsatilmadi")

        chunks = [b"\x1b\x40\x1c\x2e\x1c\x43\x00"]   # init + ieroglif rejimini o'chirish
        chunks.append("*** KOD SAHIFASI SINOVI ***\nQaysi qator TO'G'RI o'qilsa,\nraqamini Sozlamalarga yozing.\n\n".encode("cp866", errors="replace"))
        for cp in pages:
            body = clean_for_cp866(f"[{cp}] {sample}").encode("cp866", errors="replace")
            chunks.append(b"\x1b\x74" + bytes([max(0, min(255, cp))]) + body + b"\n")
        chunks.append(b"\n\n\n\n\x1d\x56\x42\x00")
        raw_payload = b"".join(chunks)

        try:
            from app.core.printer_service import _send_raw_bytes
            res = _send_raw_bytes(raw_payload, target)
        except Exception as e:
            res = {"success": False, "error": str(e)}

        return {
            "printer": target,
            "codepages_tested": pages,
            "success": res.get("success", False),
            "message": res.get("message") or res.get("error"),
        }

    async def scan_lan_printers(self, current_user: User=None):
        """
        Lokal tarmoqni skanerlab, 9100-port ochiq qurilmalarni qaytaradi.
        LAN kabeli bilan ulangan termal printerning IP manzilini topish uchun.
        Taxminan 5-15 soniya vaqt oladi.
        """
        found = await asyncio.to_thread(scan_network_printers)
        return {"printers": found, "count": len(found)}

    async def get_printers_health(self, printer: Optional[str]=None, current_user: User=None):
        """
        Sozlamalardagi barcha printerlar (kassa, 1-oshxona, 2-oshxona, bar) holatini
        ESC/POS (LAN) yoki Windows Spooler (USB) orqali tekshirish.
        """
        db = self.db
        if printer and printer.strip():
            target = printer.strip()
            health = await asyncio.to_thread(get_printer_health, target)
            return {
                "printer": target,
                "transport": health.get("transport", "usb"),
                "state": health.get("state", "unknown"),
                "detail": health.get("detail", "Noma'lum"),
                "jobs_in_queue": health.get("jobs_in_queue"),
            }

        rest_id = current_user.restaurant_id or 1
        set_res = await db.execute(
            select(RestaurantSettings).where(RestaurantSettings.restaurant_id == rest_id)
        )
        st = set_res.scalar_one_or_none()
        if not st and current_user.role == UserRole.DEVELOPER:
            set_res = await db.execute(select(RestaurantSettings))
            st = set_res.scalars().first()

        printer_slots = [
            {"slot": "customer", "label": "Kassa / Mijoz cheki", "printer": (getattr(st, "printer_customer_name", None) if st else None) or ""},
            {"slot": "kitchen1", "label": "1-Oshxona (Issiq ovqat)", "printer": (getattr(st, "printer_kitchen1_name", None) if st else None) or ""},
            {"slot": "kitchen2", "label": "2-Oshxona (Salat/Shashlik)", "printer": (getattr(st, "printer_kitchen2_name", None) if st else None) or ""},
            {"slot": "bar", "label": "Bar", "printer": (getattr(st, "printer_bar_name", "") or "").strip() or getattr(st, "printer_customer_name", "") or ""},
        ]

        results = []
        for slot_info in printer_slots:
            p_name = slot_info["printer"].strip()
            if not p_name:
                results.append({
                    "slot": slot_info["slot"],
                    "label": slot_info["label"],
                    "printer": None,
                    "transport": "usb",
                    "state": "unknown",
                    "detail": "Printer sozlanmagan",
                })
                continue

            health = await asyncio.to_thread(get_printer_health, p_name)
            results.append({
                "slot": slot_info["slot"],
                "label": slot_info["label"],
                "printer": p_name,
                "transport": health.get("transport", "usb"),
                "state": health.get("state", "unknown"),
                "detail": health.get("detail", "Noma'lum"),
                "jobs_in_queue": health.get("jobs_in_queue"),
            })

        return {
            "printers": results,
            "count": len(results),
        }

    async def _settings_for(self, current_user: User):
        rest_id = current_user.restaurant_id or 1
        st = (await self.db.execute(
            select(RestaurantSettings).where(RestaurantSettings.restaurant_id == rest_id)
        )).scalar_one_or_none()
        if not st and current_user.role == UserRole.DEVELOPER:
            st = (await self.db.execute(select(RestaurantSettings))).scalars().first()
        return st

    async def printers_status(self, current_user: User=None):
        """AliPos-style printer list: last known state of every slot, nothing asked now."""
        from app.core.printer_monitor import SLOTS, view
        st = await self._settings_for(current_user)
        rows = []
        for slot, label, field in SLOTS:
            target = ((getattr(st, field, None) if st else None) or '').strip()
            if slot == 'bar' and not target and st:
                target = (st.printer_customer_name or '').strip()
            rows.append({'slot': slot, 'label': label, 'printer': target or None, **view(target or None)})
        return {'printers': rows, 'count': len(rows)}

    async def check_printer(self, payload: PrinterTestPrintRequest, current_user: User=None):
        """«Проверить связь»: ask the printer now, with its model name when it reports one."""
        from app.core.printer_monitor import check_now
        target = (payload.printer or '').strip()
        if not target:
            raise HTTPException(status_code=400, detail="Printer nomi yoki IP manzili kiritilmadi")
        status = await asyncio.to_thread(check_now, target, True, 5.0)
        if status is None:
            raise HTTPException(status_code=409, detail="Printer hozir chek chiqaryapti, birozdan keyin qayta tekshiring")
        return {'printer': target, **status}

    async def test_print_printer(self, payload: PrinterTestPrintRequest, current_user: User=None):
        """
        80 mm kenglikda qisqa test chek (printer nomi, turi LAN/USB, hozirgi UZ vaqti) ni
        print_jobs orqali (ticket_type='test') yuboradi.
        """
        db = self.db
        target = (payload.printer or "").strip()
        if not target:
            raise HTTPException(status_code=400, detail="Printer nomi yoki IP manzili kiritilmadi")

        rest_id = current_user.restaurant_id or 1
        set_res = await db.execute(
            select(RestaurantSettings).where(RestaurantSettings.restaurant_id == rest_id)
        )
        st = set_res.scalar_one_or_none()
        popts = printer_options(st)

        transport = detect_transport(target)
        now_uz = datetime.now(UZ_TZ).strftime("%d.%m.%Y %H:%M:%S")

        col_width = receipt_columns(80, popts.get("font_size", DEFAULT_FONT_SIZE), popts.get("char_spacing"))
        sep = "-" * col_width
        double_sep = "=" * col_width

        test_lines = [
            _center_line("*** SINOV CHEKI ***", col_width),
            double_sep,
            _pad_line("Printer:", target[:max(10, col_width - 10)], col_width),
            _pad_line("Ulanish turi:", transport.upper(), col_width),
            _pad_line("Vaqt (UZ):", now_uz, col_width),
            _pad_line("Qog'oz kengligi:", "80 mm", col_width),
            sep,
            _center_line("ESC/POS sinovi muvaffaqiyatli!", col_width),
            _center_line("RestAron POS System", col_width),
            double_sep,
        ]
        raw_text = "\n".join(test_lines)

        job = await enqueue_print_job(
            db,
            restaurant_id=rest_id,
            order_id=None,
            ticket_type="test",
            printer_name=target,
            raw_text=raw_text,
            options={
                **popts,
                "cut_paper": True,
            },
        )
        await db.commit()
        wake_printer_worker()

        return {
            "success": True,
            "job_id": job.id,
            "status": "queued",
            "printer": target,
            "transport": transport,
            "message": f"Sinov cheki {target} ({transport.upper()}) printeri navbatiga qo'shildi",
        }

    async def print_raw_usb(
        self,
        payload: DirectPrintRequest,
        current_user: User = None,
        idempotency: IdempotencyHandler = None,
    ):
        db = self.db
        cached = await idempotency.get_cached_response(current_user.id)
        if cached is not None:
            return cached
        # Old clients and archive previews must not bypass the kitchen delivery guard.
        if payload.text and not payload.sample_receipt:
            archive = await db.scalar(select(ReceiptArchive).where(
                ReceiptArchive.restaurant_id == payload.restaurant_id,
                ReceiptArchive.receipt_type == 'kitchen', ReceiptArchive.raw_text == payload.text).limit(1))
            if archive is not None:
                source = await archive_source(db, archive)
                if source is None:
                    raise HTTPException(409, 'Asl printer vazifasi arxivlangan. Buyurtma orqali qayta chiqaring')
                if payload.printer_name and get_printer_key(payload.printer_name) != get_printer_key(source.printer_name):
                    raise HTTPException(409, 'Oshxona chekini boshqa printerga yo‘naltirish mumkin emas')
                response = await _queue_kitchen_reprint(db, source, current_user)
                await idempotency.save_response(current_user.id, response)
                await db.commit()
                wake_printer_worker()
                return response
        # Shrift va kod sahifasi sozlamalardan olinadi (so'rovda berilmasa)
        set_res = await db.execute(
            select(RestaurantSettings).where(
                RestaurantSettings.restaurant_id == payload.restaurant_id
            )
        )
        st = set_res.scalar_one_or_none()
        popts = printer_options(st)
        # Admin sinov chekida shriftni tanlab ko'rishi mumkin
        if payload.font_size:
            popts["font_size"] = payload.font_size
        if payload.char_spacing is not None:
            popts["char_spacing"] = payload.char_spacing
        if payload.line_spacing:
            popts["line_spacing"] = payload.line_spacing
        fsize = popts["font_size"]
        paper_width = getattr(st, "printer_paper_width", 80) or 80

        text = payload.text or ""
        if payload.print_document:
            popts['print_document'] = payload.print_document.model_dump()
            try:
                validate_fonts(payload.print_document.appearance)
            except ValueError as exc:
                raise HTTPException(422, str(exc))
        if payload.sample_receipt or not text.strip():
            # Namuna chek — tanlangan shrift va qog'oz kengligi bo'yicha
            # serverda yasaladi, shuning uchun qator kengligi aynan to'g'ri
            # bo'ladi (katta shriftda 24 belgi, eng kattada 16).
            rest_res = await db.execute(
                select(Restaurant).where(Restaurant.id == payload.restaurant_id)
            )
            rest = rest_res.scalar_one_or_none()
            _cfg_fee = getattr(st, "service_fee_percent", None)
            _sample_fee = 12.0 if _cfg_fee is None else float(_cfg_fee)
            layout = layout_settings(st, payload.sample_kind)
            if payload.receipt_style == 'dunyo':
                layout = None
            elif payload.receipt_style == 'aliposter':
                layout = (payload.appearance or ReceiptAppearance(**appearance_defaults(payload.sample_kind))).model_dump()
            try:
                text = sample_ticket(payload.sample_kind, layout, paper_width, receipt_title(st, rest),
                                     getattr(st, 'receipt_footer', None), sample_fee=_sample_fee,
                                     font_size=fsize, char_spacing=popts['char_spacing'])
            except ValueError as exc:
                raise HTTPException(422, str(exc))

        target_printer = (payload.printer_name or (getattr(st, "printer_customer_name", None) if st else None) or "XP-Q80A").strip()
        job = await enqueue_print_job(
            db,
            restaurant_id=payload.restaurant_id,
            order_id=None,
            ticket_type="test",
            printer_name=target_printer,
            raw_text=text,
            options={
                **popts,
                "cut_paper": payload.cut_paper,
            },
        )
        response = {
            "success": True,
            "job_id": job.id,
            "status": "queued",
            "printer": target_printer,
            "printer_name": target_printer,
            "message": f"Sinov cheki {target_printer} printeri navbatiga qo'shildi",
        }
        await idempotency.save_response(current_user.id, response)
        await db.commit()
        wake_printer_worker()
        return response
