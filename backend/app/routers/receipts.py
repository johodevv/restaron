"""
Cheklar Arxivi (3 yilgacha saqlash) va Smena Hisobotlari (X/Z Report) API
Xprinter uchun chek formatlash va qayta chop etish
"""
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

router = APIRouter(prefix="/receipts", tags=["🖨️ Cheklar Arxivi va Kassa Hisobotlari"])


async def _queue_kitchen_reprint(db, source, user):
    """Reprint the immutable ticket on its original physical printer, under its order lock."""
    if user.role != UserRole.DEVELOPER and source.restaurant_id != user.restaurant_id:
        raise HTTPException(404, 'Chek vazifasi topilmadi')
    if source.order_id is None or source.ticket_type not in ('kitchen', 'bar'):
        raise HTTPException(409, 'Buyurtmaga bog‘langan oshxona cheki topilmadi')
    await lock_rows(db, Order, [source.order_id])
    order = await db.get(Order, source.order_id)
    if order is None or order.restaurant_id != source.restaurant_id:
        raise HTTPException(409, 'Chekning buyurtmasi topilmadi; printer navbatini tekshiring')
    if user.role == UserRole.WAITER and (order.waiter_id != user.id or order.is_paid):
        raise HTTPException(403, 'Bu hisobni qayta chiqarish uchun ruxsat yo‘q')
    if order.status == OrderStatus.CANCELLED:
        raise HTTPException(409, 'Bekor qilingan buyurtmani oshxonaga qayta yuborib bo‘lmaydi')
    if source.status != 'done':
        raise HTTPException(409, 'Chek hali navbatda yoki natijasi noaniq. Printer holatini tekshiring')
    outstanding = (await db.scalars(select(PrintJob).where(
        PrintJob.order_id == order.id,
        PrintJob.ticket_type.in_(('kitchen', 'bar')),
        PrintJob.status.in_(OPEN_PRINT_STATES)))).all()
    physical_printer = get_printer_key(source.printer_name)
    if any(get_printer_key(job.printer_name) == physical_printer for job in outstanding):
        raise HTTPException(409, 'Shu oshxona cheki hali navbatda yoki natijasi noaniq')
    options = copy.deepcopy(source.options or {})
    options['source_print_job_id'] = options.get('source_print_job_id', source.id)
    repeat = '*** TAKROR / QAYTA CHOP ETILDI ***'
    raw = source.raw_text if source.raw_text.startswith(repeat) else repeat + '\n' + source.raw_text
    document = options.get('print_document')
    if document and not any('ТАКРОР' in str(block.get('cells', '')) for block in document.get('blocks', [])[:1]):
        document['blocks'].insert(0, {'cells': ['ТАКРОР / ҚАЙТА ЧОП ЭТИЛДИ'], 'role': 'header'})
    job = await enqueue_print_job(db, restaurant_id=source.restaurant_id, order_id=order.id,
        ticket_type=source.ticket_type, printer_name=source.printer_name, raw_text=raw, options=options)
    from app.core.audit import log_audit_event
    await log_audit_event(db, source.restaurant_id, 'kitchen_ticket_reprinted', user=user,
        entity_type='print_job', entity_id=job.id,
        details={'source_job_id': source.id, 'order_id': order.id, 'printer': source.printer_name})
    return {'success': True, 'job_id': job.id, 'status': 'queued', 'order_id': order.id,
            'printer': job.printer_name, 'printer_name': job.printer_name,
            'message': 'TAKROR chek asl oshxona printeri navbatiga qo‘shildi'}


@router.post('/print-jobs/{job_id}/reprint', summary='Oshxona chekini asl stansiyaga xavfsiz qayta chiqarish')
async def reprint_kitchen_job(job_id: int, db: AsyncSession = Depends(get_db, scope="function"),
        current_user: User = Depends(require_role('admin', 'cashier', 'waiter', 'developer')),
        idempotency: IdempotencyHandler = Depends(get_idempotency_handler)):
    cached = await idempotency.get_cached_response(current_user.id)
    if cached is not None:
        return cached
    source = await db.scalar(select(PrintJob).where(PrintJob.id == job_id))
    if source is None:
        raise HTTPException(404, 'Chek vazifasi topilmadi')
    response = await _queue_kitchen_reprint(db, source, current_user)
    await idempotency.save_response(current_user.id, response)
    await db.commit()
    wake_printer_worker()
    return response


class DirectPrintRequest(BaseModel):
    text: str = ""
    printer_name: Optional[str] = None
    cut_paper: bool = True
    restaurant_id: int = 1
    # Sinov cheki ham HAQIQIY sozlamalar bilan chiqishi kerak, aks holda
    # admin shrift o'lchamini tanlab, natijasini ko'ra olmaydi.
    font_size: Optional[str] = None
    # True bo'lsa matn serverda HAQIQIY chek ko'rinishida tayyorlanadi:
    # admin qog'ozda aynan mijozga beriladigan chekni ko'radi, shriftni
    # shunga qarab tanlaydi.
    sample_receipt: bool = False
    # Admin sinov chekida harflar orasi va qatorlar oralig'ini ham
    # saqlashdan oldin sinab ko'rishi uchun
    char_spacing: Optional[int] = None
    line_spacing: Optional[str] = None
    print_document: Optional[ReceiptDocument] = None
    sample_kind: Literal['customer', 'kitchen'] = 'customer'
    receipt_style: Optional[Literal['dunyo', 'aliposter']] = None
    appearance: Optional[ReceiptAppearance] = None


class TemplatePreviewRequest(BaseModel):
    kind: Literal['customer', 'kitchen'] = 'customer'
    style: Literal['dunyo', 'aliposter'] = 'dunyo'
    appearance: Optional[ReceiptAppearance] = None
    paper_width: Literal[58, 80] = 80
    restaurant_id: int = 1
    header: str = 'Dunyo Choyxonasi'
    footer: str = 'Tashrifingiz uchun rahmat!'


def sample_ticket(kind, layout, paper_width=80, header='Dunyo Choyxonasi', footer=None, sample_fee=12, **kwargs):
    items = [dict(name="Qo'y kabob", quantity=2, unit_price=32000, total_price=64000),
             dict(name='Kola', size='1.5 L', quantity=1, unit_price=15000, total_price=15000),
             dict(name='Non', quantity=4, unit_price=2000, total_price=8000)]
    if kind == 'kitchen':
        return format_kitchen_ticket(hall_name='Zal', room_name=None, table_number=1,
            waiter_name='Namuna ofitsiant', items=items, station_title='Oshxona — SINOV',
            order_number='SINOV', kitchen_note='Piyozsiz', paper_width=paper_width, layout=layout, **kwargs)
    return format_pre_check(restaurant_name=header, address='Xiva', phone='+998 90 000 00 00',
        table_name='Zal #1', waiter_name='Namuna ofitsiant', order_number='SINOV', items=items,
        subtotal=87000, service_fee_percent=sample_fee, service_fee_amount=round(87000 * sample_fee / 100, 2), discount=0, total=round(87000 * (1 + sample_fee / 100), 2),
        footer_text=footer, paper_width=paper_width, layout=layout, **kwargs)


@router.get('/templates/fonts')
async def receipt_fonts(user: User = Depends(require_role('admin', 'developer'))):
    return await asyncio.to_thread(font_status, True)


@router.post('/templates/preview')
async def preview_template(payload: TemplatePreviewRequest,
                           user: User = Depends(require_role('admin', 'developer'))):
    layout = None
    if payload.style == 'aliposter':
        layout = (payload.appearance or ReceiptAppearance(**appearance_defaults(payload.kind))).model_dump()
    try:
        def prepare():
            text = sample_ticket(payload.kind, layout, payload.paper_width, payload.header, payload.footer)
            doc = getattr(text, 'print_document', None)
            return {'raw_text': str(text), 'print_document': doc,
                    'image': 'data:image/png;base64,' + base64.b64encode(png_bytes(doc)).decode() if doc else None}
        return await asyncio.to_thread(prepare)
    except ValueError as exc:
        raise HTTPException(422, str(exc))


@router.post('/templates/render')
async def render_template(document: ReceiptDocument,
                          user: User = Depends(require_role('admin', 'cashier', 'waiter', 'developer'))):
    try:
        data = await asyncio.to_thread(png_bytes, document.model_dump())
        return {'image': 'data:image/png;base64,' + base64.b64encode(data).decode()}
    except ValueError as exc:
        raise HTTPException(422, str(exc))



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
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    db: AsyncSession = Depends(get_db, scope="function"),
    current_user: User = Depends(require_role("admin")),
):
    """Arxivdagi cheklarni qidirish va filtrlash"""
    query = select(ReceiptArchive).where(ReceiptArchive.restaurant_id == restaurant_id)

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
        query = query.where(
            or_(
                ReceiptArchive.receipt_number.ilike(s_fmt),
                ReceiptArchive.table_name.ilike(s_fmt),
                ReceiptArchive.waiter_name.ilike(s_fmt),
                ReceiptArchive.hall_name.ilike(s_fmt),
            )
        )

    query = query.order_by(ReceiptArchive.created_at.desc(), ReceiptArchive.id.desc()).offset(offset).limit(limit)
    result = await db.execute(query)
    receipts = result.scalars().all()
    return receipts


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
    rest_id = restaurant_id or current_user.restaurant_id
    base_filter = []
    if current_user.role != UserRole.DEVELOPER:
        if rest_id != current_user.restaurant_id or rest_id is None:
            raise HTTPException(403, 'Bu restoran navbatini ko‘rish uchun ruxsat yo‘q')
        base_filter.append(PrintJob.restaurant_id == current_user.restaurant_id)
    elif rest_id is not None:
        base_filter.append(PrintJob.restaurant_id == rest_id)

    # 1. Hozirda kutayotgan yoki chop etilayotgan barcha ishlar
    stmt = (
        select(PrintJob.id, PrintJob.printer_name, PrintJob.order_id, Order.order_number,
               PrintJob.status, PrintJob.ticket_type, PrintJob.attempts, PrintJob.last_error, PrintJob.created_at,
               PrintJob.options['station'].as_string().label('station'),
               PrintJob.options['station_title'].as_string().label('station_title'),
               PrintJob.options['is_reprint'].as_boolean().label('is_reprint'),
               PrintJob.options['source_print_job_id'].as_integer().label('source_print_job_id'))
        .outerjoin(Order, Order.id == PrintJob.order_id)
        .where(*base_filter, PrintJob.status.in_(["pending", "printing", "uncertain", "paused"]))
        .order_by(PrintJob.id.asc())
    )
    res = await db.execute(stmt)
    active_jobs = res.all()

    summary_map: Dict[str, Dict[str, Any]] = {}
    now = datetime.now(timezone.utc)

    for job in active_jobs:
        p_name = job.printer_name or "Noma'lum"
        if p_name not in summary_map:
            c_at = job.created_at
            if c_at and c_at.tzinfo is None:
                c_at = c_at.replace(tzinfo=timezone.utc)
            age = (now - c_at).total_seconds() if c_at else 0.0

            summary_map[p_name] = {
                "printer": p_name,
                "printer_name": p_name,
                "pending_count": 0,
                "oldest_age_seconds": max(0.0, round(age, 1)),
                "last_error": None,
                "uncertain_ids": [],
                "paused_ids": [],
                "jobs": [],
            }

        summary_map[p_name]["pending_count"] += 1
        if current_user.role != UserRole.WAITER:
            summary_map[p_name]['jobs'].append(dict(job._mapping))
        if job.status == 'uncertain':
            summary_map[p_name]['uncertain_ids'].append(job.id)
        if job.status == 'paused':
            summary_map[p_name]['paused_ids'].append(job.id)
        if job.last_error and not summary_map[p_name]["last_error"]:
            summary_map[p_name]["last_error"] = job.last_error

    # Sozlamalardagi printerlarni ham qo'shish (agar pending bo'lmasa ham 0 sifatida ko'rinsin)
    if rest_id is not None:
        st_res = await db.execute(select(RestaurantSettings).where(RestaurantSettings.restaurant_id == rest_id))
        st = st_res.scalar_one_or_none()
        if st:
            for p_attr in ("printer_customer_name", "printer_kitchen1_name", "printer_kitchen2_name", "printer_bar_name"):
                configured_p = getattr(st, p_attr, None)
                if configured_p and configured_p not in summary_map:
                    summary_map[configured_p] = {
                        "printer": configured_p,
                        "printer_name": configured_p,
                        "pending_count": 0,
                        "oldest_age_seconds": None,
                        "last_error": None,
                        "jobs": [],
                    }

    return list(summary_map.values())


@router.post('/print-jobs/{job_id}/resolve')
async def resolve_print_job(job_id: int, action: Literal['printed', 'retry', 'fulfilled'],
                            reason: Optional[str] = Query(None, max_length=300),
                            db=Depends(get_db, scope="function"), user=Depends(require_role('admin', 'cashier', 'developer'))):
    from app.core.audit import log_audit_event
    query = select(PrintJob).where(PrintJob.id == job_id)
    if user.role != UserRole.DEVELOPER:
        query = query.where(PrintJob.restaurant_id == user.restaurant_id)
    job = await db.scalar(query.with_for_update())
    if not job:
        raise HTTPException(404, 'Chop etish vazifasi topilmadi')
    previous_status = job.status
    previous_error = job.last_error
    if action == 'fulfilled' and not (reason or '').strip():
        raise HTTPException(400, 'Qo‘lda bajarish sababini kiriting')
    if job.status not in ('uncertain', 'paused') and not (action == 'fulfilled' and job.status == 'pending'):
        raise HTTPException(409, 'Bu vazifa uchun tasdiq talab qilinmaydi')
    if job.status == 'paused' and action == 'printed':
        raise HTTPException(409, 'To‘xtatilgan vazifani qayta yuborish kerak')
    job.status = {'printed': 'done', 'retry': 'pending', 'fulfilled': 'cancelled'}[action]
    job.printed_at = datetime.now(timezone.utc) if action == 'printed' else None
    if action == 'printed':
        await acknowledge_kitchen_archive(db, job.id, job.options)
    if action == 'retry':
        from app.models.audit_log import AuditLog
        archived_orphan = await db.scalar(select(AuditLog.id).where(
            AuditLog.restaurant_id == job.restaurant_id,
            AuditLog.action == 'orphan_print_reference_archived',
            AuditLog.entity_type == 'print_job', AuditLog.entity_id == str(job.id)).limit(1))
        if archived_orphan:
            raise HTTPException(409, 'Buyurtmasi yo‘q arxivlangan vazifa qayta chop etilmaydi. Audit arxivini tekshiring')
        if job.order_id is not None and await db.scalar(select(Order.id).where(Order.id == job.order_id, Order.restaurant_id == job.restaurant_id)) is None:
            raise HTTPException(409, 'Buyurtmasi topilmagan eski vazifani qayta yuborib bo‘lmaydi')
        if not job.raw_text.startswith(RETRY_HEADER):
            job.raw_text = RETRY_HEADER + job.raw_text
            if (job.options or {}).get('print_document'):
                options = copy.deepcopy(job.options)
                options['print_document']['blocks'].insert(0, {'cells': ['ТАКРОР / ҚАЙТА ЮБОРИЛДИ'], 'role': 'header'})
                job.options = options
        job.next_attempt_at = datetime.now(timezone.utc)
        job.attempts = 0
    job.alerted = False
    job.last_error = None
    await log_audit_event(db=db, restaurant_id=job.restaurant_id, action='print_delivery_resolved',
                          user=user, entity_type='print_job', entity_id=job.id,
                          details={'resolution': action, 'reason': (reason or '').strip(),
                                   'previous_status': previous_status, 'previous_error': previous_error,
                                   'order_id': job.order_id, 'printer': job.printer_name})
    await db.commit()
    wake_printer_worker()
    return {'success': True, 'id': job.id, 'status': job.status}


@router.get("/print-jobs", summary="Chop etish ishlari holati (status va attempts)")
async def get_print_jobs_by_ids(
    ids: str = Query(..., description="Vergul bilan ajratilgan job ID lar (masalan: 1,2,3)"),
    db: AsyncSession = Depends(get_db, scope="function"),
    current_user: User = Depends(require_role("admin", "cashier", "waiter", "developer")),
):
    """
    Berilgan ID lar bo'yicha chop etish ishlarining status va attempts ma'lumotlari.
    """
    job_ids = []
    for part in ids.split(","):
        part = part.strip()
        if part.isdigit():
            job_ids.append(int(part))

    if not job_ids:
        return []

    stmt = select(PrintJob).where(PrintJob.id.in_(job_ids))
    if current_user.role != UserRole.DEVELOPER:
        stmt = stmt.where(PrintJob.restaurant_id == current_user.restaurant_id)

    stmt = stmt.order_by(PrintJob.id.asc())
    res = await db.execute(stmt)
    jobs = res.scalars().all()

    return [
        {
            "id": job.id,
            "restaurant_id": job.restaurant_id,
            "order_id": job.order_id,
            "ticket_type": job.ticket_type,
            "printer_name": job.printer_name,
            "status": job.status,
            "attempts": job.attempts,
            "next_attempt_at": job.next_attempt_at,
            "last_error": job.last_error,
            "alerted": job.alerted,
            "created_at": job.created_at,
            "printed_at": job.printed_at,
        }
        for job in jobs
    ]


@router.get("/{receipt_id}", response_model=ReceiptArchiveResponse, summary="Alohida chek tafsilotlari")
async def get_receipt(
    receipt_id: int,
    db: AsyncSession = Depends(get_db, scope="function"),
    current_user: User = Depends(require_role("admin")),
):
    result = await db.execute(select(ReceiptArchive).where(ReceiptArchive.id == receipt_id))
    r = result.scalar_one_or_none()
    if not r:
        raise HTTPException(status_code=404, detail="Chek topilmadi")
    return r


@router.post("/{receipt_id}/reprint", summary="Chekni qayta chop etish (Xprinter matni)")
async def reprint_receipt(
    receipt_id: int,
    paper_width: Optional[int] = Query(None, description="58 yoki 80 mm"),
    db: AsyncSession = Depends(get_db, scope="function"),
    current_user: User = Depends(require_role("admin")),
):
    """Xprinter uchun chek matnini qayta yuklab berish"""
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


@router.get("/printers/installed", summary="Kompyuterga ulangan Xprinter/USB printerlar ro'yxati")
async def list_installed_printers(
    current_user: User = Depends(require_role("admin", "cashier", "waiter", "developer")),
):
    """Kompyuterdagi barcha drayveri o'rnatilgan printerlar"""
    printers = get_installed_printers()
    return {"printers": printers, "count": len(printers)}


@router.get("/printers/queue", summary="Printer qayta urinish navbati holati")
async def get_printer_queue_status(
    current_user: User = Depends(require_role("admin", "developer")),
):
    """Printer o'chiq bo'lganda navbatga tushgan cheklar ro'yxati va holati"""
    from app.core.printer_queue import printer_queue
    return printer_queue.get_status()


class CodepageTestRequest(BaseModel):
    printer_name: Optional[str] = None
    codepages: Optional[List[int]] = None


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


@router.get("/printers/scan-network", summary="Tarmoqdagi (LAN) printerlarni qidirish")
async def scan_lan_printers(
    current_user: User = Depends(require_role("admin", "developer")),
):
    """
    Lokal tarmoqni skanerlab, 9100-port ochiq qurilmalarni qaytaradi.
    LAN kabeli bilan ulangan termal printerning IP manzilini topish uchun.
    Taxminan 5-15 soniya vaqt oladi.
    """
    found = await asyncio.to_thread(scan_network_printers)
    return {"printers": found, "count": len(found)}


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


class PrinterTestPrintRequest(BaseModel):
    printer: str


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


@router.post("/{receipt_id}/print-usb", summary="Arxivdagi chekni to'g'ridan-to'g'ri USB Xprinter'ga yuborish")
async def print_receipt_usb(
    receipt_id: int,
    printer_name: Optional[str] = Query(None, description="Printer nomi (masalan: Xprinter)"),
    db: AsyncSession = Depends(get_db, scope="function"),
    current_user: User = Depends(require_role("admin")),
    idempotency: IdempotencyHandler = Depends(get_idempotency_handler),
):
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

    set_res = await db.execute(
        select(RestaurantSettings).where(RestaurantSettings.restaurant_id == r.restaurant_id)
    )
    settings = set_res.scalar_one_or_none()
    popts = printer_options(settings)

    target_printer = (printer_name or (getattr(settings, "printer_customer_name", None) if settings else None) or "XP-Q80A").strip()
    if r.print_document:
        popts['print_document'] = r.print_document

    ticket_type = "bill"
    if r.receipt_type == "kitchen":
        ticket_type = "kitchen"
    elif r.receipt_type in ("x_report", "z_report"):
        ticket_type = "kassa"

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


@router.get("/{receipt_id}/pdf", summary="Arxivlangan kassa chekining PDF faylini yuklab olish")
async def get_receipt_pdf(
    receipt_id: int,
    db: AsyncSession = Depends(get_db, scope="function"),
    current_user: User = Depends(require_role("admin")),
):
    """Kassa to'lov chekining serverda saqlangan PDF nusxasini qaytaradi"""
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



@router.post("/print-raw-usb", summary="Ixtiyoriy chek matnini to'g'ridan-to'g'ri USB Xprinter'ga chop etish")
async def print_raw_usb(
    payload: DirectPrintRequest,
    db: AsyncSession = Depends(get_db, scope="function"),
    current_user: User = Depends(require_role("admin", "developer")),
    idempotency: IdempotencyHandler = Depends(get_idempotency_handler),
):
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
    start_today_utc, _ = uz_day_bounds_utc()
    opened_at = prev_shift.closed_at if prev_shift else start_today_utc
    now_dt = datetime.now(timezone.utc)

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
                        "message": f"Diqqat! Hozirda {open_orders_count} ta stolda to'lanmagan buyurtmalar mavjud. Smenani yopishdan oldin ushbu hisoblarni yoping yoki 'force_close=True' parametri bilan tasdiqlang.",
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
        )
    )
    orders = orders_res.scalars().all()

    total_orders = len(orders)
    from app.core.deposits import extra_cash_in_range
    deposit_cash, debt_collections = await extra_cash_in_range(db, restaurant_id, opened_at, now_dt)
    if close_shift and prev_shift and not orders and not deposit_cash and not debt_collections:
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

        if o.waiter_id:
            w_id = o.waiter_id
            if w_id not in waiter_map:
                waiter_map[w_id] = {
                    "waiter_id": w_id,
                    "name": o.waiter.full_name if o.waiter else f"Ofitsiant #{w_id}",
                    "sales": 0.0,
                    "orders_count": 0,
                    "earning": 0.0,
                }
            waiter_map[w_id]["sales"] += o.total or 0.0
            waiter_map[w_id]["orders_count"] += 1
            waiter_map[w_id]["earning"] += o.waiter_share_amount or 0.0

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
        from app.core.audit import log_audit_event
        await log_audit_event(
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
            },
        )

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
    start_today_utc, _ = uz_day_bounds_utc()
    opened_at = prev_shift.closed_at if prev_shift else start_today_utc
    now_dt = datetime.now(timezone.utc)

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

        if o.waiter_id:
            w_id = o.waiter_id
            if w_id not in waiter_map:
                waiter_map[w_id] = {
                    "waiter_id": w_id,
                    "name": o.waiter.full_name if o.waiter else f"Ofitsiant #{w_id}",
                    "sales": 0.0,
                    "orders_count": 0,
                    "earning": 0.0,
                }
            waiter_map[w_id]["sales"] += o.total or 0.0
            waiter_map[w_id]["orders_count"] += 1
            waiter_map[w_id]["earning"] += o.waiter_share_amount or 0.0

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


@router.get("/shift-reports/all", response_model=List[ShiftReportResponse], summary="Barcha smena hisobotlari")
async def list_shift_reports(
    restaurant_id: int,
    db: AsyncSession = Depends(get_db, scope="function"),
    current_user: User = Depends(require_role("admin", "developer")),
):
    result = await db.execute(
        select(ShiftReport)
        .where(ShiftReport.restaurant_id == restaurant_id)
        .order_by(ShiftReport.created_at.desc())
        .limit(30)
    )
    return result.scalars().all()


@router.post("/shift-reports/{report_id}/print-usb", summary="Smena hisobotini to'g'ridan-to'g'ri USB printerga qayta chop etish")
async def print_shift_report_usb(
    report_id: int,
    db: AsyncSession = Depends(get_db, scope="function"),
    current_user: User = Depends(require_role("admin", "developer")),
):
    """Tanlangan smena hisobotini Xprinter orqali qayta chop etish."""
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
