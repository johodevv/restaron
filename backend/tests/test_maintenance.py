from datetime import datetime, timezone, timedelta
import json
import pytest
from sqlalchemy import select
from test_audit_regressions import env
from app.core.database import AsyncSessionLocal, engine
from app.core.maintenance import cleanup_technical_records
from app.models import PrintJob,Order
from app.models.token_revocation import TokenRevocation

pytestmark=pytest.mark.anyio


async def test_housekeeping_preserves_sales_and_unresolved_jobs(env):
    rid,_,create=env
    order=await create()
    now=datetime.now(timezone.utc);old=now-timedelta(days=10)
    async with AsyncSessionLocal() as db:
        for state in ['pending','printing','paused','uncertain','done']:
            db.add(PrintJob(restaurant_id=rid,order_id=order['id'],printer_name='TEST',raw_text='test',status=state,created_at=old))
        db.add(TokenRevocation(jti='expired',expires_at=now.timestamp()-10))
        db.add(TokenRevocation(jti='valid',expires_at=now.timestamp()+100))
        await db.commit()
    await cleanup_technical_records(now)
    async with AsyncSessionLocal() as db:
        assert set((await db.scalars(select(PrintJob.status))).all())=={'pending','printing','paused','uncertain'}
        assert await db.get(Order,order['id']) is not None
        assert await db.get(TokenRevocation,'expired') is None
        assert await db.get(TokenRevocation,'valid') is not None


@pytest.mark.sqlite_only
async def test_hourly_database_and_daily_full_recovery_bundle_are_verifiable(env,tmp_path,monkeypatch):
    rid,_,create=env
    await create()
    from app.core import maintenance
    from app.core.config import settings
    from tools.recovery_bundle import verify_bundle
    backup=tmp_path/'backups'
    monkeypatch.setenv('BACKUP_DIR',str(backup))
    monkeypatch.delenv('BACKUP_EXTRA_DIR',raising=False)
    monkeypatch.setenv('SQLITE_DB_PATH',str(engine.url.database))
    media=tmp_path/'media';media.mkdir();(media/'dish.jpg').write_bytes(b'dish')
    monkeypatch.setattr(settings,'UPLOAD_DIR',str(media))
    # Isolate private settings/receipt sources as well as the database.
    backend=tmp_path/'backend';backend.mkdir();(backend/'.env').write_text('TEST_ONLY=1')
    monkeypatch.setattr(maintenance,'BACKEND_DIR',str(backend))
    maintenance.backup_cycle()
    bundle=next(backup.glob('full_*'))
    external=tmp_path/'external'
    (external/bundle.name).mkdir(parents=True)
    (external/bundle.name/'database.db').write_bytes(b'interrupted copy')
    monkeypatch.setenv('BACKUP_EXTRA_DIR',str(external))
    incomplete=backup/'full_29990101T000000000000Z';incomplete.mkdir()
    maintenance.backup_cycle()
    bundles=[p for p in backup.glob('full_*') if (p/'manifest.json').exists()]
    assert len(bundles)==1
    verified=verify_bundle(bundles[0])
    assert verified['baseline']['tables']['orders']['rows']==1
    assert (bundles[0]/'uploads/dish.jpg').read_bytes()==b'dish'
    assert verify_bundle(external/bundle.name)==verified
    assert incomplete.is_dir()  # Incomplete evidence is preserved, not purged.
    assert len(list(backup.glob('restaron_*.db')))==2


async def test_health_separates_readiness_from_printer_degradation(env):
    rid,req,_=env
    async with AsyncSessionLocal() as db:
        db.add(PrintJob(restaurant_id=rid,printer_name='TEST',raw_text='test',status='paused'))
        await db.commit()
    from httpx import AsyncClient,ASGITransport
    from app.main import app
    async with AsyncClient(transport=ASGITransport(app=app),base_url='http://test') as client:
        status=(await client.get('/health')).json()
        assert status['ready'] is True and status['status']=='degraded_printer'
        assert status['printer_queue']['paused']==1
        from app.core.database import engine
        assert status['database']['engine'] == engine.url.get_backend_name()
        assert set(status['database']) == {'engine', 'status', 'latency_ms'}
        assert (await client.get('/health/live')).json()=={'status':'alive'}
