"""Recovery verification uses disposable databases and never imports a live app."""
import json
import sqlite3
import pytest
from tools.recovery_bundle import create_bundle, verify_bundle, restore_isolated, database_inventory


@pytest.fixture
def recovery(tmp_path):
    database = tmp_path / 'live.db'
    with sqlite3.connect(database) as db:
        db.execute('CREATE TABLE sales(id INTEGER PRIMARY KEY, amount NUMERIC, note TEXT)')
        db.executemany('INSERT INTO sales VALUES (?,?,?)', [(1, 11000, 'Osh'), (2, 22000, 'Choy')])
    uploads = tmp_path / 'uploads'
    uploads.mkdir()
    (uploads / 'dish.jpg').write_bytes(b'image-content')
    settings = tmp_path / '.env'
    settings.write_text('SECRET_KEY=private-test-value', encoding='utf-8')
    bundle = tmp_path / 'bundle'
    return database, uploads, settings, bundle


def test_restore_preserves_every_record_media_and_private_settings(recovery, tmp_path):
    database, uploads, settings, bundle = recovery
    before = database.read_bytes()
    create_bundle(database, bundle, {'uploads': uploads, 'settings': settings})
    restored = restore_isolated(bundle, tmp_path / 'restored')
    assert database.read_bytes() == before
    assert database_inventory(restored / 'database.db') == database_inventory(database)
    assert (restored / 'uploads/dish.jpg').read_bytes() == b'image-content'
    assert (restored / 'settings').read_bytes() == settings.read_bytes()


def test_backup_includes_committed_wal_rows(recovery):
    database, _, _, bundle = recovery
    with sqlite3.connect(database) as live:
        live.execute('PRAGMA journal_mode=WAL')
        live.execute("INSERT INTO sales VALUES (3,33000,'WAL')")
        live.commit()
        create_bundle(database, bundle, {})
        assert verify_bundle(bundle)['baseline']['tables']['sales']['rows'] == 3
        assert {p.name for p in bundle.iterdir()} == {'database.db', 'manifest.json'}
        assert live.execute('PRAGMA journal_mode').fetchone()[0] == 'wal'
        assert database_inventory(bundle / 'database.db') == database_inventory(database)


@pytest.mark.parametrize('file', ['database.db', 'uploads/dish.jpg', 'settings'])
def test_corrupted_bundle_cannot_be_restored(recovery, tmp_path, file):
    database, uploads, settings, bundle = recovery
    create_bundle(database, bundle, {'uploads': uploads, 'settings': settings})
    (bundle / file).write_bytes(b'corrupted')
    with pytest.raises(ValueError, match='checksum'):
        restore_isolated(bundle, tmp_path / 'refused')
    assert not (tmp_path / 'refused').exists()


def test_existing_destination_and_bundle_cannot_be_overwritten(recovery):
    database, _, _, bundle = recovery
    create_bundle(database, bundle, {})
    with pytest.raises(FileExistsError):
        create_bundle(database, bundle, {})
    with pytest.raises(FileExistsError):
        restore_isolated(bundle, database.parent)
    with pytest.raises(ValueError, match='overlaps'):
        restore_isolated(bundle, bundle / 'nested')


def test_missing_database_is_never_created(recovery):
    database, _, _, bundle = recovery
    missing = database.parent / 'missing.db'
    with pytest.raises(FileNotFoundError):
        create_bundle(missing, bundle, {})
    assert not missing.exists() and not bundle.exists()


def test_manifest_cannot_escape_its_directory(recovery, tmp_path):
    database, _, _, bundle = recovery
    create_bundle(database, bundle, {})
    path = bundle / 'manifest.json'
    data = json.loads(path.read_text())
    data['files']['../outside'] = 'x'
    path.write_text(json.dumps(data))
    with pytest.raises(ValueError, match='Unsafe'):
        restore_isolated(bundle, tmp_path / 'refused')
    assert not (tmp_path / 'refused').exists()


def test_original_bundle_inventory_remains_restorable(recovery, tmp_path):
    database, _, _, bundle = recovery
    create_bundle(database, bundle, {})
    path = bundle / 'manifest.json'
    manifest = json.loads(path.read_text())
    manifest['baseline'] = database_inventory(bundle / 'database.db', ordered=False)
    path.write_text(json.dumps(manifest))
    verify_bundle(bundle)
    restored = restore_isolated(bundle, tmp_path / 'legacy_restore')
    assert database_inventory(restored / 'database.db') == database_inventory(database)
