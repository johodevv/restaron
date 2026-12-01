"""Request-scoped receipts operations. HTTP dependencies are resolved by the router."""
import copy
from datetime import datetime, timezone
from fastapi import HTTPException
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from typing import Optional, Literal
from app.core.idempotency import IdempotencyHandler
from app.core.kitchen_history import acknowledge_kitchen_archive, RETRY_HEADER
from app.models.order import Order
from app.models.restaurant import RestaurantSettings
from app.models.user import User, UserRole
from app.models.print_job import PrintJob
from app.core.printer_queue import wake_printer_worker
from app.services.receipts_support import (
    _queue_kitchen_reprint,
)


class PrintJobService:
    def __init__(self, db: AsyncSession):
        self.db = db

    async def reprint_kitchen_job(
        self,
        job_id: int,
        current_user: User = None,
        idempotency: IdempotencyHandler = None,
    ):
        db = self.db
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

    async def get_print_jobs_summary(self, restaurant_id: Optional[int]=None, current_user: User=None):
        """
        Printer bo'yicha:
        - pending_count: kutayotgan yoki chop etilayotgan ishlar soni
        - oldest_age_seconds: eng eski kutayotgan ishning yoshi (soniyada)
        - last_error: oxirgi yuz bergan xatolik matni
        """
        db = self.db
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

    async def resolve_print_job(
        self,
        job_id: int,
        action: Literal['printed', 'retry', 'fulfilled'],
        reason: Optional[str] = None,
        user = None,
    ):
        db = self.db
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
            # Only an uncertain ticket may already be on paper. A paused one never
            # reached the printer; a repeat header would make the kitchen discard it.
            if previous_status == 'uncertain' and not job.raw_text.startswith(RETRY_HEADER):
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

    async def get_print_jobs_by_ids(self, ids: str=..., current_user: User=None):
        """
        Berilgan ID lar bo'yicha chop etish ishlarining status va attempts ma'lumotlari.
        """
        db = self.db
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
