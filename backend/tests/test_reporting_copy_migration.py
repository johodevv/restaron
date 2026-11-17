from pathlib import Path
import sqlite3
import uuid
from contextlib import closing
import pytest
from partner_tools.migrate_reporting_copy import migrate_copy, ROOT


def test_additive_migration_preserves_legacy_source_and_rows(tmp_path):
    source=tmp_path/'legacy.db'
    with closing(sqlite3.connect(source)) as db:
        db.executescript("CREATE TABLE restaurants(id INTEGER PRIMARY KEY,name TEXT); INSERT INTO restaurants VALUES(1,'OLD RESTAURANT'); CREATE TABLE menu_items(id INTEGER PRIMARY KEY); INSERT INTO menu_items VALUES(1); CREATE TABLE legacy_sales(id INTEGER PRIMARY KEY,total REAL); INSERT INTO legacy_sales VALUES(1,125000);")
    original=source.read_bytes()
    target=ROOT/'scratch'/'partner_local_test'/f'migration-{uuid.uuid4().hex}.db'
    try:
        migrate_copy(source,target)
        assert source.read_bytes()==original
        with closing(sqlite3.connect(target)) as db:
            assert db.execute('SELECT total FROM legacy_sales').fetchone()==(125000,)
            assert db.execute('PRAGMA integrity_check').fetchone()==('ok',)
            names={r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
            assert {'report_snapshots','inventory_items','inventory_documents','inventory_movements','inventory_recipe_versions'}<=names
        with pytest.raises(FileExistsError):
            migrate_copy(source,target)
        with pytest.raises(ValueError):
            migrate_copy(source,source)
        with pytest.raises(ValueError):
            migrate_copy(source,tmp_path/'outside.db')
    finally:
        target.unlink(missing_ok=True)
