from contextlib import closing
from pathlib import Path
import sqlite3
import subprocess
import sys
import zipfile
import pytest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'backend'))
from tools.portable_package import build_package,verify_package
from tools.recovery_bundle import create_bundle


@pytest.mark.parametrize('journal_mode', ['DELETE', 'WAL'])
def test_transfer_zip_contains_snapshot_and_update_metadata_but_not_old_runtime(tmp_path,journal_mode):
    root=tmp_path/'source';root.mkdir()
    def git(*args):subprocess.run(['git','-C',str(root),*args],check=True,stdout=subprocess.PIPE,stderr=subprocess.PIPE)
    git('init','-b','codex/transfer-test');git('config','user.name','Test');git('config','user.email','test@example.invalid')
    git('remote','add','origin','https://github.com/example/restaurant.git')
    (root/'app.py').write_text('print("app")')
    (root/'.gitignore').write_text('backups/\nbackend/.env\nbackend/*.db\ncloudflared.exe\n')
    git('add','app.py','.gitignore');git('commit','-m','initial')
    (root/'cloudflared.exe').write_bytes(b'test executable')
    (root/'server_pids.json').write_text('{"pid":123}')
    (root/'.venv').mkdir();(root/'.venv/old').write_text('old runtime')
    database=tmp_path/'snapshot.db'
    with closing(sqlite3.connect(database)) as db:
        db.execute('PRAGMA journal_mode='+journal_mode)
        db.execute('CREATE TABLE sales(id INTEGER PRIMARY KEY, amount INTEGER)')
        db.execute('INSERT INTO sales VALUES (1,11000)');db.commit()
    settings=tmp_path/'private.env';settings.write_text('SECRET_KEY=private-test-key')
    bundle=create_bundle(database,tmp_path/'bundle',{'settings':settings})
    archive=build_package(root,bundle,root/'backups/export')
    assert verify_package(archive)['verified']
    with zipfile.ZipFile(archive) as zipped:
        from dotenv import dotenv_values
        import io
        transferred = dotenv_values(stream=io.StringIO(zipped.read('RestAron/backend/.env').decode()))
        assert transferred['SECRET_KEY']=='private-test-key'
        assert transferred['DATABASE_URL']=='sqlite+aiosqlite:///./restaron.db'
        # Original, checksummed settings are also retained for recovery/audit.
        assert zipped.read('RestAron/backups/transfer_initial/settings')==settings.read_bytes()
        assert zipped.read('RestAron/backend/restaron.db')==(bundle/'database.db').read_bytes()
        assert b'https://github.com/example/restaurant.git' in zipped.read('RestAron/.git/config')
        assert not any('/.venv/' in name or name.endswith('server_pids.json') for name in zipped.namelist())
        assert not any(name.endswith(('.db-wal','.db-shm')) for name in zipped.namelist())
    status=subprocess.check_output(['git','-C',str(archive.parent/'RestAron'),'status','--porcelain'],text=True)
    assert not status
    with pytest.raises(ValueError,match='inside project'):
        build_package(root,bundle,tmp_path/'outside')
    corrupt=tmp_path/'corrupt.zip'
    with zipfile.ZipFile(archive) as original,zipfile.ZipFile(corrupt,'w') as changed:
        for name in original.namelist():
            changed.writestr(name,b'corrupt' if name=='RestAron/backend/restaron.db' else original.read(name))
    with pytest.raises(ValueError,match='checksum'):
        verify_package(corrupt)
