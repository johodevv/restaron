"""Query budgets plus durability, replay and station invariants on isolated data."""
import importlib
import json
from datetime import datetime, timezone
import pytest
from sqlalchemy import event, func, select
from sqlalchemy.orm import Session

from app.core.database import AsyncSessionLocal, engine
from app.core.idempotency import IdempotencyHandler
from app.models import PrintJob, ReceiptArchive, OrderItem
from app.models.idempotency import IdempotencyKey
from test_audit_regressions import env

pytestmark = pytest.mark.anyio


async def test_new_reservation_needs_no_separate_read_and_still_rolls_back(env):
    rid, _, _ = env
    operations = []
    def capture(conn, cursor, statement, parameters, context, executemany):
        operations.append(statement.lstrip().split()[0].upper())
    async with AsyncSessionLocal() as db:
        event.listen(engine.sync_engine, 'before_cursor_execute', capture)
        try:
            handler = IdempotencyHandler('query-budget', '/test/checkout', db, 'synthetic-hash')
            assert await handler.get_cached_response(rid) is None
            assert handler.claimed and handler.record.id and handler.record.created_at
            assert handler.record.status_code == 102
            await handler.save_response(rid, {'total': 11000, 'when': datetime(2026, 11, 2, tzinfo=timezone.utc)})
        finally:
            event.remove(engine.sync_engine, 'before_cursor_execute', capture)
        await db.rollback()
    async with AsyncSessionLocal() as db:
        assert await db.scalar(select(func.count(IdempotencyKey.id))) == 0
    assert operations.count('INSERT') == 1
    assert operations.count('SELECT') == 0, operations


async def test_reserved_response_is_durable_and_hash_mismatch_is_rejected(env):
    from fastapi import HTTPException
    rid, _, _ = env
    async with AsyncSessionLocal() as db:
        handler = IdempotencyHandler('durable-replay', '/test/checkout', db, 'original-body')
        assert await handler.get_cached_response(rid) is None
        await handler.save_response(rid, {'total': 11000, 'paid': True})
        await db.commit()
    async with AsyncSessionLocal() as db:
        replay = IdempotencyHandler('durable-replay', '/test/checkout', db, 'original-body')
        assert await replay.get_cached_response(rid) == {'total': 11000, 'paid': True}
        assert not replay.claimed
    async with AsyncSessionLocal() as db:
        mismatch = IdempotencyHandler('durable-replay', '/test/checkout', db, 'different-body')
        with pytest.raises(HTTPException) as error:
            await mismatch.get_cached_response(rid)
        assert error.value.status_code == 409
        assert await db.scalar(select(func.count(IdempotencyKey.id))) == 1


async def test_legacy_replay_does_not_create_another_reservation(env):
    rid, _, _ = env
    async with AsyncSessionLocal() as db:
        db.add(IdempotencyKey(key='legacy-key', user_id=rid, endpoint='/old/checkout',
            status_code=200, response_json=json.dumps({'paid': True}), request_hash='old-body'))
        await db.commit()
    async with AsyncSessionLocal() as db:
        handler = IdempotencyHandler('legacy-key', '/old/checkout', db, 'old-body')
        assert await handler.get_cached_response(rid) == {'paid': True}
        assert not handler.claimed
        assert await db.scalar(select(func.count(IdempotencyKey.id))) == 1


async def test_same_client_key_is_separate_for_user_and_endpoint(env):
    rid, _, _ = env
    async with AsyncSessionLocal() as db:
        for user, endpoint, value in [(rid, '/a', 'admin-a'), (rid+1, '/a', 'waiter-a'), (rid, '/b', 'admin-b')]:
            handler = IdempotencyHandler('shared-key', endpoint, db, 'same-body')
            assert await handler.get_cached_response(user) is None
            await handler.save_response(user, {'owner': value})
        await db.commit()
    async with AsyncSessionLocal() as db:
        for user, endpoint, value in [(rid, '/a', 'admin-a'), (rid+1, '/a', 'waiter-a'), (rid, '/b', 'admin-b')]:
            handler = IdempotencyHandler('shared-key', endpoint, db, 'same-body')
            assert await handler.get_cached_response(user) == {'owner': value}
        assert await db.scalar(select(func.count(IdempotencyKey.id))) == 3


async def test_pos_kitchen_reply_matches_saved_order_and_replays_without_new_tickets(env):
    rid, req, create = env
    order = await create(items=[{'menu_item_id': rid, 'quantity': 2}])
    path = f"/orders/{order['id']}/send-to-kitchen?pos=true"
    sent = await req('POST', path, {}, role='waiter', key='pos-send')
    assert sent.status_code == 200, sent.text
    reply = sent.json()
    assert reply['order']['items'][0]['sent_quantity'] == 2
    assert reply['order']['version'] == (await req('GET', f"/orders/{order['id']}", role='waiter')).json()['version']
    assert len(reply['tickets']) == 1 and reply['tickets'][0]['job_id']
    assert 'raw_text' not in reply['tickets'][0]
    replay = await req('POST', path, {}, role='waiter', key='pos-send')
    assert replay.json() == reply
    async with AsyncSessionLocal() as db:
        assert await db.scalar(select(func.count(PrintJob.id)).where(PrintJob.order_id == order['id'])) == 1
    added = await req('POST', f"/orders/{order['id']}/add-items",
                      {'items': [{'menu_item_id': rid, 'quantity': 1}]}, role='waiter')
    assert added.status_code == 200, added.text
    again = await req('POST', path, {}, role='waiter', key='pos-second-send')
    assert again.status_code == 200, again.text
    second = again.json()['order']
    assert second['version'] > added.json()['version']
    assert sum(item['sent_quantity'] for item in second['items']) == 3


async def test_three_station_tickets_share_one_flush_and_replay_once(env):
    rid, req, create = env
    order = await create(items=[{'menu_item_id': identity, 'quantity': 1} for identity in (rid, rid+2, rid+3)])
    job_batches = []
    def capture(session, flush_context, instances):
        jobs = [obj for obj in session.new if isinstance(obj, PrintJob)]
        if jobs:
            job_batches.append(len(jobs))
    event.listen(Session, 'before_flush', capture)
    try:
        response = await req('POST', f"/orders/{order['id']}/send-to-kitchen", {},
            role='waiter', key='three-stations')
    finally:
        event.remove(Session, 'before_flush', capture)
    assert response.status_code == 200, response.text
    tickets = response.json()['tickets']
    assert len(tickets) == 3 and all(ticket['job_id'] and ticket['queued'] for ticket in tickets)
    replay = await req('POST', f"/orders/{order['id']}/send-to-kitchen", {},
        role='waiter', key='three-stations')
    assert replay.status_code == 200 and replay.json() == response.json()
    async with AsyncSessionLocal() as db:
        jobs = (await db.scalars(select(PrintJob).where(PrintJob.order_id == order['id']))).all()
        assert {job.id for job in jobs} == {ticket['job_id'] for ticket in tickets}
        assert {job.printer_name for job in jobs} == {'192.0.2.10', '192.0.2.11', 'TEST-USB'}
        archives = (await db.scalars(select(ReceiptArchive).where(ReceiptArchive.order_id == order['id']))).all()
        assert {job.id: job.options['archive_id'] for job in jobs} == {
            archive.kitchen_dispatch['job_id']: archive.id for archive in archives}
        assert len(archives) == 3
        assert list((await db.scalars(select(OrderItem.sent_quantity).where(OrderItem.order_id == order['id']))).all()) == [1, 1, 1]
    assert job_batches == [3], job_batches


async def test_failed_last_station_rolls_back_jobs_snapshots_and_replay_key(env, monkeypatch):
    orders = importlib.import_module('app.services.order_kitchen')
    rid, req, create = env
    order = await create(items=[{'menu_item_id': identity, 'quantity': 1} for identity in (rid, rid+2, rid+3)])
    original = orders.enqueue_print_job
    calls = 0
    async def fail_last(*args, **kwargs):
        nonlocal calls
        calls += 1
        if calls == 3:
            raise RuntimeError('Synthetic last-station failure')
        return await original(*args, **kwargs)
    with monkeypatch.context() as patch:
        patch.setattr(orders, 'enqueue_print_job', fail_last)
        with pytest.raises(RuntimeError, match='Synthetic last-station failure'):
            await req('POST', f"/orders/{order['id']}/send-to-kitchen", {},
                role='waiter', key='recover-last-station')
    async with AsyncSessionLocal() as db:
        assert await db.scalar(select(func.count(PrintJob.id))) == 0
        assert await db.scalar(select(func.count(ReceiptArchive.id))) == 0
        assert await db.scalar(select(func.count(IdempotencyKey.id))) == 0
        assert list((await db.scalars(select(OrderItem.sent_quantity).where(OrderItem.order_id == order['id']))).all()) == [0, 0, 0]
    retry = await req('POST', f"/orders/{order['id']}/send-to-kitchen", {},
        role='waiter', key='recover-last-station')
    assert retry.status_code == 200 and len(retry.json()['tickets']) == 3, retry.text
    async with AsyncSessionLocal() as db:
        assert await db.scalar(select(func.count(PrintJob.id))) == 3
        assert await db.scalar(select(func.count(ReceiptArchive.id))) == 3


async def test_in_progress_reservation_cannot_be_replayed_as_success(env):
    from fastapi import HTTPException
    rid, _, _ = env
    async with AsyncSessionLocal() as db:
        handler = IdempotencyHandler('pending-key', '/test/checkout', db, 'same-body')
        assert await handler.get_cached_response(rid) is None
        await db.commit()
    async with AsyncSessionLocal() as db:
        replay = IdempotencyHandler('pending-key', '/test/checkout', db, 'same-body')
        with pytest.raises(HTTPException) as error:
            await replay.get_cached_response(rid)
        assert error.value.status_code == 409 and not replay.claimed


async def test_table_list_reuses_account_waiter_name_without_second_user_read(env):
    import re
    rid, req, create = env
    await create()
    user_reads = []
    def capture(conn, cursor, statement, parameters, context, executemany):
        if re.search(r'\bFROM users\b', statement):
            user_reads.append(1)
    event.listen(engine.sync_engine, 'before_cursor_execute', capture)
    try:
        response = await req('GET', f'/tables/?restaurant_id={rid}')
    finally:
        event.remove(engine.sync_engine, 'before_cursor_execute', capture)
    assert response.status_code == 200, response.text
    table = next(row for row in response.json() if row['id'] == rid)
    assert table['assigned_waiter_id'] == rid+1
    assert table['assigned_waiter_name'] == 'Audit waiter'
    # Authentication still reads the current user; the joined account name
    # must not trigger another standalone users lookup.
    assert len(user_reads) == 1


@pytest.mark.parametrize('expired', [False, True])
async def test_table_name_fallback_handles_an_empty_claim_and_its_expiry(env, expired):
    from datetime import timedelta
    from app.models import Table, User
    rid, req, _ = env
    async with AsyncSessionLocal() as db:
        db.add(User(id=rid+9, username=f'claim-only-{rid}', full_name='Claim-only waiter',
            role='waiter', restaurant_id=rid, hashed_password='unused', is_active=True, is_approved=True))
        await db.flush()
        table = await db.get(Table, rid)
        table.assigned_waiter_id = rid+9
        table.assignment_expires_at = datetime.now(timezone.utc) + timedelta(seconds=-60 if expired else 60)
        await db.commit()
    response = await req('GET', f'/tables/?restaurant_id={rid}')
    assert response.status_code == 200, response.text
    table = next(row for row in response.json() if row['id'] == rid)
    assert table['assigned_waiter_id'] == (None if expired else rid+9)
    assert table['assigned_waiter_name'] == (None if expired else 'Claim-only waiter')
