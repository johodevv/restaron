"""
RestAron — Printer Retry Queue (Chop etish navbati va qayta urinish)
Printer o'chiq, kabeli uzilgan yoki tarmoqda bo'lmaganda cheklarni yo'qotmasdan
ma'lumotlar bazasida (print_jobs jadvali) xavfsiz navbatga oladi va printer qayta
ulanganda avtomatik ravishda chop etadi. Server o'chib-yonsa ham navbat yo'qolmaydi!
"""
import asyncio
import time
import uuid
import logging
from datetime import datetime, timezone, timedelta
from typing import Optional, Dict, Any, List, Set
from dataclasses import dataclass, field

from sqlalchemy import select, update, delete, func, or_
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.print_job import PrintJob
from app.core.print_telemetry import record as record_print_phase

logger = logging.getLogger("printer_queue")

# ─── Zudlik bilan uyg'otish hodisasi va holatlar ─────────────────────
_wake_event: Optional[asyncio.Event] = None
_worker_task: Optional[asyncio.Task] = None
_running: bool = False

# Printer bo'yicha alohida lock'lar va faol vazifalar
_printer_locks: Dict[str, asyncio.Lock] = {}
_busy_printers: Set[str] = set()
_active_job_ids: Set[int] = set()
_running_tasks: Set[asyncio.Task] = set()
_unrecorded_deliveries: Set[int] = set()
ALERT_AFTER_ATTEMPTS = 5
RETRY_DELAY_CAP_SECONDS = 15
OPEN_PRINT_STATES = ('pending', 'printing', 'uncertain', 'paused')
# Only jobs the worker can still deliver hold a printer's FIFO position. An uncertain
# or paused job waits for an operator without holding back later tickets.
FIFO_BLOCKING_STATES = ('pending', 'printing')
TRANSPORT_OPTIONS = ('cut_paper', 'codepage', 'font_size', 'char_spacing', 'line_spacing', 'print_document')


async def eligible_print_jobs(session, now):
    """FIFO per physical printer, including aliases; operator-held jobs are skipped."""
    heads = select(func.min(PrintJob.id)).where(
        PrintJob.status.in_(FIFO_BLOCKING_STATES)).group_by(PrintJob.printer_name)
    # Scheduling needs metadata only. Ticket text/options can be large and are
    # loaded exactly once by the atomic claim, not at every worker wake-up.
    jobs = (await session.execute(select(PrintJob.id, PrintJob.printer_name,
        PrintJob.status, PrintJob.next_attempt_at).where(
        PrintJob.id.in_(heads)).order_by(PrintJob.id))).all()
    physical_heads = {}
    for job in jobs:
        physical_heads.setdefault(get_printer_key(job.printer_name), job)
    return [job for job in physical_heads.values()
            if job.status == 'pending' and job.next_attempt_at <= now][:50]


def get_wake_event() -> asyncio.Event:
    """Joriy event loop'ga mos asyncio.Event ni qaytaradi (loop o'zgarganda yangilanadi)"""
    global _wake_event
    try:
        loop = asyncio.get_running_loop()
    except RuntimeError:
        loop = None

    if _wake_event is None:
        _wake_event = asyncio.Event()
    elif loop is not None and getattr(_wake_event, "_loop", None) not in (None, loop):
        _wake_event = asyncio.Event()
    return _wake_event


def get_printer_key(printer_name: Optional[str]) -> str:
    """
    Printer uchun unikal lock kaliti:
    - LAN printer: 'ip:port' (masalan: 192.168.1.100:9100)
    - USB / Windows printer: printer nomi (masalan: XP-Q80A yoki __default__)
    """
    from app.core.printer_service import detect_transport
    raw = (printer_name or "").strip()
    if detect_transport(raw) == "lan":
        if ":" in raw:
            parts = raw.split(":")
            port = parts[1] if len(parts) > 1 and parts[1] else "9100"
            try:
                port = str(int(port))
            except ValueError:
                port = '9100'  # Matches the transport's legacy default fallback.
            return f"{parts[0]}:{port}"
        return f"{raw}:9100"
    return raw.casefold() if raw else "__default__"


def get_printer_lock(printer_key: str) -> asyncio.Lock:
    """Har bir printer uchun alohida asyncio.Lock (loop xavfsiz)"""
    try:
        loop = asyncio.get_running_loop()
    except RuntimeError:
        loop = None

    lock = _printer_locks.get(printer_key)
    if lock is None or (loop is not None and getattr(lock, "_loop", None) not in (None, loop)):
        lock = asyncio.Lock()
        _printer_locks[printer_key] = lock
    return lock


def wake_printer_worker():
    """Tranzaksiya commit qilingandan keyin workerni zudlik bilan uyg'otish"""
    # P5: the queue runs in the leader process only; others pass the wake-up on.
    from app.core import cluster
    if not cluster.is_leader():
        cluster.publish_soon('printer_wake', None)
        return
    get_wake_event().set()



async def enqueue_print_job(
    db: AsyncSession,
    *,
    restaurant_id: int,
    order_id: Optional[int] = None,
    ticket_type: str = "kitchen",
    printer_name: str,
    raw_text: str,
    options: Optional[Dict[str, Any]] = None,
    flush: bool = True,
) -> PrintJob:
    """
    Chop etish ishini berilgan sessiyaga qo'shadi va flush qiladi.
    DIQQAT: commit QILMAYDI, chaqiruvchi commit qilishi kerak!
    flush=False ishlatilsa, caller job.id ni o'qishdan oldin guruhni flush qiladi.
    Commit'dan keyin `wake_printer_worker()` chaqiriladi.
    """
    document = getattr(raw_text, 'print_document', None)
    if document:
        options = {**(options or {}), 'print_document': document}
    job = PrintJob(
        restaurant_id=restaurant_id,
        order_id=order_id,
        ticket_type=ticket_type,
        printer_name=printer_name or "",
        raw_text=raw_text or "",
        options=options,
        status="pending",
        attempts=0,
        next_attempt_at=datetime.now(timezone.utc),
        alerted=False,
    )
    db.add(job)
    if flush:
        await db.flush()
        # INSERT ... RETURNING supplies the id and server timestamp.
        # Keep the job in this transaction without an extra read per ticket.
    return job


async def _claim_in_transaction(session, job_ids):
    from app.models.order import Order
    order_exists = select(Order.id).where(
        Order.id == PrintJob.order_id,
        Order.restaurant_id == PrintJob.restaurant_id).exists()
    claimed = await session.execute(update(PrintJob).where(
        PrintJob.id.in_(job_ids), PrintJob.status == 'pending',
        or_(PrintJob.order_id.is_(None), order_exists)
    ).values(status='printing').returning(PrintJob))
    jobs = list(claimed.scalars())
    if len(jobs) != len(job_ids):
        # Only an invalid pending reference is quarantined. A competing
        # worker's printing/done/uncertain/paused job must remain untouched.
        await session.execute(update(PrintJob).where(
            PrintJob.id.in_(job_ids), PrintJob.status == 'pending',
            PrintJob.order_id.is_not(None), ~order_exists,
        ).values(status='uncertain', alerted=True,
            last_error='Eski printer vazifasining buyurtmasi topilmadi. Avtomatik chop etish to‘xtatildi.'
        ).returning(PrintJob.id))
    return jobs


async def _claim_print_jobs(job_ids):
    """Durably claim a bounded set of idle physical-printer heads in one commit."""
    from app.core.database import write_session
    job_ids = list(dict.fromkeys(job_ids))
    if not job_ids:
        return []
    async with write_session(priority=True) as session:
        jobs = await _claim_in_transaction(session, job_ids)
        # The claim and its order/restaurant check are durable before transport.
        await session.commit()
        for job in jobs:
            record_print_phase(job.id, 'claim_commit')
        return jobs


async def _execute_print_job(job_id: int, *, claimed_job=None, worker_claims=None):
    """Transport follows a durable claim; completion retains its own durable commit."""
    from app.core.database import write_session
    from app.core.printer_service import async_print_to_windows_printer
    from app.websockets.manager import manager as ws_manager
    if claimed_job is None:
        jobs = await _claim_print_jobs([job_id])
        if not jobs:
            return
        claimed_job = jobs[0]
    raw_text = claimed_job.raw_text
    printer_name = claimed_job.printer_name
    queued_options = claimed_job.options or {}
    options = {key: queued_options[key] for key in TRANSPORT_OPTIONS if key in queued_options}
    restaurant_id = claimed_job.restaurant_id
    already_alerted = claimed_job.alerted

    # 2. Chop etish
    record_print_phase(job_id, 'transport_start')
    try:
        res = await async_print_to_windows_printer(
            raw_text=raw_text,
            printer_name=printer_name,
            **options,
        )
        success = bool(res.get("success"))
        delivery_unknown = bool(res.get('delivery_unknown'))
        error_msg = res.get("error") if not success else None
    except Exception as e:
        success = False
        delivery_unknown = True
        error_msg = str(e)
    finally:
        record_print_phase(job_id, 'transport_end')

    # 3. Natijani qayd etish
    now = datetime.now(timezone.utc)
    should_send_alert = False
    should_send_ok = False
    pending_count = 0
    next_job = None

    async with write_session(priority=True) as session:
        if success:
            completed = await session.execute(update(PrintJob).where(
                PrintJob.id == job_id, PrintJob.status == 'printing'
            ).values(status='done', printed_at=now, last_error=None).returning(PrintJob.id))
            if completed.scalar_one_or_none() is None:
                await session.rollback()
                return
            from app.core.kitchen_history import acknowledge_kitchen_archive
            await acknowledge_kitchen_archive(session, job_id, queued_options)
            if worker_claims is not None and _running and not already_alerted:
                # Commit this delivery and reserve the next FIFO head together.
                # A pending retry, paused job, or alias with an older head still wins.
                ready = await eligible_print_jobs(session, datetime.now(timezone.utc))
                printer_key = get_printer_key(printer_name)
                next_id = next((row.id for row in ready if get_printer_key(row.printer_name) == printer_key), None)
                if next_id is not None:
                    claimed = await _claim_in_transaction(session, [next_id])
                    next_job = claimed[0] if claimed else None
                    if next_job is not None:
                        # A commit or session close may fail after the DB accepted it.
                        worker_claims.add(next_id)
            if already_alerted:
                should_send_ok = True
                logger.info(f"PrintJob #{job_id} muvaffaqiyatli chop etildi (alert holati yechildi)")
            else:
                logger.info(f"PrintJob #{job_id} muvaffaqiyatli chop etildi")
        else:
            job = await session.scalar(select(PrintJob).where(
                PrintJob.id == job_id, PrintJob.status == 'printing').with_for_update())
            if job is None:
                return
            if delivery_unknown:
                job.status = 'uncertain'
                job.last_error = 'Printerga uzatish natijasi noaniq. Chek chiqqanini tekshiring: ' + (error_msg or '')
                job.alerted = True
                should_send_alert = True
            else:
                # Nothing reached the printer, so a later attempt cannot duplicate paper.
                # Keep retrying a recent ticket; hold an old one for an operator decision.
                from app.core.config import settings as app_settings
                job.attempts += 1
                job.last_error = error_msg or "Chop etishda noma'lum xatolik"
                created = job.created_at or now
                if created.tzinfo is None:
                    created = created.replace(tzinfo=timezone.utc)
                max_age = app_settings.PRINT_AUTO_RETRY_MAX_AGE_MINUTES
                stale = now - created > timedelta(minutes=max_age)
                delay_sec = min(RETRY_DELAY_CAP_SECONDS, 2 ** min(job.attempts, 6))
                job.next_attempt_at = now + timedelta(seconds=delay_sec)
                job.status = 'paused' if stale else 'pending'
                if stale:
                    job.last_error = (f"Chek {max_age} daqiqadan beri printerga yetmadi. Oshxona bilan tekshirib, "
                                      f"qayta yuboring yoki qo‘lda bajarilganini belgilang. ({job.last_error})")
                logger.warning(
                    f"PrintJob #{job_id} xato berdi (attempts={job.attempts}, holat={job.status}, "
                    f"keyingi urinish: {delay_sec}s): {job.last_error}"
                )

                # Alert every affected staff role once, including the cashier at POS.
                if (stale or job.attempts >= ALERT_AFTER_ATTEMPTS) and not job.alerted:
                    job.alerted = True
                    should_send_alert = True
                    cnt_res = await session.execute(
                        select(func.count(PrintJob.id)).where(
                            PrintJob.restaurant_id == restaurant_id,
                            PrintJob.printer_name == printer_name,
                            PrintJob.status.in_(OPEN_PRINT_STATES),
                        )
                    )
                    pending_count = cnt_res.scalar() or 1

        await session.commit()
        record_print_phase(job_id, 'completion_commit')
        if next_job is not None:
            record_print_phase(next_job.id, 'claim_commit')

    # 4. WebSocket xabarlari
    try:
        if should_send_alert:
            await ws_manager.broadcast_to_roles(
                restaurant_id=restaurant_id,
                roles=["admin", "cashier", "waiter", "developer"],
                message={
                    "type": "print_alert",
                    "printer": printer_name,
                    "error": error_msg or "Chop etishda xatolik",
                    "pending_count": pending_count,
                },
            )
        elif should_send_ok:
            await ws_manager.broadcast_to_roles(
                restaurant_id=restaurant_id,
                roles=["admin", "cashier", "waiter", "developer"],
                message={
                    "type": "print_ok",
                    "printer": printer_name,
                },
            )
    except Exception as ws_err:
        logger.warning(f"PrintJob WebSocket xabarnomasida xatolik: {ws_err}")
    return next_job


async def _run_job_wrapper(job_id: int, printer_key: str, claimed_job=None):
    """Printerni bloklab ishni bajaradi, so'ngra qulfni bo'shatadi va navbatni uyg'otadi"""
    lock = get_printer_lock(printer_key)
    worker_claims = {job_id}
    try:
        async with lock:
            while True:
                following = await _execute_print_job(job_id, claimed_job=claimed_job, worker_claims=worker_claims)
                if following is None:
                    break
                _active_job_ids.discard(job_id)
                worker_claims.discard(job_id)
                claimed_job = following
                job_id = following.id
                _active_job_ids.add(job_id)
    except Exception as e:
        logger.error(f"Job #{job_id} ({printer_key}) bajarishda xatolik: {e}")
        _unrecorded_deliveries.update(worker_claims)
    finally:
        _busy_printers.discard(printer_key)
        _active_job_ids.discard(job_id)
        wake_printer_worker()


async def _recover_queue_on_startup():
    from app.core.database import AsyncSessionLocal

    async with AsyncSessionLocal() as session:
        await session.execute(
            update(PrintJob)
            .where(PrintJob.status == "printing")
            .values(status="uncertain", alerted=True,
                    last_error="Server chek uzatilayotganda to'xtagan. Chek chiqqanini tekshiring")
        )
        cutoff = datetime.now(timezone.utc) - timedelta(days=7)
        await session.execute(
            delete(PrintJob)
            .where(PrintJob.status == "done", func.coalesce(PrintJob.printed_at, PrintJob.created_at) < cutoff)
        )
        await session.commit()
    _unrecorded_deliveries.clear()


async def _worker_loop():
    """Asosiy fon vazifasi (worker)"""
    logger.info("Printer retry queue worker ishga tushdi")
    from app.core.database import AsyncSessionLocal

    # 5. Startda tozalash va tiklash
    while _running:
        try:
            await _recover_queue_on_startup()
            break
        except Exception as e:
            logger.error(f"Printer worker start tozalashda xatolik: {e}")
            await asyncio.sleep(2)

    wake_printer_worker()
    while _running:
        try:
            wake_evt = get_wake_event()
            try:
                await asyncio.wait_for(wake_evt.wait(), timeout=2.0)
            except asyncio.TimeoutError:
                pass
            finally:
                wake_evt.clear()

            if not _running:
                break

            # A failed completion commit must never trigger a second physical send.
            # Retry only the status update when the database becomes writable again.
            if _unrecorded_deliveries:
                from app.core.database import write_session
                interrupted = set(_unrecorded_deliveries)
                async with write_session(priority=True) as session:
                    await session.execute(update(PrintJob).where(
                        PrintJob.id.in_(interrupted), PrintJob.status == 'printing'
                    ).values(status='uncertain', alerted=True,
                             last_error="Chek natijasi saqlanmadi. Chop etilganini tekshiring"))
                    await session.commit()
                _unrecorded_deliveries.difference_update(interrupted)

            now = datetime.now(timezone.utc)
            async with AsyncSessionLocal() as session:
                ready_jobs = await eligible_print_jobs(session, now)

            if not ready_jobs:
                continue

            selected = {}
            for job in ready_jobs:
                if not _running:
                    break
                p_key = get_printer_key(job.printer_name)
                # Bir printerga bir vaqtda bitta ish, turli printerlar parallel
                if p_key in _busy_printers or job.id in _active_job_ids:
                    continue

                _busy_printers.add(p_key)
                _active_job_ids.add(job.id)
                selected[job.id] = p_key
                if len(selected) == 8:
                    break
            try:
                claimed = await _claim_print_jobs(selected)
            except BaseException:
                for identity, key in selected.items():
                    _busy_printers.discard(key)
                    _active_job_ids.discard(identity)
                raise
            claimed_ids = {job.id for job in claimed}
            for identity, key in selected.items():
                if identity not in claimed_ids:
                    _busy_printers.discard(key)
                    _active_job_ids.discard(identity)
            for job in claimed:
                p_key = selected[job.id]
                task = asyncio.create_task(_run_job_wrapper(job.id, p_key, job))
                _running_tasks.add(task)
                task.add_done_callback(_running_tasks.discard)

        except asyncio.CancelledError:
            break
        except Exception as e:
            logger.error(f"Printer worker siklida kutilmagan xatolik: {e}")
            await asyncio.sleep(2)


def start_printer_worker():
    """Worker taskni ishga tushirish"""
    global _worker_task, _running
    if _running and _worker_task and not _worker_task.done():
        return
    _running = True
    get_wake_event().clear()
    _worker_task = asyncio.create_task(_worker_loop())
    logger.info("Printer persistent worker muvaffaqiyatli boshlandi")


async def stop_printer_worker():
    """Workerni xavfsiz to'xtatish"""
    global _worker_task, _running
    _running = False
    get_wake_event().set()
    if _worker_task:
        _worker_task.cancel()
        try:
            await _worker_task
        except asyncio.CancelledError:
            pass
        _worker_task = None

    if _running_tasks:
        _, pending = await asyncio.wait(list(_running_tasks), timeout=5)
        for t in pending:
            t.cancel()
        await asyncio.gather(*pending, return_exceptions=True)
        _running_tasks.clear()

    logger.info("Printer persistent worker to'xtatildi")


# ─── Eski kodlar va sinovlar uchun moslik qatlami (Backward compatibility) ──
@dataclass
class PrintJobInMemory:
    id: str
    raw_text: str
    printer_name: Optional[str] = None
    cut_paper: bool = True
    kwargs: Dict[str, Any] = field(default_factory=dict)
    attempts: int = 0
    max_attempts: int = 5
    created_at: float = field(default_factory=time.time)
    last_attempt_at: Optional[float] = None
    last_error: Optional[str] = None
    status: str = "pending"

    def to_dict(self) -> Dict[str, Any]:
        return {
            "id": self.id,
            "printer_name": self.printer_name,
            "status": self.status,
            "attempts": self.attempts,
            "max_attempts": self.max_attempts,
            "created_at": self.created_at,
            "last_attempt_at": self.last_attempt_at,
            "last_error": self.last_error,
            "text_preview": (self.raw_text[:60] + "...") if len(self.raw_text) > 60 else self.raw_text,
        }


class PrinterRetryQueue:
    """Moslik uchun eski class"""
    def __init__(self, check_interval_seconds: int = 10):
        self._queue: Dict[str, PrintJobInMemory] = {}
        self._lock = asyncio.Lock()
        self.check_interval = check_interval_seconds

    def enqueue(
        self,
        raw_text: str,
        printer_name: Optional[str] = None,
        cut_paper: bool = True,
        max_attempts: int = 5,
        **kwargs,
    ) -> PrintJobInMemory:
        job = PrintJobInMemory(
            id=str(uuid.uuid4()),
            raw_text=raw_text,
            printer_name=printer_name,
            cut_paper=cut_paper,
            max_attempts=max_attempts,
            kwargs=kwargs,
            status="pending",
        )
        self._queue[job.id] = job
        return job

    def start_worker(self):
        start_printer_worker()

    async def stop_worker(self):
        await stop_printer_worker()

    def get_status(self) -> Dict[str, Any]:
        return {
            "queue_running": _running,
            "total_jobs": len(self._queue),
            "pending_count": sum(1 for j in self._queue.values() if j.status in ("pending", "retrying")),
            "failed_count": sum(1 for j in self._queue.values() if j.status == "failed"),
            "completed_count": sum(1 for j in self._queue.values() if j.status == "completed"),
            "jobs": [j.to_dict() for j in list(self._queue.values())[-20:]],
        }

    def clear(self):
        self._queue.clear()


# Global singleton nusxa (eski importlar uchun)
printer_queue = PrinterRetryQueue()


async def print_with_retry(
    raw_text: str,
    printer_name: Optional[str] = None,
    cut_paper: bool = True,
    **kwargs,
) -> Dict[str, Any]:
    """
    Chekni chop etishga urinadi.
    Mavjud funksiya nomi — 7B vazifagacha to'liq saqlanadi.
    """
    from app.core.printer_service import async_print_to_windows_printer

    res = await async_print_to_windows_printer(
        raw_text=raw_text,
        printer_name=printer_name,
        cut_paper=cut_paper,
        **kwargs,
    )
    if res.get("success"):
        return res

    job = printer_queue.enqueue(
        raw_text=raw_text,
        printer_name=printer_name,
        cut_paper=cut_paper,
        **kwargs,
    )
    job.last_error = res.get("error")

    return {
        "success": True,
        "queued": True,
        "job_id": job.id,
        "printer": printer_name,
        "warning": f"Printerga to'g'ridan-to'g'ri ulanib bo'lmadi ({res.get('error')}). Chek qayta urinish navbatiga olindi.",
    }
