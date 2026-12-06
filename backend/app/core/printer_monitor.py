"""Background printer status check (AliPos: every 15 s) and the admin panel's view of it.

Only printers configured in restaurant settings are asked. A printer busy with a ticket
is skipped for that round, so the check never opens a second connection mid-ticket.
State changes are pushed to admins and cashiers over the websocket.
"""
import asyncio
import logging
from typing import Dict, List, Optional, Tuple

from sqlalchemy import select

from app.core.printer_status import book, probe, snapshot

logger = logging.getLogger(__name__)

SLOTS = (
    ('customer', 'Kassa / Mijoz cheki', 'printer_customer_name'),
    ('kitchen1', '1-Oshxona', 'printer_kitchen1_name'),
    ('kitchen2', '2-Oshxona', 'printer_kitchen2_name'),
    ('bar', 'Bar', 'printer_bar_name'),
)
USB_STATES = {'ok': 'ok', 'paper_out': 'paper_out', 'cover_open': 'cover_open',
              'offline': 'offline', 'error': 'printer_error'}

_task: Optional[asyncio.Task] = None


def printer_key(target: str) -> str:
    from app.core.printer_queue import get_printer_key
    return get_printer_key(target)


def slots_of(settings) -> List[Tuple[str, str, str]]:
    """(slot, label, target) for every slot that names a printer."""
    rows = []
    for slot, label, field in SLOTS:
        target = (getattr(settings, field, None) or '').strip()
        if target:
            rows.append((slot, label, target))
    return rows


def check_now(target: str, with_model: bool = False, wait: float = 0.0) -> Optional[dict]:
    """Ask one printer now; None when it is busy with a ticket and `wait` ran out."""
    from app.core.printer_service import detect_transport, check_usb_printer_status
    key = printer_key(target)
    if detect_transport(target) != 'lan':
        usb = check_usb_printer_status(target)
        status = snapshot(USB_STATES.get(usb.get('state'), 'driver'), target=target,
                          transport='usb', supports_status=None, latency_ms=None,
                          spooler_detail=usb.get('detail'))
        book.record(key, status)
        return status
    lock = book.lock(key)
    acquired = lock.acquire(timeout=wait) if wait else lock.acquire(blocking=False)
    if not acquired:
        return None
    try:
        status = {**probe(target, timeout=0.8 if with_model else 0.5, with_model=with_model), 'transport': 'lan'}
    finally:
        lock.release()
    book.record(key, status)
    return status


def view(target: Optional[str]) -> dict:
    """What the panel shows for a configured target (nothing asked over the network)."""
    from app.core.printer_service import detect_transport
    if not target:
        return snapshot('unknown', target=None, transport=None, configured=False)
    status = book.get(printer_key(target))
    if status is None:
        transport = detect_transport(target)
        return snapshot('unknown' if transport == 'lan' else 'driver', target=target, transport=transport)
    return status


async def _targets() -> Dict[str, List[int]]:
    from app.core.database import AsyncSessionLocal
    from app.models.restaurant import RestaurantSettings
    targets: Dict[str, List[int]] = {}
    async with AsyncSessionLocal() as db:
        for settings in (await db.scalars(select(RestaurantSettings))).all():
            for _, _, target in slots_of(settings):
                targets.setdefault(target, []).append(settings.restaurant_id)
    return targets


async def poll_once() -> None:
    from app.websockets.manager import manager
    for target, restaurants in (await _targets()).items():
        previous = book.get(printer_key(target))
        status = await asyncio.to_thread(check_now, target)
        if status is None:
            continue
        from app.core import cluster
        await cluster.publish('printer_status', {'key': printer_key(target), 'status': status})
        if previous is None or previous.get('state') != status.get('state'):
            for restaurant_id in set(restaurants):
                await manager.broadcast_to_roles(restaurant_id, ['admin', 'cashier', 'developer'],
                                                 {'type': 'printer_status', 'printer': target, 'status': status})


async def _loop(interval: int) -> None:
    while True:
        try:
            await poll_once()
        except asyncio.CancelledError:
            raise
        except Exception as error:  # a failed round must not stop later ones
            logger.warning(f"Printer holatini tekshirishda xatolik: {error}")
        await asyncio.sleep(interval)


def start_printer_monitor() -> None:
    global _task
    from app.core.config import settings
    if settings.PRINTER_STATUS_POLL_SECONDS <= 0 or (_task and not _task.done()):
        return
    _task = asyncio.create_task(_loop(settings.PRINTER_STATUS_POLL_SECONDS))


async def stop_printer_monitor() -> None:
    global _task
    if _task:
        _task.cancel()
        try:
            await _task
        except asyncio.CancelledError:
            pass
        _task = None
