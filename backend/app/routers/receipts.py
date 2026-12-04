import asyncio
import base64
import copy
from datetime import date, datetime, timezone, timedelta
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func, and_, or_

from app.core.timeutil import UZ_TZ, uz_day_bounds_utc, to_uz, format_uz
from sqlalchemy.orm import selectinload
from pydantic import BaseModel
from typing import List, Optional, Literal

from app.core.database import get_db
from app.core.security import require_role
from app.core.idempotency import IdempotencyHandler, get_idempotency_handler
from app.core.transactions import lock_rows
from app.core.kitchen_history import archive_source, acknowledge_kitchen_archive, RETRY_HEADER
from app.models.receipt import ReceiptArchive, ShiftReport
from app.models.order import Order, OrderItem, OrderStatus
from app.models.restaurant import Restaurant, RestaurantSettings
from app.models.user import User, UserRole
from app.models.print_job import PrintJob
from app.schemas.receipt import (
    ReceiptArchiveResponse, ShiftReportCreate, ShiftReportResponse
)
from app.core.printer_service import (
    scan_network_printers,
    format_kitchen_ticket, format_pre_check, format_shift_report,
    get_installed_printers, DEFAULT_FONT_SIZE,
    printer_options, receipt_title,
    detect_transport, get_printer_health, receipt_columns,
    _center_line, _pad_line,
)
from app.core.printer_queue import enqueue_print_job, wake_printer_worker, get_printer_key, OPEN_PRINT_STATES
from app.core.receipt_styles import (ReceiptAppearance, ReceiptDocument, layout_settings,
                                     font_status, validate_fonts, png_bytes, appearance_defaults)


from app.services.receipts_support import (
    _queue_kitchen_reprint,
    sample_ticket,
)
from app.schemas.receipt import (
    DirectPrintRequest,
    TemplatePreviewRequest,
    CodepageTestRequest,
    PrinterTestPrintRequest,
)
from app.services.receipt_templates import ReceiptTemplateService
from app.services.receipt_archive import ReceiptArchiveService
from app.services.print_jobs import PrintJobService
from app.services.printer_tools import PrinterToolService
from app.services.shift_reports import ShiftReportService

router = APIRouter(prefix="/receipts", tags=["🖨️ Cheklar Arxivi va Kassa Hisobotlari"])


@router.post('/print-jobs/{job_id}/reprint', summary='Oshxona chekini asl stansiyaga xavfsiz qayta chiqarish')
async def reprint_kitchen_job(job_id: int, db: AsyncSession = Depends(get_db, scope="function"),
        current_user: User = Depends(require_role('admin', 'cashier', 'waiter', 'developer')),
        idempotency: IdempotencyHandler = Depends(get_idempotency_handler)):
    return await PrintJobService(db).reprint_kitchen_job(job_id=job_id, current_user=current_user, idempotency=idempotency)


@router.get('/templates/fonts')
async def receipt_fonts(user: User = Depends(require_role('admin', 'developer'))):
    return await ReceiptTemplateService().receipt_fonts(user=user)


@router.post('/templates/preview')
async def preview_template(payload: TemplatePreviewRequest,
                           user: User = Depends(require_role('admin', 'developer'))):
    return await ReceiptTemplateService().preview_template(payload=payload, user=user)


@router.post('/templates/render')
async def render_template(document: ReceiptDocument,
                          user: User = Depends(require_role('admin', 'cashier', 'waiter', 'developer'))):
    return await ReceiptTemplateService().render_template(document=document, user=user)


@router.get("/", response_model=List[ReceiptArchiveResponse], summary="Cheklar arxivi ro'yxati (3 yil)")
async def list_receipts(
    restaurant_id: int,
    receipt_type: Optional[str] = Query(None, description="kitchen, pre_check, final_bill"),
    payment_method: Optional[str] = Query(None, description="cash, card, click, debt"),
    search: Optional[str] = Query(None, description="Chek raqami, stol yoki ofitsiant ismi"),
    start_date: Optional[datetime] = None,
    end_date: Optional[datetime] = None,
    from_day: Optional[date] = None,
    to_day: Optional[date] = None,
    from_at: Optional[str] = None,
    to_at: Optional[str] = None,
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    db: AsyncSession = Depends(get_db, scope="function"),
    current_user: User = Depends(require_role("admin")),
):
    """Arxivdagi cheklarni qidirish va filtrlash"""
    return await ReceiptArchiveService(db).list_receipts(
        restaurant_id=restaurant_id,
        receipt_type=receipt_type,
        payment_method=payment_method,
        search=search,
        start_date=start_date,
        end_date=end_date,
        from_day=from_day,
        to_day=to_day,
        from_at=from_at, to_at=to_at,
        limit=limit,
        offset=offset,
        current_user=current_user,
    )


@router.get("/print-jobs/summary", summary="Printerlar bo'yicha chop etish navbati xulosasi")
async def get_print_jobs_summary(
    restaurant_id: Optional[int] = Query(None, description="Restoran ID"),
    db: AsyncSession = Depends(get_db, scope="function"),
    current_user: User = Depends(require_role("admin", "cashier", "waiter", "developer")),
):
    """
    Printer bo'yicha:
    - pending_count: kutayotgan yoki chop etilayotgan ishlar soni
    - oldest_age_seconds: eng eski kutayotgan ishning yoshi (soniyada)
    - last_error: oxirgi yuz bergan xatolik matni
    """
    return await PrintJobService(db).get_print_jobs_summary(restaurant_id=restaurant_id, current_user=current_user)


@router.post('/print-jobs/{job_id}/resolve')
async def resolve_print_job(job_id: int, action: Literal['printed', 'retry', 'fulfilled'],
                            reason: Optional[str] = Query(None, max_length=300),
                            db=Depends(get_db, scope="function"), user=Depends(require_role('admin', 'cashier', 'developer'))):
    return await PrintJobService(db).resolve_print_job(job_id=job_id, action=action, reason=reason, user=user)


@router.get("/print-jobs", summary="Chop etish ishlari holati (status va attempts)")
async def get_print_jobs_by_ids(
    ids: str = Query(..., description="Vergul bilan ajratilgan job ID lar (masalan: 1,2,3)"),
    db: AsyncSession = Depends(get_db, scope="function"),
    current_user: User = Depends(require_role("admin", "cashier", "waiter", "developer")),
):
    """
    Berilgan ID lar bo'yicha chop etish ishlarining status va attempts ma'lumotlari.
    """
    return await PrintJobService(db).get_print_jobs_by_ids(ids=ids, current_user=current_user)


@router.get("/{receipt_id}", response_model=ReceiptArchiveResponse, summary="Alohida chek tafsilotlari")
async def get_receipt(
    receipt_id: int,
    db: AsyncSession = Depends(get_db, scope="function"),
    current_user: User = Depends(require_role("admin")),
):
    return await ReceiptArchiveService(db).get_receipt(receipt_id=receipt_id, current_user=current_user)


@router.post("/{receipt_id}/reprint", summary="Chekni qayta chop etish (Xprinter matni)")
async def reprint_receipt(
    receipt_id: int,
    paper_width: Optional[int] = Query(None, description="58 yoki 80 mm"),
    db: AsyncSession = Depends(get_db, scope="function"),
    current_user: User = Depends(require_role("admin")),
):
    """Xprinter uchun chek matnini qayta yuklab berish"""
    return await ReceiptArchiveService(db).reprint_receipt(
        receipt_id=receipt_id,
        paper_width=paper_width,
        current_user=current_user,
    )


@router.get("/printers/installed", summary="Kompyuterga ulangan Xprinter/USB printerlar ro'yxati")
async def list_installed_printers(
    current_user: User = Depends(require_role("admin", "cashier", "waiter", "developer")),
):
    """Kompyuterdagi barcha drayveri o'rnatilgan printerlar"""
    return await PrinterToolService().list_installed_printers(current_user=current_user)


@router.get("/printers/queue", summary="Printer qayta urinish navbati holati")
async def get_printer_queue_status(
    current_user: User = Depends(require_role("admin", "developer")),
):
    """Printer o'chiq bo'lganda navbatga tushgan cheklar ro'yxati va holati"""
    return await PrinterToolService().get_printer_queue_status(current_user=current_user)


@router.post("/printers/codepage-test", summary="Kirill kod sahifalarini sinab ko'rish")
async def codepage_test(
    payload: CodepageTestRequest,
    db: AsyncSession = Depends(get_db, scope="function"),
    current_user: User = Depends(require_role("admin", "developer")),
):
    """
    Bitta chekda bir nechta kod sahifasini sinab chiqaradi.

    Chek tushunarsiz belgilar yoki IEROGLIF (yaponcha/xitoycha) bo'lib
    chiqsa, qaysi raqam to'g'ri ekanini bilish qiyin. Bu funksiya har bir
    raqam uchun bir xil kirill matnni chop etadi va yoniga raqamini
    yozadi. Qog'ozdan qaysi qator TO'G'RI o'qilsa, o'sha raqamni
    Sozlamalarda "Kirill kod sahifasi" maydoniga yozasiz.
    """
    return await PrinterToolService(db).codepage_test(payload=payload, current_user=current_user)


@router.get("/printers/scan-network", summary="Tarmoqdagi (LAN) printerlarni qidirish")
async def scan_lan_printers(
    current_user: User = Depends(require_role("admin", "developer")),
):
    """
    Lokal tarmoqni skanerlab, 9100-port ochiq qurilmalarni qaytaradi.
    LAN kabeli bilan ulangan termal printerning IP manzilini topish uchun.
    Taxminan 5-15 soniya vaqt oladi.
    """
    return await PrinterToolService().scan_lan_printers(current_user=current_user)


@router.get("/printers/health", summary="Barcha sozланган printerlar holati (USB va LAN)")
async def get_printers_health(
    printer: Optional[str] = Query(None, description="Alohida printerni tekshirish (ixtiyoriy)"),
    db: AsyncSession = Depends(get_db, scope="function"),
    current_user: User = Depends(require_role("admin", "cashier", "waiter", "developer")),
):
    """
    Sozlamalardagi barcha printerlar (kassa, 1-oshxona, 2-oshxona, bar) holatini
    ESC/POS (LAN) yoki Windows Spooler (USB) orqali tekshirish.
    """
    return await PrinterToolService(db).get_printers_health(printer=printer, current_user=current_user)


@router.get("/printers/status", summary="Printerlar holati (AliPos kabi, oxirgi tekshiruv)")
async def get_printers_status(
    db: AsyncSession = Depends(get_db, scope="function"),
    current_user: User = Depends(require_role("admin", "cashier", "developer")),
):
    """Har 15 soniyada fonda tekshirilgan holat; bu so'rov printerga hech narsa yubormaydi."""
    return await PrinterToolService(db).printers_status(current_user=current_user)


@router.post("/printers/check", summary="Printer bilan aloqani hozir tekshirish (chek chiqmaydi)")
async def check_printer_now(
    payload: PrinterTestPrintRequest,
    db: AsyncSession = Depends(get_db, scope="function"),
    current_user: User = Depends(require_role("admin", "cashier", "developer")),
):
    return await PrinterToolService(db).check_printer(payload=payload, current_user=current_user)


@router.post("/printers/test-print", summary="Printerni 80mm test cheki bilan sinash")
async def test_print_printer(
    payload: PrinterTestPrintRequest,
    db: AsyncSession = Depends(get_db, scope="function"),
    current_user: User = Depends(require_role("admin", "cashier", "developer")),
):
    """
    80 mm kenglikda qisqa test chek (printer nomi, turi LAN/USB, hozirgi UZ vaqti) ni
    print_jobs orqali (ticket_type='test') yuboradi.
    """
    return await PrinterToolService(db).test_print_printer(payload=payload, current_user=current_user)


@router.post("/{receipt_id}/print-usb", summary="Arxivdagi chekni to'g'ridan-to'g'ri USB Xprinter'ga yuborish")
async def print_receipt_usb(
    receipt_id: int,
    printer_name: Optional[str] = Query(None, description="Printer nomi (masalan: Xprinter)"),
    db: AsyncSession = Depends(get_db, scope="function"),
    current_user: User = Depends(require_role("admin")),
    idempotency: IdempotencyHandler = Depends(get_idempotency_handler),
):
    return await ReceiptArchiveService(db).print_receipt_usb(
        receipt_id=receipt_id,
        printer_name=printer_name,
        current_user=current_user,
        idempotency=idempotency,
    )


@router.get("/{receipt_id}/pdf", summary="Arxivlangan kassa chekining PDF faylini yuklab olish")
async def get_receipt_pdf(
    receipt_id: int,
    db: AsyncSession = Depends(get_db, scope="function"),
    current_user: User = Depends(require_role("admin")),
):
    """Kassa to'lov chekining serverda saqlangan PDF nusxasini qaytaradi"""
    return await ReceiptArchiveService(db).get_receipt_pdf(receipt_id=receipt_id, current_user=current_user)


@router.post("/print-raw-usb", summary="Ixtiyoriy chek matnini to'g'ridan-to'g'ri USB Xprinter'ga chop etish")
async def print_raw_usb(
    payload: DirectPrintRequest,
    db: AsyncSession = Depends(get_db, scope="function"),
    current_user: User = Depends(require_role("admin", "developer")),
    idempotency: IdempotencyHandler = Depends(get_idempotency_handler),
):
    return await PrinterToolService(db).print_raw_usb(payload=payload, current_user=current_user, idempotency=idempotency)


# ─── Smena hisoboti (X-Report va Z-Report) ──────────────────────
@router.post("/shift-report", response_model=ShiftReportResponse, summary="Kassa smena hisobotini yaratish (X/Z Report)")
async def create_shift_report(
    payload: ShiftReportCreate,
    db: AsyncSession = Depends(get_db, scope="function"),
    current_user: User = Depends(require_role("admin", "developer", "cashier")),
):
    """
    X-Report: Joriy smenadagi oraliq hisobot
    Z-Report: Kunlik kassani yopish va Z-hisobot chekini chiqarish
    """
    return await ShiftReportService(db).create_shift_report(payload=payload, current_user=current_user)


@router.get("/shift-report/current", summary="Joriy ochiq smenaning jonli hisoboti (Live X-Report preview)")
async def get_current_shift_preview(
    restaurant_id: int = Query(..., description="Restoran ID"),
    db: AsyncSession = Depends(get_db, scope="function"),
    current_user: User = Depends(require_role("admin", "developer", "cashier")),
):
    """
    Smenani yopmasdan, joriy paytgacha bo'lgan barcha savdo, to'lov turlari,
    ofitsiantlar ulushi va sotilgan taomlar statistikasini real-vaqtda ko'rsatish.
    """
    return await ShiftReportService(db).get_current_shift_preview(restaurant_id=restaurant_id, current_user=current_user)


@router.get("/shift-reports/all", response_model=List[ShiftReportResponse], summary="Barcha smena hisobotlari")
async def list_shift_reports(
    restaurant_id: int,
    db: AsyncSession = Depends(get_db, scope="function"),
    current_user: User = Depends(require_role("admin", "developer")),
):
    return await ShiftReportService(db).list_shift_reports(restaurant_id=restaurant_id, current_user=current_user)


@router.post("/shift-reports/{report_id}/print-usb", summary="Smena hisobotini to'g'ridan-to'g'ri USB printerga qayta chop etish")
async def print_shift_report_usb(
    report_id: int,
    db: AsyncSession = Depends(get_db, scope="function"),
    current_user: User = Depends(require_role("admin", "developer")),
):
    """Tanlangan smena hisobotini Xprinter orqali qayta chop etish."""
    return await ShiftReportService(db).print_shift_report_usb(report_id=report_id, current_user=current_user)
