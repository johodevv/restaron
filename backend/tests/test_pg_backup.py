"""P2: PostgreSQL backups are proven by a restore into a throwaway database."""
from contextlib import closing
from datetime import datetime, timedelta
import json
from pathlib import Path

import pytest

from test_audit_regressions import env
from app.core.database import engine
from app.core.config import settings
from tools import pg_backup
from tools.backup_db import clean_retention_backups

pytestmark = pytest.mark.anyio


def _tools_available():
    try:
        pg_backup.find_tool('pg_dump')
        pg_backup.find_tool('pg_restore')
        return True
    except pg_backup.BackupError:
        return False


postgres = pytest.mark.skipif(engine.dialect.name != 'postgresql' or not _tools_available(),
                              reason='PostgreSQL server and pg_dump/pg_restore')


def databases(pattern):
    conn = pg_backup.connection_settings(settings.DATABASE_URL)
    with closing(pg_backup.connect(conn, 'postgres')) as admin, admin.cursor() as cursor:
        cursor.execute('SELECT datname FROM pg_database WHERE datname LIKE %s', (pattern,))
        return sorted(row[0] for row in cursor.fetchall())


@postgres
async def test_hourly_dump_is_restored_and_matches_its_snapshot(env, tmp_path):
    rid, req, create = env
    order = await create(items=[{'menu_item_id': rid, 'quantity': 2}])
    dump = pg_backup.hourly(settings.DATABASE_URL, tmp_path)
    data = pg_backup.read_sidecar(dump)
    assert data['verified_at'] and data['sha256'] == pg_backup.sha256(dump)
    tables = data['baseline']['tables']
    assert tables['orders']['rows'] == 1 and tables['order_items']['rows'] == 1
    assert pg_backup.FILENAME_REGEX.match(dump.name)
    # The throwaway database is gone; no password ended up in the description.
    assert databases('%\\_verify\\_%') == []
    password = pg_backup.connection_settings(settings.DATABASE_URL)['password']
    assert not password or password not in pg_backup.sidecar_path(dump).read_text(encoding='utf-8')
    assert [row[0] for row in pg_backup.list_dumps(tmp_path)] == [dump.name]
    assert order['subtotal'] == 20000


@postgres
async def test_changed_dump_bytes_are_refused(env, tmp_path):
    dump = pg_backup.hourly(settings.DATABASE_URL, tmp_path)
    content = bytearray(dump.read_bytes())
    content[len(content) // 2] ^= 0xFF
    dump.write_bytes(bytes(content))
    with pytest.raises(pg_backup.BackupError, match='checksum'):
        pg_backup.verify_dump(settings.DATABASE_URL, dump)
    assert not pg_backup.removable(dump)


@postgres
async def test_a_dump_that_restores_differently_is_kept_as_failed(env, tmp_path, monkeypatch):
    monkeypatch.setattr(pg_backup, 'restore_into', lambda *args: {'engine': 'postgresql', 'tables': {}, 'media': []})
    with pytest.raises(pg_backup.BackupError, match='differ'):
        pg_backup.hourly(settings.DATABASE_URL, tmp_path)
    names = sorted(p.name for p in tmp_path.glob('*restaron_*'))
    assert len(names) == 2 and all(name.startswith('XATO_restaron_') for name in names)
    assert pg_backup.list_dumps(tmp_path) == []


@postgres
async def test_backup_cycle_on_postgres_makes_hourly_dump_bundle_and_extra_copy(env, tmp_path, monkeypatch):
    rid, req, create = env
    await create()
    from app.core import maintenance
    from tools.recovery_bundle import verify_bundle, restore_isolated
    backup, external = tmp_path / 'backups', tmp_path / 'external'
    monkeypatch.setenv('BACKUP_DIR', str(backup))
    monkeypatch.setenv('BACKUP_EXTRA_DIR', str(external))
    media = tmp_path / 'media'
    (media / 'menu').mkdir(parents=True)
    (media / 'menu' / 'dish.jpg').write_bytes(b'dish')
    monkeypatch.setattr(settings, 'UPLOAD_DIR', str(media))
    backend = tmp_path / 'backend'
    backend.mkdir()
    (backend / '.env').write_text('TEST_ONLY=1')
    monkeypatch.setattr(maintenance, 'BACKEND_DIR', str(backend))
    from app.core.database import AsyncSessionLocal
    from app.models import MenuItem
    async with AsyncSessionLocal() as db:
        (await db.get(MenuItem, rid)).image_url = '/uploads/menu/dish.jpg'
        await db.commit()
    maintenance.backup_cycle()
    assert maintenance.backup_status()['status'] == 'current'
    dumps = pg_backup.list_dumps(backup)
    assert len(dumps) == 1 and dumps[0][4]
    copy = external / dumps[0][0]
    assert pg_backup.check_file(copy)['sha256'] == pg_backup.check_file(dumps[0][1])['sha256']
    bundle = next(backup.glob('full_*'))
    manifest = verify_bundle(bundle)
    assert manifest['baseline']['tables']['orders']['rows'] == 1
    assert manifest['baseline']['media'] == ['/uploads/menu/dish.jpg']
    assert (bundle / 'database.dump').read_bytes() == dumps[0][1].read_bytes()
    restored = restore_isolated(bundle, tmp_path / 'restored')
    assert (restored / 'uploads/menu/dish.jpg').read_bytes() == b'dish'
    # A bundle whose snapshot points to a missing picture is not a backup.
    (bundle / 'uploads/menu/dish.jpg').unlink()
    with pytest.raises((ValueError, OSError)):
        verify_bundle(bundle)


@postgres
async def test_restore_replaces_a_database_and_keeps_the_previous_one(env, tmp_path):
    rid, req, create = env
    await create()
    dump = pg_backup.hourly(settings.DATABASE_URL, tmp_path)
    from sqlalchemy.engine import make_url
    stamp = datetime.now().strftime('%H%M%S%f')
    name = f'restaron_p2_live_{stamp}'
    url = make_url(settings.DATABASE_URL).set(database=name)
    conn = pg_backup.connection_settings(url)
    kept = None
    try:
        pg_backup.restore_into(url, dump, name)
        with closing(pg_backup.connect(conn)) as live:
            with live.cursor() as cursor:
                cursor.execute('DELETE FROM order_items')
            live.commit()
            # Still connected: a restore would pull the database from under the server.
            with pytest.raises(pg_backup.BackupError, match="to'xtating"):
                pg_backup.restore_live(url, dump, stamp='busy')
        kept = pg_backup.restore_live(url, dump, stamp=stamp)
        with closing(pg_backup.connect(conn)) as live, live.cursor() as cursor:
            assert pg_backup.inventory(cursor) == pg_backup.read_sidecar(dump)['baseline']
        with closing(pg_backup.connect(conn, kept)) as previous, previous.cursor() as cursor:
            cursor.execute('SELECT count(*) FROM order_items')
            assert cursor.fetchone()[0] == 0
        assert databases('%\\_restore\\_%') == []
    finally:
        for database in (name, kept, f'restaron_p2_live_{stamp}'[:30] + '_restore_busy'):
            if database:
                pg_backup._drop_database(conn, database)


def _fake_dump(directory, when, content=b'dump'):
    dump = Path(directory) / f"restaron_{when.strftime('%Y%m%d_%H%M_%S%f')}.dump"
    dump.write_bytes(content)
    pg_backup.write_sidecar(dump, {'version': 1, 'created_at': when.isoformat(), 'dump': dump.name,
        'sha256': pg_backup.sha256(dump), 'baseline': {'engine': 'postgresql', 'tables': {}, 'media': []},
        'verified_at': when.isoformat()})
    return dump


def test_dump_retention_keeps_recent_and_daily_and_never_deletes_a_changed_file(tmp_path):
    now = datetime(2026, 12, 5, 12, 0)
    recent = [_fake_dump(tmp_path, now - timedelta(hours=h)) for h in (1, 30)]
    same_day = [_fake_dump(tmp_path, now - timedelta(days=5, hours=h)) for h in (1, 3)]
    expired = _fake_dump(tmp_path, now - timedelta(days=20))
    damaged = _fake_dump(tmp_path, now - timedelta(days=21, hours=1))
    damaged.write_bytes(b'changed later')
    unrelated = tmp_path / 'restaron_20260101_0000.db'
    unrelated.write_bytes(b'sqlite file')
    clean_retention_backups(str(tmp_path), now, pattern=pg_backup.FILENAME_REGEX,
                            verify=pg_backup.removable, remove=pg_backup.remove)
    remaining = {p.name for p in tmp_path.iterdir()}
    for dump in recent + [same_day[0]]:
        assert dump.name in remaining and pg_backup.sidecar_path(dump).name in remaining
    assert same_day[1].name not in remaining and pg_backup.sidecar_path(same_day[1]).name not in remaining
    assert expired.name not in remaining and pg_backup.sidecar_path(expired).name not in remaining
    assert damaged.name in remaining and unrelated.name in remaining
    assert json.loads(pg_backup.sidecar_path(recent[0]).read_text(encoding='utf-8'))['version'] == 1
