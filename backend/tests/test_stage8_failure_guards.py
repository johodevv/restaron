from datetime import datetime, timezone, timedelta
import pytest
from fastapi import HTTPException
from app.core import disk_utils
from app.core.database import AsyncSessionLocal
from app.models import PrintJob
from test_audit_regressions import env


def test_unknown_disk_space_is_not_reported_as_unlimited_free_space(monkeypatch):
    def unavailable(path): raise PermissionError('synthetic disk probe failure')
    monkeypatch.setattr(disk_utils.shutil,'disk_usage',unavailable)
    with pytest.raises(HTTPException) as error:
        disk_utils.ensure_disk_space()
    assert error.value.status_code == 503


@pytest.mark.anyio
async def test_worker_start_keeps_recently_printed_old_jobs_and_unresolved_jobs(env, monkeypatch):
    rid,_,_ = env
    from app.core import printer_queue
    now = datetime.now(timezone.utc)
    old = now-timedelta(days=10)
    async with AsyncSessionLocal() as db:
        recent = PrintJob(restaurant_id=rid,printer_name='TEST',raw_text='recently recovered',
                         status='done',created_at=old,printed_at=now)
        expired = PrintJob(restaurant_id=rid,printer_name='TEST',raw_text='old completed',
                          status='done',created_at=old,printed_at=old)
        uncertain = PrintJob(restaurant_id=rid,printer_name='TEST',raw_text='unknown delivery',
                            status='printing',created_at=old)
        db.add_all([recent,expired,uncertain]); await db.commit()
        identities = recent.id,expired.id,uncertain.id
    # Run only startup recovery, without sending any physical jobs.
    monkeypatch.setattr(printer_queue,'_running',False)
    await printer_queue._worker_loop()
    async with AsyncSessionLocal() as db:
        assert await db.get(PrintJob,identities[0]) is not None
        assert await db.get(PrintJob,identities[1]) is None
        assert (await db.get(PrintJob,identities[2])).status == 'uncertain'
