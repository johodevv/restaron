"""Guests scanning a locked table's QR code must not hold database connections while queued."""
import asyncio
from unittest.mock import AsyncMock
import pytest
from app.core import database
from app.core.config import settings
from test_audit_regressions import env
from app.core.database import AsyncSessionLocal, engine
from app.core.writer_gate import SQLiteWriterGate
from app.models.table import Table
from app.websockets.manager import manager

pytestmark = pytest.mark.anyio


async def test_guests_queued_to_unlock_a_table_hold_no_database_connection(env, monkeypatch):
    """More guests than pool connections queue behind a waiter's write; that writer must still connect."""
    rid, req, _ = env
    assert (await req('PATCH', f'/restaurants/{rid}/settings', {'direct_qr_access': False})).status_code == 200
    async with AsyncSessionLocal() as db:
        table = await db.get(Table, rid)
        table.is_unlocked, table.current_pin = False, None
        await db.commit()
    monkeypatch.setattr(manager, 'broadcast_to_roles', AsyncMock())
    gate = database._sqlite_write_gates.setdefault(asyncio.get_running_loop(), SQLiteWriterGate())
    await gate.acquire()  # a waiter's order holds the writer turn
    capacity = settings.SQLITE_POOL_SIZE + settings.SQLITE_MAX_OVERFLOW
    scans = [asyncio.create_task(req('GET', f'/tables/scan/qr-{rid}', role=None)) for _ in range(capacity + 2)]
    try:
        await asyncio.sleep(0.5)  # every guest is now queued behind that writer
        async with asyncio.timeout(5):
            async with engine.connect() as connection:
                assert (await connection.exec_driver_sql('SELECT 1')).scalar() == 1
    finally:
        gate.release()
    responses = await asyncio.wait_for(asyncio.gather(*scans), 60)
    assert [r.status_code for r in responses] == [200] * len(scans)
    # Each scan of a PIN-protected locked table issues a fresh PIN; none is returned to the guest.
    assert all(r.json().get('current_pin') is None and r.json()['is_unlocked'] is False for r in responses)
