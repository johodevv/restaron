"""Request-scoped receipts operations. HTTP dependencies are resolved by the router."""
from datetime import datetime, timezone
from fastapi import HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func
from app.core.timeutil import uz_day_bounds_utc
from app.core.shift_clock import shift_start
from sqlalchemy.orm import selectinload
from app.core.transactions import lock_rows
from app.models.receipt import ReceiptArchive, ShiftReport
from app.models.order import Order, OrderItem, OrderStatus
from app.models.restaurant import Restaurant, RestaurantSettings
from app.models.user import User
from app.schemas.receipt import ShiftReportCreate, ShiftReportResponse
from app.core.printer_service import format_shift_report, printer_options
from app.core.printer_queue import enqueue_print_job, wake_printer_worker

class ShiftReportService:
    def __init__(self, db: AsyncSession):
        self.db = db

    async def create_shift_report(self, payload: ShiftReportCreate, current_user: User=None, *, automatic=False, now=None):
        """
        X-Report: Joriy smenadagi oraliq hisobot
        Z-Report: Kunlik kassani yopish va Z-hisobot chekini chiqarish
        """
        db = self.db
        restaurant_id = payload.restaurant_id

        from app.core.transactions import lock_rows
        await lock_rows(db, Restaurant, [restaurant_id])

        # Hisobot turini normallashtirish ("X" / "x" / "x_report" -> "x_report")
        rt = (payload.report_type or "z_report").strip().lower()
        report_type = "x_report" if rt in ("x", "x_report") else "z_report"

        # X-hisobot — oraliq hisobot, smenani HECH QACHON yopmaydi.
        # Z-hisobot — kunlik kassani yopadi.
        close_shift = payload.close_shift if payload.close_shift is not None else (report_type == "z_report")
        if report_type == "x_report":
            close_shift = False

        # Restoran ma'lumotlarini olish
        rest_res = await db.execute(select(Restaurant).where(Restaurant.id == restaurant_id))
        restaurant = rest_res.scalar_one_or_none()
        if restaurant is None:
            raise HTTPException(404, 'Restoran topilmadi')
        rest_name = restaurant.name if restaurant else "Dunyo Choyxonasi"

        set_res = await db.execute(select(RestaurantSettings).where(RestaurantSettings.restaurant_id == restaurant_id))
        settings = set_res.scalar_one_or_none()
        paper_width = settings.printer_paper_width if settings else 80
        popts = printer_options(settings)
        fsize = popts["font_size"]

        # Oxirgi yopilgan Z-Reportni topish (smena ochilgan vaqtini aniqlash uchun)
        last_z = await db.execute(
            select(ShiftReport)
            .where(ShiftReport.restaurant_id == restaurant_id, ShiftReport.report_type == "z_report", ShiftReport.is_closed == True)
            .order_by(ShiftReport.created_at.desc())
        )
        prev_shift = last_z.scalars().first()
        now_dt = now or datetime.now(timezone.utc)
        opened_at = shift_start(restaurant, prev_shift.closed_at if prev_shift else None, now_dt)

        # Smena soni
        shift_count_res = await db.execute(
            select(func.count(ShiftReport.id)).where(ShiftReport.restaurant_id == restaurant_id, ShiftReport.report_type == "z_report")
        )
        shift_number = (shift_count_res.scalar() or 0) + 1

        # Smena yopilayotganda (close_shift=True) ochiq (to'lanmagan) buyurtmalarni tekshirish
        open_orders_count = 0
        open_warning_text = None
        if close_shift:
            open_statuses = [
                OrderStatus.PENDING,
                OrderStatus.CONFIRMED,
                OrderStatus.PREPARING,
                OrderStatus.READY,
                OrderStatus.SERVED,
            ]
            open_orders_res = await db.execute(
                select(Order)
                .options(selectinload(Order.table), selectinload(Order.waiter))
                .where(
                    Order.restaurant_id == restaurant_id,
                    Order.status.in_(open_statuses),
                    Order.is_paid == False,
                )
            )
            open_orders_list = open_orders_res.scalars().all()
            open_orders_count = len(open_orders_list)

            force_close = bool(getattr(payload, "force_close", False))
            if open_orders_count > 0:
                if not force_close:
                    # Ochiq buyurtmalar mavjud va force_close tasdiqlanmagan -> 400 xatolik
                    open_details = []
                    for o in open_orders_list[:15]:
                        t_disp = (
                            f"Stol #{o.table.number}" if (o.table and o.table.number)
                            else (o.table.name if o.table else (f"Stol #{o.table_id}" if o.table_id else (o.hall_name or "Olib ketish")))
                        )
                        w_disp = o.waiter.full_name if o.waiter else "Biriktirilmagan"
                        open_details.append({
                            "order_id": o.id,
                            "order_number": o.order_number,
                            "table_id": o.table_id,
                            "table_display": t_disp,
                            "waiter_name": w_disp,
                            "total": o.total or 0.0,
                            "status": o.status.value if hasattr(o.status, "value") else str(o.status),
                        })
                    raise HTTPException(
                        status_code=status.HTTP_400_BAD_REQUEST,
                        detail={
                            "error_code": "OPEN_UNPAID_ORDERS_EXIST",
                            "message": f"Smena yopilmadi: {open_orders_count} ta to'lanmagan buyurtma bor. Avval ularning hisobini yoping yoki bekor qiling, keyin Z-hisobotni qayta bosing.",
                            "open_orders_count": open_orders_count,
                            "open_orders": open_details,
                        },
                    )
                else:
                    open_warning_text = f"Smena {open_orders_count} ta to'lanmagan ochiq buyurtma mavjud bo'lgan holda majburiy yopildi."

        # Ushbu smenada yopilgan buyurtmalarni olish
        orders_res = await db.execute(
            select(Order)
            .options(
                selectinload(Order.waiter),
                selectinload(Order.items).selectinload(OrderItem.menu_item),
            )
            .where(
                Order.restaurant_id == restaurant_id,
                # Faqat haqiqatan to'langan buyurtmalar kassa smenasiga kiradi.
                # "Berildi" (SERVED) holatidagi ochiq stollar hali to'lanmagan, shuning
                # uchun ularni qo'shsak Z-hisobotdagi jami summa kassadagi pulga
                # mos kelmay qoladi.
                Order.status == OrderStatus.PAID,
                Order.is_paid == True,
                func.coalesce(Order.closed_at, Order.created_at) >= opened_at,
                func.coalesce(Order.closed_at, Order.created_at) < now_dt,
            )
        )
        orders = orders_res.scalars().all()

        total_orders = len(orders)
        from app.core.deposits import extra_cash_in_range
        deposit_cash, debt_collections = await extra_cash_in_range(db, restaurant_id, opened_at, now_dt)
        if close_shift and not automatic and prev_shift and not orders and not deposit_cash and not debt_collections:
            raise HTTPException(409, "Oxirgi Z-hisobotdan keyin yangi pul harakati yo'q")
        total_sales = 0.0
        total_cash = deposit_cash + debt_collections
        total_card = 0.0
        total_click = 0.0
        total_debt = 0.0
        total_service_fee = 0.0
        total_delivery_fee = 0.0
        total_waiter_earnings = 0.0

        waiter_map = {}
        items_map = {}
        from app.core.sales_credit import credit_order, waiter_names
        waiters = await waiter_names(db, restaurant_id)

        for o in orders:
            total_sales += o.total or 0.0
            total_cash += o.cash_amount or 0.0
            total_card += o.card_amount or 0.0
            total_click += o.click_amount or 0.0
            total_debt += o.debt_amount or 0.0
            if o.delivery_fee_mode:
                total_delivery_fee += o.service_fee_amount or 0.0
            else:
                total_service_fee += o.service_fee_amount or 0.0
            total_waiter_earnings += o.waiter_share_amount or 0.0

            # Every waiter is credited for the dishes they added, including at another waiter's table.
            owner = o.historical_waiter_id or o.waiter_id
            parts = credit_order(owner, [(it.added_by_user_id, it.total_price) for it in o.items],
                                 waiters, sales=o.total, earning=o.waiter_share_amount)
            for w_id, part in parts.items():
                if not w_id:
                    continue
                if w_id not in waiter_map:
                    if w_id == owner:
                        name = o.waiter_name_snapshot or (o.waiter.full_name if o.waiter else None)
                    else:
                        name = next((it.added_by_name for it in o.items
                                     if it.added_by_user_id == w_id and it.added_by_name), None) or waiters.get(w_id)
                    waiter_map[w_id] = {
                        "waiter_id": w_id,
                        "name": name or f"Ofitsiant #{w_id}",
                        "sales": 0.0,
                        "orders_count": 0,
                        "earning": 0.0,
                    }
                waiter_map[w_id]["sales"] += float(part["sales"])
                waiter_map[w_id]["orders_count"] += 1
                waiter_map[w_id]["earning"] += float(part["earning"])

            # Smena davomida sotilgan taomlar kesimi
            for it in o.items:
                key = str(it.menu_item_id)
                if key not in items_map:
                    items_map[key] = {
                        "menu_item_id": it.menu_item_id,
                        "name": it.menu_item.name if it.menu_item else f"Taom #{it.menu_item_id}",
                        "quantity": 0,
                        "total": 0.0,
                    }
                items_map[key]["quantity"] += it.quantity or 0
                items_map[key]["total"] += it.total_price or 0.0

        waiter_breakdown = list(waiter_map.values())
        items_breakdown = sorted(items_map.values(), key=lambda x: x["quantity"], reverse=True)

        # Xprinter uchun hisobot chekini formatlash
        raw_text = format_shift_report(
            report_type=report_type,
            restaurant_name=rest_name,
            shift_number=shift_number,
            cashier_name=current_user.full_name or current_user.username,
            opened_at=opened_at,
            closed_at=now_dt,
            total_orders=total_orders,
            total_sales=total_sales,
            total_cash=total_cash,
            total_card=total_card,
            total_click=total_click,
            total_debt=total_debt,
            total_service_fee=total_service_fee,
            total_delivery_fee=total_delivery_fee,
            total_waiter_earnings=total_waiter_earnings,
            waiter_breakdown=waiter_breakdown,
            paper_width=paper_width,
            font_size=fsize,
            char_spacing=popts["char_spacing"],
        )

        shift_report = ShiftReport(
            restaurant_id=restaurant_id,
            cashier_user_id=current_user.id,
            shift_number=shift_number,
            report_type=report_type,
            opened_at=opened_at,
            closed_at=now_dt if close_shift else None,
            total_orders=total_orders,
            total_sales=total_sales,
            total_cash=total_cash,
            total_card=total_card,
            total_click=total_click,
            total_debt=total_debt,
            total_service_fee=total_service_fee,
            total_delivery_fee=total_delivery_fee,
            total_waiter_earnings=total_waiter_earnings,
            waiter_breakdown=waiter_breakdown,
            items_breakdown=items_breakdown,
            is_closed=close_shift,
        )
        db.add(shift_report)
        await db.flush()
        await db.refresh(shift_report)

        # Shuningdek cheklar arxiviga ham kiritish
        rec_archive = ReceiptArchive(
            restaurant_id=restaurant_id,
            receipt_number=f"SHIFT-{report_type.upper()}-{shift_number}",
            receipt_type=report_type,
            waiter_name=current_user.full_name,
            subtotal=total_sales - total_service_fee - total_delivery_fee,
            service_fee_percent=0.0,
            service_fee_amount=total_service_fee + total_delivery_fee,
            total_amount=total_sales,
            payment_method="summary",
            cash_amount=total_cash,
            card_amount=total_card,
            click_amount=total_click,
            debt_amount=total_debt,
            items_json={"waiters": waiter_breakdown},
            raw_text=raw_text,
        )
        db.add(rec_archive)
        await db.flush()

        # Smena yopilganda (Z-Report) kassir harakatini Audit Logga qayd qilish
        if close_shift:
            restaurant.cash_shift_opened_at = now_dt
            from app.core.audit import log_audit_event
            audit_entry = await log_audit_event(
                db=db,
                user=current_user,
                action="shift_closed",
                restaurant_id=restaurant_id,
                entity_type="shift_report",
                entity_id=shift_report.id,
                details={
                    "shift_number": shift_number,
                    "total_orders": total_orders,
                    "total_sales": total_sales,
                    "total_cash": total_cash,
                    "total_card": total_card,
                    "total_click": total_click,
                    "total_debt": total_debt,
                    "force_closed": bool(getattr(payload, "force_close", False)),
                    "unpaid_open_orders_count": open_orders_count,
                    "automatic": automatic,
                },
            )
            if audit_entry is None:
                raise HTTPException(500, 'Smena auditini saqlash amalga oshmadi; smena yopilmadi.')

        res = ShiftReportResponse.model_validate(shift_report)
        res.raw_text = raw_text
        res.open_orders_warning = open_warning_text
        res.open_orders_count = open_orders_count

        # Agar USB orqali avtomatik chop etish so'ralgan bo'lsa
        job = None
        if getattr(payload, "print_to_usb", False):
            try:
                printer_name = (getattr(settings, "printer_customer_name", None) or "XP-Q80A").strip()
                job = await enqueue_print_job(
                    db,
                    restaurant_id=restaurant_id,
                    order_id=None,
                    ticket_type="kassa",
                    printer_name=printer_name,
                    raw_text=raw_text,
                    options={
                        **popts,
                        "cut_paper": True,
                    },
                )
            except Exception as e:
                res.print_status = {"success": False, "error": str(e)}

        await db.commit()
        if job:
            wake_printer_worker()
            res.print_status = {
                "success": True,
                "job_id": job.id,
                "status": "queued",
                "printer": job.printer_name,
                "printer_name": job.printer_name,
            }

        return res

    async def get_current_shift_preview(self, restaurant_id: int=..., current_user: User=None):
        """
        Smenani yopmasdan, joriy paytgacha bo'lgan barcha savdo, to'lov turlari,
        ofitsiantlar ulushi va sotilgan taomlar statistikasini real-vaqtda ko'rsatish.
        """
        db = self.db
        rest_res = await db.execute(select(Restaurant).where(Restaurant.id == restaurant_id))
        restaurant = rest_res.scalar_one_or_none()
        rest_name = restaurant.name if restaurant else "Dunyo Choyxonasi"

        # Oxirgi yopilgan Z-Reportni topish (joriy smena ochilgan vaqtini aniqlash)
        last_z = await db.execute(
            select(ShiftReport)
            .where(ShiftReport.restaurant_id == restaurant_id, ShiftReport.report_type == "z_report", ShiftReport.is_closed == True)
            .order_by(ShiftReport.created_at.desc())
        )
        prev_shift = last_z.scalars().first()
        now_dt = datetime.now(timezone.utc)
        opened_at = shift_start(restaurant, prev_shift.closed_at if prev_shift else None, now_dt)

        # Joriy smena raqami
        shift_count_res = await db.execute(
            select(func.count(ShiftReport.id)).where(ShiftReport.restaurant_id == restaurant_id, ShiftReport.report_type == "z_report")
        )
        shift_number = (shift_count_res.scalar() or 0) + 1

        # Ushbu smenada yopilgan buyurtmalarni olish
        orders_res = await db.execute(
            select(Order)
            .options(
                selectinload(Order.waiter),
                selectinload(Order.items).selectinload(OrderItem.menu_item),
            )
            .where(
                Order.restaurant_id == restaurant_id,
                Order.status == OrderStatus.PAID,
                Order.is_paid == True,
                func.coalesce(Order.closed_at, Order.created_at) >= opened_at,
            )
        )
        orders = orders_res.scalars().all()

        total_orders = len(orders)
        from app.core.deposits import extra_cash_in_range
        deposit_cash, debt_collections = await extra_cash_in_range(db, restaurant_id, opened_at, now_dt)
        total_sales = 0.0
        total_cash = deposit_cash + debt_collections
        total_card = 0.0
        total_click = 0.0
        total_debt = 0.0
        total_service_fee = 0.0
        total_delivery_fee = 0.0
        total_waiter_earnings = 0.0

        waiter_map = {}
        items_map = {}
        from app.core.sales_credit import credit_order, waiter_names
        waiters = await waiter_names(db, restaurant_id)

        for o in orders:
            total_sales += o.total or 0.0
            total_cash += o.cash_amount or 0.0
            total_card += o.card_amount or 0.0
            total_click += o.click_amount or 0.0
            total_debt += o.debt_amount or 0.0
            if o.delivery_fee_mode:
                total_delivery_fee += o.service_fee_amount or 0.0
            else:
                total_service_fee += o.service_fee_amount or 0.0
            total_waiter_earnings += o.waiter_share_amount or 0.0

            # Every waiter is credited for the dishes they added, including at another waiter's table.
            owner = o.historical_waiter_id or o.waiter_id
            parts = credit_order(owner, [(it.added_by_user_id, it.total_price) for it in o.items],
                                 waiters, sales=o.total, earning=o.waiter_share_amount)
            for w_id, part in parts.items():
                if not w_id:
                    continue
                if w_id not in waiter_map:
                    if w_id == owner:
                        name = o.waiter_name_snapshot or (o.waiter.full_name if o.waiter else None)
                    else:
                        name = next((it.added_by_name for it in o.items
                                     if it.added_by_user_id == w_id and it.added_by_name), None) or waiters.get(w_id)
                    waiter_map[w_id] = {
                        "waiter_id": w_id,
                        "name": name or f"Ofitsiant #{w_id}",
                        "sales": 0.0,
                        "orders_count": 0,
                        "earning": 0.0,
                    }
                waiter_map[w_id]["sales"] += float(part["sales"])
                waiter_map[w_id]["orders_count"] += 1
                waiter_map[w_id]["earning"] += float(part["earning"])

            for it in o.items:
                key = str(it.menu_item_id)
                if key not in items_map:
                    items_map[key] = {
                        "menu_item_id": it.menu_item_id,
                        "name": it.menu_item.name if it.menu_item else f"Taom #{it.menu_item_id}",
                        "quantity": 0,
                        "total": 0.0,
                    }
                items_map[key]["quantity"] += it.quantity or 0
                items_map[key]["total"] += it.total_price or 0.0

        waiter_breakdown = list(waiter_map.values())
        items_breakdown = sorted(items_map.values(), key=lambda x: x["quantity"], reverse=True)

        # Hozirgi ochiq (to'lanmagan) stollar va buyurtmalar statistikasi
        open_statuses = [
            OrderStatus.PENDING,
            OrderStatus.PREPARING,
            OrderStatus.READY,
            OrderStatus.SERVED,
        ]
        open_orders_res = await db.execute(
            select(Order)
            .options(selectinload(Order.table), selectinload(Order.waiter))
            .where(
                Order.restaurant_id == restaurant_id,
                Order.status.in_(open_statuses),
                Order.is_paid == False,
            )
        )
        open_orders_list = open_orders_res.scalars().all()
        open_orders_count = len(open_orders_list)
        open_orders_total = sum(o.total or 0.0 for o in open_orders_list)
        open_orders_details = [
            {
                "order_id": o.id,
                "order_number": o.order_number,
                "table_id": o.table_id,
                "table_display": (
                    f"Stol #{o.table.number}" if (o.table and o.table.number)
                    else (o.table.name if o.table else (f"Stol #{o.table_id}" if o.table_id else (o.hall_name or "Olib ketish")))
                ),
                "waiter_name": o.waiter.full_name if o.waiter else "Biriktirilmagan",
                "total": round(o.total or 0.0, 2),
                "status": o.status.value if hasattr(o.status, "value") else str(o.status),
            }
            for o in open_orders_list[:20]
        ]

        return {
            "restaurant_id": restaurant_id,
            "restaurant_name": rest_name,
            "shift_number": shift_number,
            "report_type": "current_shift_preview",
            "opened_at": opened_at,
            "current_time": now_dt,
            "is_closed": False,
            "total_orders": total_orders,
            "total_sales": round(total_sales, 2),
            "total_cash": round(total_cash, 2),
            "total_card": round(total_card, 2),
            "total_click": round(total_click, 2),
            "total_debt": round(total_debt, 2),
            "total_service_fee": round(total_service_fee, 2),
            "total_delivery_fee": round(total_delivery_fee, 2),
            "total_waiter_earnings": round(total_waiter_earnings, 2),
            "waiter_breakdown": waiter_breakdown,
            "items_breakdown": items_breakdown,
            "open_orders_count": open_orders_count,
            "open_orders_total": round(open_orders_total, 2),
            "open_orders": open_orders_details,
        }

    async def list_shift_reports(self, restaurant_id: int, current_user: User=None):
        db = self.db
        result = await db.execute(
            select(ShiftReport)
            .where(ShiftReport.restaurant_id == restaurant_id)
            .order_by(ShiftReport.created_at.desc())
            .limit(30)
        )
        return result.scalars().all()

    async def print_shift_report_usb(self, report_id: int, current_user: User=None):
        """Tanlangan smena hisobotini Xprinter orqali qayta chop etish."""
        db = self.db
        result = await db.execute(select(ShiftReport).where(ShiftReport.id == report_id))
        report = result.scalar_one_or_none()
        if not report:
            raise HTTPException(status_code=404, detail="Smena hisoboti topilmadi")

        rec_num = f"SHIFT-{report.report_type.upper()}-{report.shift_number}"
        rec_res = await db.execute(
            select(ReceiptArchive).where(
                ReceiptArchive.restaurant_id == report.restaurant_id,
                ReceiptArchive.receipt_number == rec_num,
            )
        )
        rec = rec_res.scalars().first()
        if not rec or not rec.raw_text:
            raise HTTPException(status_code=404, detail="Hisobot chek matni topilmadi")

        set_res = await db.execute(
            select(RestaurantSettings).where(RestaurantSettings.restaurant_id == report.restaurant_id)
        )
        settings = set_res.scalar_one_or_none()
        popts = printer_options(settings)
        printer_name = getattr(settings, "printer_customer_name", None)
        target_printer = (printer_name or "XP-Q80A").strip()

        job = await enqueue_print_job(
            db,
            restaurant_id=report.restaurant_id,
            order_id=None,
            ticket_type="kassa",
            printer_name=target_printer,
            raw_text=rec.raw_text,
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
            "printer": target_printer,
            "printer_name": target_printer,
            "message": f"Smena hisoboti {target_printer} printeri navbatiga qo'shildi",
        }
