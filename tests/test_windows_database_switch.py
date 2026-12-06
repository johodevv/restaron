"""P7, 1-qism: SQLite -> PostgreSQL switch and the plain rollback.

The PostgreSQL tests need RESTARON_TEST_POSTGRES (a superuser URL on this computer) and PG_BIN_DIR. Each one makes
its own login role and database, like the restaron role the installer creates, and drops both afterwards.
The scheduled task, server stop and readiness wait are fakes: nothing on this computer is started or stopped.
"""
from contextlib import closing, redirect_stdout
from datetime import datetime, timezone
import io
import json
import os
from pathlib import Path
import secrets
import sqlite3
import sys

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'tools'))
import windows_database_switch as p7  # noqa: E402

ADMIN_URL = os.environ.get('RESTARON_TEST_POSTGRES', '')
PG_BIN = os.environ.get('PG_BIN_DIR', '')
needs_pg = pytest.mark.skipif(not ADMIN_URL.startswith('postgresql') or not PG_BIN,
                              reason='needs the local test PostgreSQL (RESTARON_TEST_POSTGRES, PG_BIN_DIR)')
SQLITE_ENV = '# RestAron\r\nSECRET_KEY=keep-me\r\nDATABASE_URL=sqlite+aiosqlite:///{db}\r\nSQLITE_DB_PATH={db}\r\nREDIS_URL=\r\n'


class FakeTask:
    def __init__(self):
        self.calls = []

    def inspect(self):
        return {'State': 'Ready'}

    def disable(self):
        self.calls.append('disable')

    def start(self):
        self.calls.append('start')


def test_env_rewrite_replaces_appends_and_removes_only_named_keys(tmp_path):
    env = tmp_path / '.env'
    env.write_bytes(b'# izoh\r\nSECRET_KEY=a=b\r\nDATABASE_URL="sqlite:///x.db"\r\n#REDIS_URL=old\r\nPG_BIN_DIR=C:\\pg\r\n')
    p7.write_env_keys(env, {'DATABASE_URL': 'postgresql+asyncpg://u:p@127.0.0.1:5434/r', 'SERVER_WORKERS': '2'},
                      remove=['PG_BIN_DIR'])
    assert env.read_bytes() == (b'# izoh\r\nSECRET_KEY=a=b\r\nDATABASE_URL=postgresql+asyncpg://u:p@127.0.0.1:5434/r\r\n'
                                b'#REDIS_URL=old\r\nSERVER_WORKERS=2\r\n')
    assert p7.parse_env(env)['SECRET_KEY'] == 'a=b'


def test_target_settings_must_be_complete_and_local(tmp_path):
    bin_dir = tmp_path / 'bin'
    bin_dir.mkdir()
    (bin_dir / 'pg_dump.exe').write_bytes(b'')
    good = {'DATABASE_URL': 'postgresql+asyncpg://restaron:pw@127.0.0.1:5434/restaron',
            'SYNC_DATABASE_URL': 'postgresql://restaron:pw@127.0.0.1:5434/restaron',
            'REDIS_URL': 'redis://:pw@127.0.0.1:6381/0', 'PG_BIN_DIR': str(bin_dir), 'SERVER_WORKERS': '2',
            'POSTGRES_ADMIN_PASSWORD': 'admin-secret'}
    baza = tmp_path / 'restaron_baza.env'

    def write(**changes):
        baza.write_text(''.join(f'{k}={v}\n' for k, v in {**good, **changes}.items() if v is not None), encoding='utf-8')

    write()
    values = p7.target_values(baza)
    assert set(values) == set(p7.SWITCH_KEYS)  # the admin password never travels to backend\.env
    for changes, word in [({'REDIS_URL': None}, "to'liq emas"),
                          ({'DATABASE_URL': 'postgresql+asyncpg://r:pw@10.0.0.5:5434/r'}, 'shu kompyuterdagi'),
                          ({'REDIS_URL': 'redis://:pw@192.168.1.2:6381/0'}, 'Redis emas'),
                          ({'PG_BIN_DIR': str(tmp_path / 'nowhere')}, 'pg_dump')]:
        write(**changes)
        with pytest.raises(p7.SwitchError, match=word):
            p7.target_values(baza)
    with pytest.raises(p7.SwitchError, match='RESTARON_BAZA_ORNATISH'):
        p7.target_values(tmp_path / 'missing.env')


def plain_root(tmp_path):
    root = tmp_path / 'RestAron'
    (root / 'backend').mkdir(parents=True)
    db = root / 'backend' / 'restaron.db'
    db.write_bytes(b'')
    (root / 'backend' / '.env').write_bytes(SQLITE_ENV.format(db=db.as_posix()).encode())
    return root


def test_a_failed_copy_leaves_sqlite_and_restarts_the_server(tmp_path, monkeypatch):
    root = plain_root(tmp_path)
    before = (root / 'backend' / '.env').read_bytes()
    monkeypatch.setattr(p7, 'target_values', lambda path: {k: 'postgresql+asyncpg://r:pw@127.0.0.1:1/r' for k in p7.SWITCH_KEYS})
    monkeypatch.setattr(p7, 'check_redis', lambda url: None)
    monkeypatch.setattr(p7, 'target_record_tables', lambda url: [])
    monkeypatch.setattr(p7, 'backend_tools', lambda: type('T', (), {'print_report': staticmethod(lambda r: None)}))
    calls = []

    def migrate(path, url, check_only=False, allow_legacy=False):
        calls.append(check_only)
        return {'stopped_because': [] if check_only else ['Copied records differ: orders'], 'committed': False,
                'legacy': {'tables': {}, 'columns': {}}, 'sales': {'sqlite': {}}}

    task, stopped = FakeTask(), []
    switch = p7.Switcher(root, tmp_path / 'baza.env', task=task, stopper=stopped.append, waiter=lambda: 0, migrate=migrate)
    with pytest.raises(p7.SwitchError, match='SQLite.da qoladi'):
        switch.switch()
    assert calls == [True, False] and stopped == [root.resolve()] and task.calls == ['disable', 'start']
    assert (root / 'backend' / '.env').read_bytes() == before
    assert switch.state() is None


def test_sqlite_settings_point_at_the_new_file_in_the_same_folder():
    old = {'DATABASE_URL': 'sqlite+aiosqlite:///./restaron.db', 'SQLITE_DB_PATH': r'C:\RestAron\backend\restaron.db'}
    assert p7.sqlite_keys(old, 'restaron_qaytish_1.db') == {
        'DATABASE_URL': 'sqlite+aiosqlite:///./restaron_qaytish_1.db',
        'SYNC_DATABASE_URL': 'sqlite:///./restaron_qaytish_1.db',
        'SQLITE_DB_PATH': r'C:\RestAron\backend\restaron_qaytish_1.db'}


def test_the_app_settings_check_names_the_setting_but_not_the_secret(tmp_path):
    env = tmp_path / '.env'
    pg = 'DATABASE_URL=postgresql+asyncpg://r:very-secret@127.0.0.1:5434/r\n'
    env.write_text(pg + 'SQLITE_DB_PATH=./restaron.db\n', encoding='utf-8')
    with pytest.raises(p7.SwitchError) as refused:
        p7.app_accepts(env)
    assert 'SQLITE_DB_PATH' in str(refused.value) and 'very-secret' not in str(refused.value)
    env.write_text(pg, encoding='utf-8')
    p7.app_accepts(env)


def test_rollback_needs_the_switch_record(tmp_path):
    switch = p7.Switcher(plain_root(tmp_path), tmp_path / 'baza.env', task=False, stopper=lambda root: None,
                         waiter=lambda: 0, migrate=lambda *a, **k: None)
    with pytest.raises(p7.SwitchError, match='otish.json'):
        switch.rollback()


@pytest.mark.skipif(not os.environ.get('RESTARON_TEST_REDIS'), reason='needs the local test Redis')
def test_redis_check_answers_and_hides_the_address():
    p7.check_redis(os.environ['RESTARON_TEST_REDIS'])
    with pytest.raises(p7.SwitchError) as refused:
        p7.check_redis('redis://:hidden-word@127.0.0.1:1/0')
    assert 'hidden-word' not in str(refused.value)


# --- PostgreSQL ------------------------------------------------------------------

def admin():
    import psycopg2
    from sqlalchemy.engine import make_url
    url = make_url(ADMIN_URL)
    conn = psycopg2.connect(host=url.host, port=url.port, user=url.username, password=url.password,
                            dbname=url.database or 'postgres', connect_timeout=5)
    conn.autocommit = True
    return conn


@pytest.fixture
def pg_target(tmp_path):
    """A login role and its own empty database, like the installer's restaron role; dropped afterwards."""
    from sqlalchemy.engine import make_url
    name, password = 'restaron_p7_' + secrets.token_hex(4), secrets.token_urlsafe(18)
    with closing(admin()) as conn, conn.cursor() as cursor:
        cursor.execute(f"CREATE ROLE {name} LOGIN PASSWORD %s", (password,))
        cursor.execute(f'CREATE DATABASE {name} OWNER {name}')
    base = make_url(ADMIN_URL).set(username=name, password=password, host='127.0.0.1', database=name)
    yield {'name': name, 'password': password,
           'async': base.set(drivername='postgresql+asyncpg').render_as_string(hide_password=False),
           'sync': base.set(drivername='postgresql').render_as_string(hide_password=False)}
    with closing(admin()) as conn, conn.cursor() as cursor:
        cursor.execute(f'DROP DATABASE IF EXISTS {name} WITH (FORCE)')
        cursor.execute(f'DROP ROLE IF EXISTS {name}')


def build_sqlite(path):
    """A small choyxona: menu, one paid order (cash + card) and one open order."""
    from sqlalchemy import create_engine
    from sqlalchemy.orm import Session
    p3 = p7.backend_tools()
    source = create_engine('sqlite:///' + path.as_posix())
    with source.begin() as connection:
        p3.upgrade_schema(connection, p3.load_metadata())
    from app.models import Restaurant, User, Table, Category, MenuItem, Order, OrderItem
    from app.models.order import OrderStatus
    when = datetime(2026, 12, 5, 21, 30, tzinfo=timezone.utc).replace(tzinfo=None)
    with Session(source) as db:
        db.add(Restaurant(id=1, name='Choyxona', slug='choyxona'))
        db.flush()
        db.add(User(id=5, restaurant_id=1, username='ofitsiant', full_name='Олим', hashed_password='x',
                    role='waiter', is_active=True, is_approved=True))
        db.add(Category(id=1, restaurant_id=1, name='Taomlar'))
        db.flush()
        db.add(MenuItem(id=1, category_id=1, name='Ош', price=45000))
        db.add(Table(id=1, restaurant_id=1, number=1, qr_token='qr-1'))
        db.flush()
        db.add(Order(id=7, order_number='#R1-0007', restaurant_id=1, table_id=1, waiter_id=5, status=OrderStatus.PAID,
                     is_paid=True, subtotal=90000, total=99000, cash_amount=49000, card_amount=50000,
                     created_at=when, closed_at=when, updated_at=when))
        db.flush()
        db.add(OrderItem(id=1, order_id=7, menu_item_id=1, quantity=2, unit_price=45000, total_price=90000, created_at=when))
        db.commit()
    source.dispose()


def pg_scalar(url, sql):
    engine = p7.pg_engine(url)
    try:
        with engine.begin() as connection:
            from sqlalchemy import text
            return connection.execute(text(sql)).scalar()
    finally:
        engine.dispose()


@needs_pg
def test_switch_then_rollback_then_switch_again(tmp_path, pg_target, monkeypatch):
    root = plain_root(tmp_path)
    db = root / 'backend' / 'restaron.db'
    db.unlink()
    build_sqlite(db)
    sqlite_before = db.read_bytes()
    original_env = (root / 'backend' / '.env').read_bytes()
    baza = tmp_path / 'RestAronDB' / 'restaron_baza.env'
    baza.parent.mkdir()
    baza.write_text(f"DATABASE_URL={pg_target['async']}\nSYNC_DATABASE_URL={pg_target['sync']}\n"
                    f"REDIS_URL=redis://:redis-word@127.0.0.1:6381/0\nPG_BIN_DIR={PG_BIN}\nSERVER_WORKERS=2\n"
                    "POSTGRES_ADMIN_PASSWORD=admin-word\n", encoding='utf-8')
    redis_seen = []
    monkeypatch.setattr(p7, 'check_redis', redis_seen.append)
    dump = tmp_path / 'restaron_before_rollback.dump'
    dump.write_bytes(b'PGDMP')
    task, stops = FakeTask(), []

    def stopper(path):
        stops.append(path)
        return dump

    switch = p7.Switcher(root, baza, task=task, stopper=stopper, waiter=lambda: 0)
    out = io.StringIO()
    with redirect_stdout(out):
        assert switch.check() == 0
        assert (root / 'backend' / '.env').read_bytes() == original_env and not stops  # check changes nothing

        assert switch.switch() == 0
    env = p7.parse_env(root / 'backend' / '.env')
    assert env['DATABASE_URL'] == pg_target['async'] and env['SERVER_WORKERS'] == '2'
    assert env['REDIS_URL'] == 'redis://:redis-word@127.0.0.1:6381/0' and env['SECRET_KEY'] == 'keep-me'
    assert 'POSTGRES_ADMIN_PASSWORD' not in env and 'SQLITE_DB_PATH' not in env  # the app refuses it next to PostgreSQL
    assert "# P7 o'chirdi: SQLITE_DB_PATH=" in (root / 'backend' / '.env').read_text(encoding='utf-8')
    assert pg_scalar(pg_target['sync'], 'SELECT sum(total) FROM orders') == 99000
    assert db.read_bytes() == sqlite_before  # the live SQLite file is only read
    state = switch.state()
    assert state['status'] == 'switched' and state['paid_orders']['paid_orders'] == 1
    assert task.calls == ['disable', 'start'] and redis_seen
    text = out.getvalue() + json.dumps(state) + Path(state['report']).read_text(encoding='utf-8')
    for secret in (pg_target['password'], 'redis-word', 'admin-word', 'Олим'):
        assert secret not in text

    with pytest.raises(p7.SwitchError, match='allaqachon PostgreSQL'):
        switch.switch()

    with redirect_stdout(io.StringIO()):
        assert switch.rollback() == 0  # nothing happened on PostgreSQL yet
    assert (root / 'backend' / '.env').read_bytes() == original_env
    assert switch.state()['status'] == 'rolled_back' and switch.state()['rollback_dump'] == str(dump)

    # PostgreSQL still holds the first copy: a second switch needs the explicit reset (a dump was taken).
    with pytest.raises(p7.SwitchError, match='--reset-target'):
        switch.switch()
    with redirect_stdout(io.StringIO()):
        assert switch.switch(reset=True) == 0
    assert pg_scalar(pg_target['sync'], 'SELECT count(*) FROM orders') == 1

    # A sale and a debt payment on PostgreSQL after the switch: the rollback keeps them in a NEW SQLite file.
    add_sale(pg_target['sync'], order_id=9, total=22000)
    old_file = db.read_bytes()
    out = io.StringIO()
    with redirect_stdout(out):
        assert switch.rollback() == 0
    env = p7.parse_env(root / 'backend' / '.env')
    state = switch.state()
    copy = Path(state['sqlite_file'])
    assert copy.parent == db.parent and copy.name.startswith('restaron_qaytish_') and copy.is_file()
    assert env['DATABASE_URL'] == 'sqlite+aiosqlite:///' + copy.as_posix()
    assert env['SQLITE_DB_PATH'] == copy.as_posix() and env['SECRET_KEY'] == 'keep-me'
    assert 'PG_BIN_DIR' not in env and env['REDIS_URL'] == ''
    assert db.read_bytes() == old_file  # the old SQLite file is never touched
    assert state['kept_new_data'] == {'orders': 1, 'order_items': 1} and state['discarded'] == {}
    with closing(sqlite3.connect(copy)) as lite:
        assert lite.execute('SELECT count(*), sum(total), sum(cash_amount) FROM orders').fetchone() == (2, 121000, 71000)
        assert lite.execute('PRAGMA journal_mode').fetchone()[0] == 'delete'
    report = json.loads(Path(state['reverse_report']).read_text(encoding='utf-8'))
    assert report['differences'] == [] and report['sales']['sqlite']['paid_orders'] == 2
    assert not list(db.parent.glob('*.tmp'))
    for secret in (pg_target['password'], 'redis-word', 'Олим'):
        assert secret not in out.getvalue() + json.dumps(report)

    # The way forward again starts from the new file; --discard-new-data returns to the switch-time state.
    with redirect_stdout(io.StringIO()):
        assert switch.switch(reset=True) == 0
    assert pg_scalar(pg_target['sync'], 'SELECT count(*) FROM orders') == 2
    before_third = Path(switch.state()['env_backup']).read_bytes()
    add_sale(pg_target['sync'], order_id=10, total=5000)
    with redirect_stdout(io.StringIO()):
        assert switch.rollback(discard_new_data=True) == 0
    assert (root / 'backend' / '.env').read_bytes() == before_third
    assert switch.state()['discarded'] == {'orders': 1, 'order_items': 1}
    assert pg_scalar(pg_target['sync'], 'SELECT count(*) FROM orders') == 3  # PostgreSQL itself is not cleared


def add_sale(url, order_id, total):
    from sqlalchemy.orm import Session
    from app.models import Order, OrderItem
    from app.models.order import OrderStatus
    engine = p7.pg_engine(url)
    try:
        with Session(engine) as db:
            db.add(Order(id=order_id, order_number=f'#R1-{order_id:04d}', restaurant_id=1, table_id=1, waiter_id=5,
                         status=OrderStatus.PAID, is_paid=True, subtotal=total, total=total, cash_amount=total))
            db.flush()
            db.add(OrderItem(id=order_id, order_id=order_id, menu_item_id=1, quantity=1, unit_price=total, total_price=total))
            db.commit()
    finally:
        engine.dispose()


@needs_pg
def test_reverse_copy_keeps_no_file_when_a_table_differs(tmp_path, pg_target, monkeypatch):
    source = tmp_path / 'source.db'
    build_sqlite(source)
    p3 = p7.backend_tools()
    assert p3.migrate(source, pg_target['async'])['committed']
    reverse = p7.reverse_tools()
    original = reverse.copy_rows

    def lose_one_order(src, dst, metadata, tables):
        original(src, dst, metadata, tables)
        dst.exec_driver_sql('DELETE FROM order_items')

    monkeypatch.setattr(reverse, 'copy_rows', lose_one_order)
    output = tmp_path / 'qaytish.db'
    with pytest.raises(reverse.ReverseError, match='order_items'):
        reverse.copy_to_sqlite(pg_target['async'], output)
    assert not output.exists() and not list(tmp_path.glob('qaytish.db*'))
    monkeypatch.setattr(reverse, 'copy_rows', original)
    assert reverse.copy_to_sqlite(pg_target['async'], output)['kept']
    with pytest.raises(reverse.ReverseError, match='already exists'):
        reverse.copy_to_sqlite(pg_target['async'], output)
