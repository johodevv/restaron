from datetime import datetime, timezone, timedelta
from unittest.mock import AsyncMock, patch
import pytest
from sqlalchemy import select, func
from test_audit_regressions import env
from app.core.database import AsyncSessionLocal
from app.core.printer_queue import eligible_print_jobs, _execute_print_job
from app.models import PrintJob

pytestmark = pytest.mark.anyio


@pytest.mark.parametrize('state', ['pending', 'printing'])
@pytest.mark.parametrize('names', [('192.0.2.1', '192.0.2.1:09100'), ('POSPrinter', 'posprinter')])
async def test_physical_printer_fifo_blocks_alias_and_allows_other_printers(env, state, names):
    rid, _, _ = env
    now = datetime.now(timezone.utc)
    async with AsyncSessionLocal() as db:
        first = PrintJob(restaurant_id=rid, printer_name=names[0], raw_text='original',
            status=state, next_attempt_at=now+timedelta(seconds=30))
        db.add(first);await db.flush()
        db.add(PrintJob(restaurant_id=rid, printer_name=names[1], raw_text='later',
            status='pending', next_attempt_at=now))
        other = PrintJob(restaurant_id=rid, printer_name='OTHER', raw_text='other',
            status='pending', next_attempt_at=now)
        db.add(other);await db.commit()
        assert [j.id for j in await eligible_print_jobs(db,now)] == [other.id]
        first.status='done';await db.commit()
        assert len(await eligible_print_jobs(db,now)) == 2


@pytest.mark.parametrize('state', ['uncertain', 'paused'])
@pytest.mark.parametrize('names', [('192.0.2.1', '192.0.2.1:09100'), ('POSPrinter', 'posprinter')])
async def test_operator_held_job_does_not_stop_later_tickets_for_its_printer(env, state, names):
    rid, _, _ = env
    now = datetime.now(timezone.utc)
    async with AsyncSessionLocal() as db:
        held = PrintJob(restaurant_id=rid, printer_name=names[0], raw_text='held',
            status=state, next_attempt_at=now)
        db.add(held);await db.flush()
        later = PrintJob(restaurant_id=rid, printer_name=names[1], raw_text='later',
            status='pending', next_attempt_at=now)
        db.add(later);await db.commit()
        assert [j.id for j in await eligible_print_jobs(db,now)] == [later.id]
        assert (await db.get(PrintJob, held.id)).status == state


async def test_undelivered_recent_ticket_keeps_retrying_and_alerts_once(env):
    rid, req, _ = env
    async with AsyncSessionLocal() as db:
        job=PrintJob(restaurant_id=rid,printer_name='OFFLINE',raw_text='test',status='pending')
        db.add(job);await db.commit();jid=job.id
    alerts=AsyncMock()
    with patch('app.core.printer_service.async_print_to_windows_printer',new=AsyncMock(
            return_value={'success':False,'error':'offline'})) as printer, \
            patch('app.websockets.manager.manager.broadcast_to_roles',new=alerts):
        for _ in range(7):await _execute_print_job(jid)
        assert printer.await_count==7
    assert [c.kwargs['message']['type'] for c in alerts.await_args_list]==['print_alert']
    async with AsyncSessionLocal() as db:
        job=await db.get(PrintJob,jid)
        assert job.status=='pending' and job.attempts==7 and job.alerted
        delay=(job.next_attempt_at-datetime.now(timezone.utc)).total_seconds()
        assert 0 < delay <= 15
    ok=AsyncMock()
    with patch('app.core.printer_service.async_print_to_windows_printer',new=AsyncMock(return_value={'success':True})), \
            patch('app.websockets.manager.manager.broadcast_to_roles',new=ok):
        await _execute_print_job(jid)
    async with AsyncSessionLocal() as db:
        job=await db.get(PrintJob,jid)
        assert job.status=='done' and not job.raw_text.startswith('*** TAKROR')
    assert ok.await_args.kwargs['message']['type']=='print_ok'


async def test_old_undelivered_ticket_waits_for_operator_and_retries_without_repeat_header(env):
    rid, req, _ = env
    async with AsyncSessionLocal() as db:
        job=PrintJob(restaurant_id=rid,printer_name='OFFLINE',raw_text='test',status='pending',
                     created_at=datetime.now(timezone.utc)-timedelta(minutes=11))
        db.add(job);await db.commit();jid=job.id
    with patch('app.core.printer_service.async_print_to_windows_printer',new=AsyncMock(
            return_value={'success':False,'error':'offline'})) as printer:
        for _ in range(3):await _execute_print_job(jid)
        assert printer.await_count==1
    async with AsyncSessionLocal() as db:
        job=await db.get(PrintJob,jid)
        assert job.status=='paused' and job.attempts==1 and job.alerted and '10 daqiqadan' in job.last_error
    summary=(await req('GET','/receipts/print-jobs/summary')).json()
    assert summary[0]['paused_ids']==[jid]
    assert (await req('POST',f'/receipts/print-jobs/{jid}/resolve?action=printed')).status_code==409
    assert (await req('POST',f'/receipts/print-jobs/{jid}/resolve?action=retry')).status_code==200
    with patch('app.core.printer_service.async_print_to_windows_printer',new=AsyncMock(return_value={'success':True})) as printer:
        await _execute_print_job(jid)
        assert printer.await_args.kwargs['raw_text']=='test'
    async with AsyncSessionLocal() as db:assert (await db.get(PrintJob,jid)).status=='done'


async def test_bar_has_only_original_job_after_cancellation(env):
    rid,req,create=env
    await req('PATCH',f'/restaurants/{rid}/settings',{'printer_bar_name':'BAR-ONLY'})
    order=await create([{'menu_item_id':rid+3,'quantity':1}])
    sent=await req('POST',f"/orders/{order['id']}/send-to-kitchen",{})
    assert sent.json()['tickets'][0]['printer_name']=='BAR-ONLY'
    result=await req('DELETE',f"/orders/{order['id']}/items/{order['items'][0]['id']}")
    assert result.status_code==200,result.text
    async with AsyncSessionLocal() as db:
        jobs=(await db.scalars(select(PrintJob).where(PrintJob.order_id==order['id']))).all()
        assert len(jobs)==1 and jobs[0].printer_name=='BAR-ONLY' and jobs[0].ticket_type != 'cancel'


async def test_checkout_reports_missing_printer_and_replay_does_not_duplicate(env):
    rid,req,create=env
    order=await create()
    await req('PATCH',f'/restaurants/{rid}/settings',{'printer_customer_name':''})
    path=f"/orders/{order['id']}/checkout"
    first=await req('POST',path,{'print_receipt':True},key='checkout-print-error')
    assert first.status_code==200,first.text
    assert first.json()['payment_status']=='paid'
    assert first.json()['print_status']=='error' and first.json()['print_error']
    assert first.json()['print_job_id'] is None
    again=await req('POST',path,{'print_receipt':True},key='checkout-print-error')
    assert again.json()==first.json()
    async with AsyncSessionLocal() as db:
        assert await db.scalar(select(func.count(PrintJob.id)).where(PrintJob.ticket_type=='kassa'))==0
