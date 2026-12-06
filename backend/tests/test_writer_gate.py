import asyncio
import pytest
from app.core.writer_gate import SQLiteWriterGate

pytestmark=pytest.mark.anyio


async def test_short_print_writes_jump_backlog_but_pos_is_not_starved():
    gate=SQLiteWriterGate(priority_burst=4)
    await gate.acquire()
    order=[]
    async def write(name,priority=False):
        await gate.acquire(priority=priority)
        try:
            order.append(name)
            await asyncio.sleep(0)
        finally:gate.release()
    normal=[asyncio.create_task(write('pos'+str(i))) for i in range(3)]
    await asyncio.sleep(0)
    prints=[asyncio.create_task(write('print'+str(i),True)) for i in range(10)]
    await asyncio.sleep(0)
    gate.release()
    await asyncio.gather(*normal,*prints)
    assert order==['print0','print1','print2','print3','pos0','print4','print5','print6','print7','pos1','print8','print9','pos2']
    assert not gate.locked()


@pytest.mark.parametrize('after_handoff',[False,True])
async def test_cancelled_writer_does_not_lose_or_duplicate_ownership(after_handoff):
    gate=SQLiteWriterGate()
    await gate.acquire()
    task=asyncio.create_task(gate.acquire(priority=True))
    await asyncio.sleep(0)
    if after_handoff:gate.release()
    task.cancel()
    with pytest.raises(asyncio.CancelledError):await task
    if not after_handoff:gate.release()
    assert not gate.locked()
    await asyncio.wait_for(gate.acquire(),timeout=1)
    assert gate.locked()
    gate.release()


@pytest.mark.sqlite_only
async def test_failed_session_releases_priority_gate_and_preserves_database():
    from sqlalchemy import text
    from app.core.database import write_session,AsyncSessionLocal
    with pytest.raises(RuntimeError):
        async with write_session(priority=True) as session:
            await session.execute(text('CREATE TABLE gate_rollback_probe(id INTEGER)'))
            raise RuntimeError('simulated rollback')
    async with write_session() as session:
        assert await session.scalar(text('SELECT 1'))==1
    async with AsyncSessionLocal() as session:
        assert await session.scalar(text("SELECT COUNT(*) FROM sqlite_master WHERE name='gate_rollback_probe'"))==0
