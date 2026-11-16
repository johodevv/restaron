import copy
from fastapi import HTTPException
from sqlalchemy import select
from pydantic import BaseModel
from typing import List, Optional, Literal
from app.core.transactions import lock_rows
from app.models.order import Order, OrderStatus
from app.models.user import UserRole
from app.models.print_job import PrintJob
from app.core.printer_service import format_kitchen_ticket, format_pre_check
from app.core.printer_queue import enqueue_print_job, get_printer_key, OPEN_PRINT_STATES
from app.core.receipt_styles import ReceiptAppearance, ReceiptDocument

"""
Cheklar Arxivi (3 yilgacha saqlash) va Smena Hisobotlari (X/Z Report) API
Xprinter uchun chek formatlash va qayta chop etish
"""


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


def sample_ticket(kind, layout, paper_width=80, header='Dunyo Choyxonasi', footer=None, sample_fee=12, **kwargs):
    items = [dict(name="Qo'y kabob", quantity=2, unit_price=32000, total_price=64000),
             dict(name='Kola', size='1.5 L', quantity=1, unit_price=15000, total_price=15000),
             dict(name='Non', quantity=4, unit_price=2000, total_price=8000)]
    if kind == 'kitchen':
        return format_kitchen_ticket(hall_name='Zal', room_name=None, table_number=1,
            waiter_name='Namuna ofitsiant', items=items, notice='СИНОВ',
            order_number='SINOV', kitchen_note='Piyozsiz', paper_width=paper_width, layout=layout, **kwargs)
    return format_pre_check(restaurant_name=header, address='Xiva', phone='+998 90 000 00 00',
        table_name='Zal #1', waiter_name='Namuna ofitsiant', order_number='SINOV', items=items,
        subtotal=87000, service_fee_percent=sample_fee, service_fee_amount=round(87000 * sample_fee / 100, 2), discount=0, total=round(87000 * (1 + sample_fee / 100), 2),
        footer_text=footer, paper_width=paper_width, layout=layout, **kwargs)
