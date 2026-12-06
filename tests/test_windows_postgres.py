"""P6: the Windows startup, update and pre-update backup helpers on PostgreSQL.

Needs RESTARON_TEST_POSTGRES (a superuser URL of a PostgreSQL server on this computer) and PG_BIN_DIR.
Each test works in its own new database, which is dropped afterwards. Never touches the live app.
"""
from contextlib import closing, redirect_stdout
import io
import json
import os
from pathlib import Path
import secrets
import shutil
import subprocess
import sys
from unittest.mock import patch

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / 'tools'))
from tools import windows_update as update
import windows_autostart as startup

ADMIN_URL = os.environ.get('RESTARON_TEST_POSTGRES', '')
pytestmark = pytest.mark.skipif(not ADMIN_URL.startswith('postgresql') or not os.environ.get('PG_BIN_DIR'),
                                reason='needs the local test PostgreSQL (RESTARON_TEST_POSTGRES, PG_BIN_DIR)')

SCHEMA = """
CREATE TABLE tables (id serial PRIMARY KEY, number int);
CREATE TABLE orders (id serial PRIMARY KEY, total numeric(12,2));
CREATE TABLE print_jobs (id serial PRIMARY KEY, status varchar(20));
CREATE TABLE categories (id serial PRIMARY KEY, name varchar(50));
CREATE TABLE menu_items (id serial PRIMARY KEY, name varchar(50), price numeric(12,2), category_id int);
INSERT INTO tables (number) VALUES (1), (2);
INSERT INTO orders (total) VALUES (16335000.00);
INSERT INTO categories (name) VALUES ('Choy'), ('Ovqat');
INSERT INTO menu_items (name, price, category_id) VALUES ('Ko''k choy', 5000, 1), ('Osh', 45000.50, 2);
"""


def admin():
    import psycopg2
    from sqlalchemy.engine import make_url
    url = make_url(ADMIN_URL)
    conn = psycopg2.connect(host=url.host, port=url.port, user=url.username, password=url.password,
                            dbname=url.database or 'postgres', connect_timeout=5)
    conn.autocommit = True
    return conn


def database_url(name):
    from sqlalchemy.engine import make_url
    return make_url(ADMIN_URL).set(drivername='postgresql+asyncpg', database=name).render_as_string(hide_password=False)


@pytest.fixture
def pg_root(tmp_path):
    name = 'restaron_p6_' + secrets.token_hex(4)
    with closing(admin()) as conn, conn.cursor() as cursor:
        cursor.execute(f'CREATE DATABASE "{name}"')
    import psycopg2
    from sqlalchemy.engine import make_url
    url = make_url(ADMIN_URL)
    with closing(psycopg2.connect(host=url.host, port=url.port, user=url.username, password=url.password,
                                  dbname=name)) as conn, conn, conn.cursor() as cursor:
        cursor.execute(SCHEMA)
    root = tmp_path / 'RestAron'
    (root / 'backend' / 'tools').mkdir(parents=True)
    shutil.copy2(ROOT / 'backend' / 'tools' / 'pg_backup.py', root / 'backend' / 'tools' / 'pg_backup.py')
    (root / 'backend' / '.env').write_text(
        f"DATABASE_URL={database_url(name)}\nPG_BIN_DIR={os.environ['PG_BIN_DIR']}\nSERVER_WORKERS=2\n", encoding='utf-8')
    (root / 'tunnel_sozlama.txt').write_text('TOKEN=fixture-token\nMANZIL=dunyochoyxona.uz\n', encoding='utf-8')
    saved = {key: os.environ.pop(key) for key in ('DATABASE_URL', 'SYNC_DATABASE_URL', 'REDIS_URL') if key in os.environ}
    try:
        yield root, name
    finally:
        os.environ.update(saved)
        with closing(admin()) as conn, conn.cursor() as cursor:
            cursor.execute("SELECT datname FROM pg_database WHERE datname LIKE %s", (name + '%',))
            for (leftover,) in cursor.fetchall():
                cursor.execute(f'DROP DATABASE IF EXISTS "{leftover}" WITH (FORCE)')
            cursor.execute("SELECT datname FROM pg_database WHERE datname LIKE 'restaron_smoke_%%'")
            for (leftover,) in cursor.fetchall():
                cursor.execute(f'DROP DATABASE IF EXISTS "{leftover}" WITH (FORCE)')


def run_action(root, action, argument=None):
    """In-process runtime action; port 8000 may belong to another program on a developer computer."""
    output = io.StringIO()
    real_load = update.load_helper

    def load(path):
        module = real_load(path)
        module.check_port = lambda root=None: ({}, {}, {})
        return module
    with redirect_stdout(output), patch.object(update, 'load_helper', load):
        update.runtime_action(root, ROOT / 'tools' / 'windows_autostart.py', action, argument)
    return output.getvalue()


def test_kind_and_checks_never_expose_the_password(pg_root):
    root, name = pg_root
    from sqlalchemy.engine import make_url
    password = make_url(ADMIN_URL).password
    assert startup.database_kind(root) == 'postgresql'
    with pytest.raises(RuntimeError, match='SQLite'):
        startup.database_path(root)
    startup.check_postgres(root)
    printed = run_action(root, 'info')
    info = json.loads(printed.splitlines()[-1])
    assert info['engine'] == 'postgresql' and info['database'] is None
    assert password not in printed and 'postgresql://' not in printed
    with closing(admin()) as conn, conn.cursor() as cursor:
        cursor.execute(f'ALTER DATABASE "{name}" RENAME TO "{name}_x"')
    try:
        with pytest.raises(RuntimeError) as error:
            startup.check_postgres(root)
        assert password not in str(error.value)
    finally:
        with closing(admin()) as conn, conn.cursor() as cursor:
            cursor.execute(f'ALTER DATABASE "{name}_x" RENAME TO "{name}"')


def test_preflight_wants_the_postgres_drivers_and_the_tables(pg_root):
    root, name = pg_root
    for required in ('server_manager.py', 'frontend_build.py', 'cloudflared.exe',
                     'backend/.venv/Scripts/python.exe', 'backend/app/main.py'):
        (root / required).parent.mkdir(parents=True, exist_ok=True)
        (root / required).write_text('')
    with patch.object(startup.importlib.util, 'find_spec', side_effect=lambda m: None if m == 'psycopg2' else object()):
        with pytest.raises(RuntimeError, match='psycopg2'):
            startup.preflight(root)
    import psycopg2
    from sqlalchemy.engine import make_url
    url = make_url(ADMIN_URL)
    with closing(psycopg2.connect(host=url.host, port=url.port, user=url.username, password=url.password,
                                  dbname=name)) as conn, conn, conn.cursor() as cursor:
        cursor.execute('DROP TABLE print_jobs')
    with pytest.raises(RuntimeError, match='tuzilishi'):
        startup.check_postgres(root)


def test_waits_for_printing_jobs_in_postgres(pg_root):
    root, name = pg_root
    import psycopg2
    from sqlalchemy.engine import make_url
    url = make_url(ADMIN_URL)
    with closing(psycopg2.connect(host=url.host, port=url.port, user=url.username, password=url.password,
                                  dbname=name)) as conn:
        conn.autocommit = True
        with conn.cursor() as cursor:
            cursor.execute("INSERT INTO print_jobs (status) VALUES ('printing')")
            with pytest.raises(RuntimeError, match='Printer'):
                startup.wait_print_idle(('postgresql', root), timeout=0)
            cursor.execute("UPDATE print_jobs SET status='done'")
    startup.wait_print_idle(('postgresql', root), timeout=0)


def test_stop_backup_is_a_restore_proven_dump(pg_root):
    root, _ = pg_root
    import psutil
    with patch.object(startup, 'check_port', return_value=({}, {}, {})), \
            patch.object(psutil, 'net_connections', return_value=[]):
        output = io.StringIO()
        with redirect_stdout(output):
            startup.stop_project(root)
    backup = Path(json.loads(output.getvalue().splitlines()[-1])['backup'])
    assert backup.parent == root / 'backups' / 'autostart' and backup.suffix == '.dump'
    sidecar = json.loads(backup.with_name(backup.name[:-5] + '.dump.json').read_text(encoding='utf-8'))
    assert sidecar['verified_at'] and sidecar['baseline']['tables']['menu_items']['rows'] == 2


def test_update_backup_runs_as_a_child_process_without_printing_secrets(pg_root):
    root, _ = pg_root
    from sqlalchemy.engine import make_url
    target = root / 'backups' / 'updates' / 'x' / 'database-before.dump'
    result = subprocess.run([sys.executable, '-X', 'utf8', str(ROOT / 'tools' / 'windows_update.py'), '--root', str(root),
                             '--helper', str(ROOT / 'tools' / 'windows_autostart.py'), '--runtime-action', 'pg-backup',
                             '--runtime-argument', str(target)], capture_output=True, text=True, timeout=300)
    assert result.returncode == 0, result.stdout[-500:]
    assert make_url(ADMIN_URL).password not in result.stdout + result.stderr
    assert Path(json.loads(result.stdout.splitlines()[-1])['backup']) == target and target.is_file()


def test_smoke_runs_on_a_restored_copy_without_redis_and_drops_it(pg_root):
    root, name = pg_root
    instance = update.Updater(root, Path(sys.executable))
    instance.backup = root / 'backups' / 'updates' / 'x'
    instance.work = root / 'scratch' / 'updates' / 'x'
    instance.backup.mkdir(parents=True)
    instance.work.mkdir(parents=True)
    instance.log = instance.backup / 'update.log'
    instance.engine, instance.database, instance.probe = 'postgresql', None, None
    instance.domain = 'https://example.invalid'
    instance.child_json = lambda action, argument=None, timeout=900: json.loads(
        run_action(root, action, argument).splitlines()[-1])
    (root / 'backend' / '.env').write_text((root / 'backend' / '.env').read_text(encoding='utf-8')
                                           + 'REDIS_URL=redis://:secret@127.0.0.1:6381/0\n', encoding='utf-8')
    from types import SimpleNamespace
    from unittest.mock import Mock
    launch = Mock()
    launch.return_value.poll.return_value = None
    launch.return_value.wait.return_value = 0
    # Only the updater's own launches are faked; pg_dump/pg_restore still run for real.
    fake = SimpleNamespace(Popen=launch, run=Mock(), STDOUT=subprocess.STDOUT,
                           CREATE_NO_WINDOW=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
    with patch.object(update, 'subprocess', fake), patch.object(update, 'health', return_value=True):
        instance.smoke(root, sys.executable, reset_db=True)
        probe = instance.probe
        env = launch.call_args.kwargs['env']
        assert probe.startswith('restaron_smoke_') and env['DATABASE_URL'].endswith('/' + probe)
        assert env['DATABASE_URL'].startswith('postgresql+asyncpg://') and env['SYNC_DATABASE_URL'].startswith('postgresql://')
        assert env['REDIS_URL'] == '' and 'SQLITE_DB_PATH' not in env
        assert env['BACKUP_DIR'] == str(instance.work / 'smoke-backups')
        # The second smoke (current code) reuses the same copy.
        instance.smoke(root, sys.executable, reset_db=False)
        assert launch.call_args.kwargs['env']['DATABASE_URL'].endswith('/' + probe)
    # A changed menu in the copy is caught.
    import psycopg2
    from sqlalchemy.engine import make_url
    url = make_url(ADMIN_URL)
    before = instance.child_json('pg-menu', json.dumps([probe, None]))
    assert before == instance.child_json('pg-menu', json.dumps([name, None]))  # the copy equals the live menu
    with closing(psycopg2.connect(host=url.host, port=url.port, user=url.username, password=url.password,
                                  dbname=probe)) as conn, conn, conn.cursor() as cursor:
        cursor.execute("UPDATE menu_items SET price = 1 WHERE id = 1")
    with pytest.raises(update.UpdateError, match='menu_items'):
        instance.check_pg_menu(before)
    run_action(root, 'pg-probe-drop', probe)
    with closing(admin()) as conn, conn.cursor() as cursor:
        cursor.execute('SELECT count(*) FROM pg_database WHERE datname = %s', (probe,))
        assert cursor.fetchone()[0] == 0
    with pytest.raises(RuntimeError, match='sinov'):
        startup.drop_probe(root, name)  # the live database is never dropped by this path


def test_preupdate_bundle_holds_the_proven_dump(pg_root, tmp_path):
    root, _ = pg_root
    (root / 'backend' / 'uploads').mkdir()
    (root / 'backend' / 'uploads' / 'qr.png').write_bytes(b'png')
    (root / 'backend' / 'receipts_archive' / 'PDFs').mkdir(parents=True)
    import preupdate_backup
    output = io.StringIO()
    with redirect_stdout(output):
        preupdate_backup.backup(root, tmp_path / 'out')
    bundles = list((tmp_path / 'out').glob('yangilashdan_oldin_*'))
    assert len(bundles) == 1 and (bundles[0] / 'database.dump').is_file()
    assert not list((tmp_path / 'out').glob('pg_*'))  # loose dump folder removed
    assert 'Taomlar: 2' in output.getvalue()
