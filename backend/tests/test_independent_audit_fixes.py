"""Audit regressions: isolated database and mocked printer transport only."""
import importlib
import asyncio
import sqlite3
import sys
from contextlib import closing
from datetime import datetime, timezone
from types import SimpleNamespace
import pytest
from sqlalchemy import select, func
from test_audit_regressions import env
from app.core.database import AsyncSessionLocal
from app.models import PrintJob

pytestmark = pytest.mark.anyio


@pytest.mark.parametrize('role', ['waiter', 'cashier', 'chef'])
@pytest.mark.parametrize('text', ['changed kitchen text\n', '', '   '])
async def test_raw_diagnostics_are_admin_only(env, role, text):
    rid, req, _ = env
    response = await req('POST', '/receipts/print-raw-usb',
        {'restaurant_id': rid, 'text': text, 'sample_receipt': not text.strip()}, role)
    assert response.status_code == 403, response.text
    async with AsyncSessionLocal() as db:
        assert await db.scalar(select(func.count(PrintJob.id))) == 0


@pytest.mark.parametrize('accepted', [0, 41, None])
async def test_short_spooler_write_stays_uncertain_without_retry(env, monkeypatch, accepted):
    from app.core import printer_service as service
    from app.core.printer_queue import _execute_print_job
    rid, _, _ = env
    writes = []
    spooler = SimpleNamespace(OpenPrinter=lambda _: 1, StartDocPrinter=lambda *a: 1,
        StartPagePrinter=lambda *a: None, EndPagePrinter=lambda *a: None,
        EndDocPrinter=lambda *a: None, ClosePrinter=lambda *a: None,
        WritePrinter=lambda handle, data: (writes.append(data), accepted)[1])
    monkeypatch.setitem(sys.modules, 'win32print', spooler)
    monkeypatch.setattr(service.platform, 'system', lambda: 'Windows')
    monkeypatch.setattr(service, 'check_usb_printer_status', lambda _: {'state': 'ready'})
    monkeypatch.setattr(service, 'build_escpos_payload', lambda *a, **k: b'x'*42)
    async with AsyncSessionLocal() as db:
        job = PrintJob(restaurant_id=rid, printer_name='AUDIT MOCK USB', raw_text='test')
        db.add(job); await db.commit(); identity = job.id
    await _execute_print_job(identity)
    await _execute_print_job(identity)
    async with AsyncSessionLocal() as db:
        job = await db.get(PrintJob, identity)
        assert job.status == 'uncertain' and job.printed_at is None
        assert job.last_error
    assert len(writes) == 1


@pytest.mark.parametrize('limit,offset', [(-1,0), (0,0), (201,0), (10,-1)])
async def test_receipt_pagination_rejects_unbounded_values(env, limit, offset):
    rid, req, _ = env
    result = await req('GET', f'/receipts/?restaurant_id={rid}&limit={limit}&offset={offset}')
    assert result.status_code == 422


async def test_never_backed_up_is_visible(tmp_path, monkeypatch):
    from app.core import maintenance
    monkeypatch.setenv('BACKUP_DIR', str(tmp_path))
    monkeypatch.setattr(maintenance, 'backup_state', {key: None for key in maintenance.backup_state})
    state = maintenance.backup_status(datetime.now(timezone.utc))
    assert state['status'] == 'missing' and state['stale']


@pytest.mark.parametrize('module', ['backup_db', 'restore_db'])
async def test_standalone_helpers_reject_fk_orphans(tmp_path, module):
    helper = importlib.import_module('tools.'+module)
    path = tmp_path/'orphan.db'
    with closing(sqlite3.connect(path)) as db:
        db.executescript('CREATE TABLE parent(id INTEGER PRIMARY KEY);'
            'CREATE TABLE child(id INTEGER PRIMARY KEY,pid INTEGER REFERENCES parent(id));'
            'INSERT INTO child VALUES(1,999);')
        db.commit()
        assert db.execute('PRAGMA integrity_check').fetchone()[0] == 'ok'
    assert not helper.check_sqlite_integrity(str(path))


async def test_bcrypt_never_silently_truncates():
    from app.core.security import get_password_hash, verify_password
    password = 'a'*72
    hashed = get_password_hash(password)
    assert verify_password(password, hashed)
    assert not verify_password(password+'different', hashed)
    with pytest.raises(ValueError): get_password_hash(password+'too-long')


@pytest.mark.parametrize('password', ['a'*73, 'я'*37, '🙂'*19])
async def test_long_passwords_are_rejected_at_api_boundary(env, password):
    rid, req, _ = env
    result = await req('POST', '/users/', {'username': 'bounded-password', 'full_name': 'Test waiter',
        'password': password, 'restaurant_id': rid, 'role': 'waiter'})
    assert result.status_code == 422
    reset = await req('PATCH', f'/users/{rid+1}/password', {'new_password': password})
    assert reset.status_code == 422
    login = await req('POST', '/auth/login', {'username': 'test', 'password': password}, role=None)
    assert login.status_code == 422


async def test_snapshot_remains_restorable_during_image_compression(tmp_path, monkeypatch):
    from tools import recovery_bundle as recovery
    from app.core.config import settings
    import rasm_siqish as compressor
    database = tmp_path/'source.db'
    uploads = tmp_path/'uploads'; uploads.mkdir()
    original = uploads/'dish.png'; original.write_bytes(b'original image'*100)
    with closing(sqlite3.connect(database)) as db:
        db.executescript("CREATE TABLE menu_items(id INTEGER PRIMARY KEY,image_url TEXT);"
            "INSERT INTO menu_items VALUES(1,'/uploads/dish.png');")
        db.commit()
    monkeypatch.setattr(settings, 'UPLOAD_DIR', str(uploads))
    monkeypatch.setattr(settings, 'DATABASE_URL', 'sqlite+aiosqlite:///'+database.as_posix())
    monkeypatch.setattr(compressor, 'already_compressed', lambda *a: False)
    monkeypatch.setattr(compressor, 'compress_image_bytes', lambda *a, **k: (b'compressed', 'jpg'))
    monkeypatch.setattr(compressor, 'SKIP_IF_UNDER_BYTES', 0)
    monkeypatch.setattr(sys, 'argv', ['rasm_siqish.py'])
    inventory = recovery.database_inventory
    compressed = False
    def interleave(path, *args, **kwargs):
        nonlocal compressed
        result = inventory(path, *args, **kwargs)
        if not compressed:
            compressed = True
            assert compressor.main() == 0
        return result
    monkeypatch.setattr(recovery, 'database_inventory', interleave)
    bundle = recovery.create_bundle(database, tmp_path/'bundle', {'uploads': uploads})
    restored = recovery.restore_isolated(bundle, tmp_path/'restored')
    assert (restored/'uploads/dish.png').read_bytes() == b'original image'*100
    assert original.exists()


async def test_bundle_rejects_missing_referenced_image(tmp_path):
    from tools import recovery_bundle as recovery
    database = tmp_path/'source.db'; uploads = tmp_path/'uploads'; uploads.mkdir()
    with closing(sqlite3.connect(database)) as db:
        db.executescript("CREATE TABLE menu_items(id INTEGER PRIMARY KEY,image_url TEXT);"
            "INSERT INTO menu_items VALUES(1,'/uploads/missing.png');")
        db.commit()
    with pytest.raises((ValueError, FileNotFoundError)):
        recovery.create_bundle(database, tmp_path/'bundle', {'uploads': uploads})


async def test_committed_order_notice_does_not_hold_next_writer(env, monkeypatch):
    from app.websockets.manager import manager
    rid, req, _ = env
    notifying, resume = asyncio.Event(), asyncio.Event()
    async def blocked_notice(restaurant_id, roles, message):
        if message.get('type') == 'new_order' and message.get('table_id') == rid:
            notifying.set()
            await resume.wait()
    monkeypatch.setattr(manager, 'broadcast_to_roles', blocked_notice)
    first = asyncio.create_task(req('POST', '/orders/waiter-create', {'restaurant_id': rid,
        'table_id': rid, 'items': [{'menu_item_id': rid, 'quantity': 1}]}, 'waiter'))
    try:
        await asyncio.wait_for(notifying.wait(), 3)
        second = await asyncio.wait_for(req('POST', '/orders/waiter-create', {'restaurant_id': rid,
            'table_id': rid+1, 'items': [{'menu_item_id': rid, 'quantity': 1}]}, 'waiter'), 3)
        assert second.status_code == 201, second.text
    finally:
        resume.set()
        result = await first
    assert result.status_code == 201


@pytest.mark.sqlite_only
async def test_uncommitted_writer_cannot_release_its_gate():
    from app.core.database import get_db, release_committed_writer
    from starlette.requests import Request
    request = Request({'type': 'http', 'method': 'POST', 'path': '/isolated-test', 'headers': [], 'query_string': b''})
    dependency = get_db(request)
    session = await anext(dependency)
    try:
        with pytest.raises(RuntimeError, match='uncommitted'):
            release_committed_writer(session)
    finally:
        await dependency.aclose()


async def test_enqueued_ticket_metadata_needs_no_readback_and_rolls_back(env):
    from sqlalchemy import event
    from app.core.database import engine
    from app.core.printer_queue import enqueue_print_job
    rid, _, _ = env
    statements = []
    def capture(conn, cursor, statement, parameters, context, executemany):
        statements.append(statement.lstrip().split()[0].upper())
    async with AsyncSessionLocal() as db:
        event.listen(engine.sync_engine, 'before_cursor_execute', capture)
        try:
            jobs = [await enqueue_print_job(db, restaurant_id=rid,
                printer_name=f'ISOLATED-{station}', raw_text=f'Ticket {station}',
                options={'copies': 1}) for station in range(3)]
            metadata = [(job.id, job.created_at, job.next_attempt_at, job.status,
                job.attempts, job.alerted, job.options) for job in jobs]
        finally:
            event.remove(engine.sync_engine, 'before_cursor_execute', capture)
        await db.rollback()
    assert all(identity and created and due and status == 'pending' and attempts == 0
        and alerted is False and options == {'copies': 1}
        for identity, created, due, status, attempts, alerted, options in metadata)
    async with AsyncSessionLocal() as db:
        assert await db.scalar(select(func.count(PrintJob.id))) == 0
    assert statements.count('INSERT') == 3
    assert statements.count('SELECT') == 0, statements


@pytest.mark.parametrize('role', ['waiter', 'cashier', 'chef', None])
async def test_receipt_archive_is_admin_only_on_every_entry(env, role):
    from app.models import ReceiptArchive
    rid, req, _ = env
    async with AsyncSessionLocal() as db:
        archive = ReceiptArchive(restaurant_id=rid, receipt_number='PRIVATE-ARCHIVE',
            receipt_type='final_bill', raw_text='PRIVATE RECEIPT CONTENT', items_json=[])
        db.add(archive)
        await db.commit()
        identity = archive.id
    for method, path in [('GET', f'/receipts/?restaurant_id={rid}'),
        ('GET', f'/receipts/{identity}'), ('GET', f'/receipts/{identity}/pdf'),
        ('POST', f'/receipts/{identity}/reprint'), ('POST', f'/receipts/{identity}/print-usb')]:
        result = await req(method, path, role=role)
        assert result.status_code == (401 if role is None else 403), (role, path, result.text)
        assert 'PRIVATE RECEIPT CONTENT' not in result.text
    async with AsyncSessionLocal() as db:
        assert await db.scalar(select(func.count(PrintJob.id))) == 0


async def test_admin_archive_access_preserves_restaurant_scope(env):
    from app.models import ReceiptArchive
    rid, req, _ = env
    async with AsyncSessionLocal() as db:
        own = ReceiptArchive(restaurant_id=rid, receipt_number='OWN', raw_text='Own receipt', items_json=[])
        other = ReceiptArchive(restaurant_id=rid+1, receipt_number='OTHER', raw_text='Other receipt', items_json=[])
        db.add_all([own, other])
        await db.commit()
        own_id, other_id = own.id, other.id
    rows = await req('GET', f'/receipts/?restaurant_id={rid}')
    assert rows.status_code == 200 and [row['id'] for row in rows.json()] == [own_id]
    assert (await req('GET', f'/receipts/?restaurant_id={rid+1}')).json() == []
    assert (await req('GET', f'/receipts/{own_id}')).status_code == 200
    assert (await req('POST', f'/receipts/{own_id}/reprint')).json()['raw_text'] == 'Own receipt'
    for method, suffix in [('GET', ''), ('GET', '/pdf'), ('POST', '/reprint'), ('POST', '/print-usb')]:
        assert (await req(method, f'/receipts/{other_id}{suffix}')).status_code == 404


async def test_developer_role_has_no_archive_exception(env):
    from app.models import User
    from app.core.security import create_access_token
    from app.main import app
    from httpx import AsyncClient, ASGITransport
    rid, _, _ = env
    async with AsyncSessionLocal() as db:
        db.add(User(id=rid+8, username=f'archive-developer-{rid}', full_name='Test developer',
            role='developer', restaurant_id=rid, hashed_password='unused', is_active=True, is_approved=True))
        await db.commit()
    token = create_access_token({'sub': str(rid+8), 'role': 'developer'})
    async with AsyncClient(transport=ASGITransport(app=app), base_url='http://regression',
            headers={'Authorization': 'Bearer '+token}) as client:
        for method, path in [('GET', f'/receipts/?restaurant_id={rid}'),
            ('GET', '/receipts/1'), ('GET', '/receipts/1/pdf'),
            ('POST', '/receipts/1/reprint'), ('POST', '/receipts/1/print-usb')]:
            result = await client.request(method, '/api/v1'+path)
            assert result.status_code == 403, (path, result.text)


async def test_cashier_checkout_and_live_shift_work_without_archive_access(env):
    from app.models import ReceiptArchive
    rid, req, create = env
    order = await create()
    paid = await req('POST', f"/orders/{order['id']}/checkout",
        {'payment_method': 'cash', 'print_receipt': True}, role='cashier', key='cashier-no-archive')
    assert paid.status_code == 200 and paid.json()['payment_status'] == 'paid', paid.text
    assert paid.json()['print_job_id']
    shift = await req('GET', f'/receipts/shift-report/current?restaurant_id={rid}', role='cashier')
    assert shift.status_code == 200, shift.text
    assert (await req('GET', f'/receipts/?restaurant_id={rid}', role='cashier')).status_code == 403
    async with AsyncSessionLocal() as db:
        assert await db.scalar(select(func.count(ReceiptArchive.id)).where(
            ReceiptArchive.order_id == order['id'], ReceiptArchive.receipt_type == 'final_bill')) == 1
