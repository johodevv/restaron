from datetime import datetime
from pathlib import Path
import sqlite3
import pytest
from tools.backup_db import clean_retention_backups, create_sqlite_backup, sync_extra_directory


def test_retention_preserves_unverified_old_backup(tmp_path):
    damaged = tmp_path/'restaron_20260101_1200.db'
    damaged.write_bytes(b'important damaged evidence')
    kept, deleted = clean_retention_backups(str(tmp_path), datetime(2026,11,1))
    assert damaged.read_bytes() == b'important damaged evidence'
    assert damaged.name in kept and not deleted


def test_extra_inside_uploads_is_rejected_before_copying(tmp_path):
    backend = tmp_path/'backend'; backend.mkdir()
    uploads = backend/'uploads'; uploads.mkdir()
    backups = backend/'zaxira'; backups.mkdir()
    database = backups/'restaron_20261101_1200.db'
    with sqlite3.connect(database) as db: db.execute('CREATE TABLE test(id INTEGER)')
    extra = uploads/'recursive'
    assert not sync_extra_directory(str(database), str(backend), str(extra))
    assert not extra.exists()


def test_wal_backup_is_standalone_and_preserves_committed_wal_rows(tmp_path):
    original = tmp_path/'source.db'; backup = tmp_path/'backup.db'
    with sqlite3.connect(original) as db:
        db.execute('PRAGMA journal_mode=WAL')
        db.execute('CREATE TABLE sales(amount INTEGER)')
        db.execute('INSERT INTO sales VALUES(12345)'); db.commit()
        create_sqlite_backup(str(original), str(backup))
    with sqlite3.connect(backup) as db:
        assert db.execute('PRAGMA journal_mode').fetchone()[0] == 'delete'
        assert db.execute('SELECT SUM(amount) FROM sales').fetchone()[0] == 12345
    assert not Path(str(backup)+'-wal').exists()


def test_backup_status_survives_restart_and_reports_age_and_missing_independent_copy(tmp_path, monkeypatch):
    import json
    from datetime import timezone
    from app.core import maintenance
    monkeypatch.setenv('BACKUP_DIR',str(tmp_path))
    monkeypatch.setenv('BACKUP_EXTRA_DIR','')
    monkeypatch.setattr(maintenance,'backup_state', {key:None for key in maintenance.backup_state})
    (tmp_path/'backup-status.json').write_text(json.dumps({'last_success_at':'2026-11-01T10:00:00+00:00',
        'last_attempt_at':'2026-11-01T10:00:00+00:00', 'last_error':None}))
    state = maintenance.backup_status(datetime(2026,11,1,13,tzinfo=timezone.utc))
    assert state['age_seconds'] == 10800 and state['stale']
    assert state['extra_configured'] is False
    assert state['independent_copy_status'] == 'not_verified'


@pytest.mark.sqlite_only
def test_external_copy_failure_preserves_local_success_and_persists_visible_error(tmp_path, monkeypatch):
    import json
    from app.core import maintenance
    from tools import backup_db
    monkeypatch.setenv('BACKUP_DIR',str(tmp_path))
    monkeypatch.setattr(maintenance,'backup_state', {key:None for key in maintenance.backup_state})
    monkeypatch.setattr(backup_db,'main',lambda:2)
    with pytest.raises(RuntimeError,match='backup failed'):
        maintenance.backup_cycle()
    stored = json.loads((tmp_path/'backup-status.json').read_text())
    assert stored['local_success_at'] is not None
    assert stored['last_error'] is not None
    assert stored['last_success_at'] is None
