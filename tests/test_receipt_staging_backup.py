"""Private PDF staging files are not user archive content in recovery bundles."""
from contextlib import closing
import importlib.util
from pathlib import Path
import sqlite3

import pytest

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('receipt_staging_recovery', ROOT/'backend/tools/recovery_bundle.py')
recovery = importlib.util.module_from_spec(spec)
spec.loader.exec_module(recovery)


@pytest.mark.parametrize('label', ['receipts_archive', 'uploads'])
def test_backup_excludes_only_internal_receipt_staging(tmp_path, label):
    database = tmp_path/'source.db'
    with closing(sqlite3.connect(database)) as db:
        db.execute('CREATE TABLE business(id INTEGER PRIMARY KEY)')
        db.execute('INSERT INTO business VALUES(1)'); db.commit()
    files = tmp_path/'files'
    files.mkdir()
    (files/'BILL_complete.pdf').write_bytes(b'%PDF-complete\n%%EOF\n')
    (files/'.receipt-inflight.pending').write_bytes(b'%PDF-half-written')
    bundle = recovery.create_bundle(database, tmp_path/'bundle', {label: files})
    manifest = recovery.verify_bundle(bundle)
    names = set(manifest['files'])
    assert label+'/BILL_complete.pdf' in names
    assert (label+'/.receipt-inflight.pending' in names) == (label != 'receipts_archive')
    assert (files/'.receipt-inflight.pending').exists(), 'backup must not delete an active writer staging file'
