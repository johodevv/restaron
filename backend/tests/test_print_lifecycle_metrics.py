import pytest
from unittest.mock import patch
from test_audit_regressions import env
from app.core.database import AsyncSessionLocal
from app.core import print_telemetry as metrics
from app.core.printer_queue import _execute_print_job
from app.models import PrintJob

pytestmark = pytest.mark.anyio


async def test_transport_and_completion_metrics_describe_durable_state(env):
    rid,_,_=env
    metrics.events.clear()
    async with AsyncSessionLocal() as db:
        job=PrintJob(restaurant_id=rid,printer_name='MOCK',raw_text='PRIVATE-RECEIPT')
        db.add(job)
        await db.flush()
        assert not metrics.events  # flush is not a durable enqueue
        identity=job.id
        await db.commit()
    async def transport(**kwargs):
        phases=[e['phase'] for e in metrics.events if e['job_id']==identity]
        assert phases==['enqueue_commit','claim_commit','transport_start']
        async with AsyncSessionLocal() as db:
            assert (await db.get(PrintJob,identity)).status=='printing'
        return {'success':True}
    with patch('app.core.printer_service.async_print_to_windows_printer',new=transport):
        await _execute_print_job(identity)
    phases=[e for e in metrics.events if e['job_id']==identity]
    assert [e['phase'] for e in phases]==['enqueue_commit','claim_commit','transport_start','transport_end','completion_commit']
    assert [e['monotonic_seconds'] for e in phases]==sorted(e['monotonic_seconds'] for e in phases)
    assert 'PRIVATE' not in str(phases)
    async with AsyncSessionLocal() as db:
        assert (await db.get(PrintJob,identity)).status=='done'


async def test_rolled_back_savepoint_never_records_durable_enqueue(env):
    rid,_,_=env
    metrics.events.clear()
    async with AsyncSessionLocal() as db:
        first=PrintJob(restaurant_id=rid,printer_name='MOCK',raw_text='outer')
        db.add(first); await db.flush()
        with pytest.raises(RuntimeError):
            async with db.begin_nested():
                db.add(PrintJob(restaurant_id=rid,printer_name='MOCK',raw_text='rolled back'))
                await db.flush()
                raise RuntimeError('rollback savepoint')
        assert not metrics.events
        await db.commit()
    assert [(e['job_id'],e['phase']) for e in metrics.events]==[(first.id,'enqueue_commit')]
