from contextlib import closing
from pathlib import Path
import sqlite3
import pytest
from test_audit_regressions import env
from app.core.database import engine,AsyncSessionLocal
from app.models import PrintJob
from tools.cancel_confirmed_test_prints import cancel_confirmed

pytestmark=[pytest.mark.anyio, pytest.mark.sqlite_only]  # a repair tool for the SQLite file


async def snapshot_jobs(env,tmp_path,state='pending'):
    rid,_,create=env
    order=await create()
    async with AsyncSessionLocal() as db:
        job=PrintJob(restaurant_id=rid,order_id=order['id'],printer_name='TEST',raw_text='test',status=state)
        db.add(job);await db.commit();jid=job.id
    snapshot=tmp_path/'before.db'
    with closing(sqlite3.connect(engine.url.database)) as src,closing(sqlite3.connect(snapshot)) as dst:src.backup(dst)
    return Path(engine.url.database),snapshot,jid


async def test_only_snapshot_jobs_are_cancelled_and_sales_are_preserved(env,tmp_path):
    database,snapshot,jid=await snapshot_jobs(env,tmp_path)
    rid,_,_=env
    async with AsyncSessionLocal() as db:
        db.add(PrintJob(restaurant_id=rid,printer_name='TEST',raw_text='new',status='pending'));await db.commit()
    result=cancel_confirmed(database,snapshot,'Operator confirms original receipts are tests',apply=True,backup_dir=tmp_path/'zaxira')
    assert result['cancelled_count']==1 and not result['in_flight_ids']
    with closing(sqlite3.connect(database)) as db:
        assert db.execute('SELECT count(*) FROM orders').fetchone()[0]==1
        assert db.execute('SELECT status FROM print_jobs WHERE id=?',(jid,)).fetchone()[0]=='cancelled'
        assert db.execute("SELECT count(*) FROM print_jobs WHERE status='pending'").fetchone()[0]==1
        assert db.execute("SELECT count(*) FROM audit_logs WHERE action='confirmed_test_print_cancelled'").fetchone()[0]==1
    cancel_confirmed(database,snapshot,'Operator confirms original receipts are tests',apply=True,backup_dir=tmp_path/'zaxira')
    with closing(sqlite3.connect(database)) as db:
        assert db.execute("SELECT count(*) FROM audit_logs WHERE action='confirmed_test_print_cancelled'").fetchone()[0]==1


async def test_changed_job_is_refused_without_mutation(env,tmp_path):
    database,snapshot,jid=await snapshot_jobs(env,tmp_path)
    with closing(sqlite3.connect(database)) as db:
        db.execute('UPDATE print_jobs SET raw_text=? WHERE id=?',('changed',jid));db.commit()
    with pytest.raises(ValueError,match='changed'):
        cancel_confirmed(database,snapshot,'Operator confirms original receipts are tests',apply=True,backup_dir=tmp_path/'zaxira')
    assert not (tmp_path/'zaxira').exists()


async def test_in_flight_job_is_never_force_cancelled(env,tmp_path):
    database,snapshot,jid=await snapshot_jobs(env,tmp_path,'printing')
    result=cancel_confirmed(database,snapshot,'Operator confirms original receipts are tests',apply=True,settle_seconds=0,backup_dir=tmp_path/'zaxira')
    assert result['in_flight_ids']==[jid] and result['cancelled_count']==0
    with closing(sqlite3.connect(database)) as db:
        assert db.execute('SELECT status FROM print_jobs WHERE id=?',(jid,)).fetchone()[0]=='printing'
