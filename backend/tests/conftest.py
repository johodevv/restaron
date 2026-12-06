"""
Pytest configuration for RestAron backend test suite.
1. Testlar HAQIQIY ishlab turgan 'restaron.db' bazasiga yozmasligi uchun
   DATABASE_URL va SYNC_DATABASE_URL ni vaqtinchalik test bazasiga yo'naltiradi.
2. Bu sozlama har qanday model yoki 'app' import qilinishidan OLDIN ishga tushadi.
"""
import os
import sys
import tempfile
import uuid
import pytest
from pathlib import Path

# Backend papkasini sys.path ga qo'shamiz (app moduli topilishi uchun)
_backend_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if _backend_dir not in sys.path:
    sys.path.insert(0, _backend_dir)

# Vaqtinchalik sqlite fayl bazasi
_sandbox = Path(tempfile.mkdtemp(prefix='restaron_pytest_'))
_temp_dir = str(_sandbox)
_test_db_filename = f"restaron_test_{uuid.uuid4().hex[:10]}.db"
_test_db_path = os.path.join(_temp_dir, _test_db_filename).replace("\\", "/")

# Muhit o'zgaruvchilarini 'app' yoki 'config' import qilinishidan OLDIN o'rnatamiz
# RESTARON_TEST_POSTGRES=postgresql://user:password@127.0.0.1:port/postgres runs the same suite on a
# throwaway database of a local PostgreSQL server; it is created here and dropped at the end.
_pg_admin_url = None
if os.environ.get('RESTARON_TEST_POSTGRES'):
    from sqlalchemy.engine import make_url as _make_url
    _pg_admin_url = _make_url(os.environ['RESTARON_TEST_POSTGRES']).set(drivername='postgresql+psycopg2')
    if _pg_admin_url.host not in ('127.0.0.1', 'localhost', '::1'):
        raise RuntimeError('RESTARON_TEST_POSTGRES must point at a PostgreSQL server on this computer')
    _test_db_name = _test_db_filename[:-3]
    _pg_test_url = _pg_admin_url.set(database=_test_db_name)
    os.environ["DATABASE_URL"] = _pg_test_url.set(drivername='postgresql+asyncpg').render_as_string(hide_password=False)
    os.environ["SYNC_DATABASE_URL"] = _pg_test_url.render_as_string(hide_password=False)
    os.environ["SQLITE_DB_PATH"] = ''
else:
    os.environ["DATABASE_URL"] = f"sqlite+aiosqlite:///{_test_db_path}"
    os.environ["SYNC_DATABASE_URL"] = f"sqlite:///{_test_db_path}"
    os.environ["SQLITE_DB_PATH"] = _test_db_path
TESTING_POSTGRES = _pg_admin_url is not None


def _pg_admin(statement):
    from sqlalchemy import create_engine, text
    admin = create_engine(_pg_admin_url, isolation_level='AUTOCOMMIT')
    try:
        with admin.connect() as connection:
            connection.execute(text(statement))
    finally:
        admin.dispose()


def _use_null_pool(engine):
    """asyncpg connections belong to one event loop, and the sync TestClient runs the app in another one.
    Production has one loop; here every checkout opens its own connection instead of sharing a pool."""
    from time import perf_counter
    from sqlalchemy.pool import NullPool
    from app.core.telemetry import add_timing

    class TimedNullPool(NullPool):
        def connect(self):
            start = perf_counter()
            try:
                return super().connect()
            finally:
                add_timing('connection_ms', perf_counter() - start)

    pool = engine.sync_engine.pool
    if not isinstance(pool, NullPool):
        engine.sync_engine.pool = TimedNullPool(
            pool._creator, recycle=pool._recycle, echo=pool.echo, logging_name=pool._orig_logging_name,
            reset_on_return=pool._reset_on_return, _dispatch=pool.dispatch, dialect=pool._dialect,
            pre_ping=pool._pre_ping)


def pytest_collection_modifyitems(config, items):
    """Tests of SQLite's own file, backup and recovery tools do not apply to PostgreSQL."""
    if TESTING_POSTGRES:
        skip = pytest.mark.skip(reason='SQLite-only: checks the SQLite file, its backup or recovery tools')
        for item in items:
            if item.get_closest_marker('sqlite_only'):
                item.add_marker(skip)


def pytest_configure(config):
    config.addinivalue_line('markers', 'sqlite_only: checks the SQLite file, its backup or recovery tools')
os.environ['UPLOAD_DIR'] = os.path.join(_temp_dir, f'restaron_uploads_{uuid.uuid4().hex[:10]}')
os.environ.update(
    SECRET_KEY='isolated-pytest-secret-never-used-by-a-live-server-2026',
    PDF_ARCHIVE_DIR=str(_sandbox / 'receipts' / 'PDFs'),
    BACKUP_DIR=str(_sandbox / 'backups'), BACKUP_EXTRA_DIR='',
    AUTO_SEED='false', DEBUG='false',
)

# Agar config allaqachon yuklangan bo'lsa, settings obyektini ham yangilaymiz
try:
    from app.core.config import settings
    settings.DATABASE_URL = os.environ["DATABASE_URL"]
    settings.SYNC_DATABASE_URL = os.environ["SYNC_DATABASE_URL"]
    for _name in ('SQLITE_DB_PATH', 'UPLOAD_DIR', 'PDF_ARCHIVE_DIR', 'BACKUP_DIR', 'BACKUP_EXTRA_DIR', 'SECRET_KEY'):
        setattr(settings, _name, os.environ[_name])
except ImportError:
    pass


@pytest.fixture(scope="session", autouse=True)
def manage_test_db():
    """Test sessiyasi boshida jadvallarni yaratish va tugagach bazani tozalash"""
    sync_engine = None
    if TESTING_POSTGRES:
        _pg_admin(f'CREATE DATABASE "{_test_db_name}"')
    try:
        import app.models  # noqa: F401
        from sqlalchemy import create_engine
        from app.core.database import Base
        sync_engine = create_engine(os.environ["SYNC_DATABASE_URL"])
        Base.metadata.create_all(sync_engine)
    except Exception as e:
        print(f"[conftest] Test bazasini yaratishda xatolik: {e}")
    finally:
        if sync_engine:
            sync_engine.dispose()

    yield
    if TESTING_POSTGRES:
        from app.core.database import engine
        import asyncio
        asyncio.run(engine.dispose())
        _pg_admin(f'DROP DATABASE IF EXISTS "{_test_db_name}" WITH (FORCE)')
    for ext in ("", "-wal", "-shm"):
        fpath = _test_db_path + ext
        if os.path.exists(fpath):
            try:
                os.remove(fpath)
            except Exception:
                pass


@pytest.fixture
def anyio_backend():
    # The application and its SQLAlchemy engine use asyncio, including sync tests
    # whose autouse schema fixture still needs an async test runner.
    return 'asyncio'


@pytest.fixture(autouse=True)
async def isolate_test_schema(anyio_backend, manage_test_db, monkeypatch, tmp_path):
    """Each test owns an empty schema; fixtures cannot leak roles, settings or orders."""
    from app.core import rate_limit, security
    monkeypatch.setattr(rate_limit, 'rate_limiter_storage', rate_limit.InMemoryRateLimiter())
    monkeypatch.setattr(security, '_user_revocation_timestamps', {})
    monkeypatch.setattr(security, '_blacklisted_jtis', {})
    from app.core.database import engine, Base
    import app.core.pdf_generator as pdf
    import app.core.maintenance as maintenance
    # Maintenance must not copy this machine's .env/tunnel credentials into a test backup.
    private_backend = tmp_path / 'config' / 'backend'
    private_backend.mkdir(parents=True)
    (private_backend / '.env').write_text('AUTO_SEED=false\n# SYNTHETIC TEST CONFIG\n', encoding='utf-8')
    monkeypatch.setattr(maintenance, 'BACKEND_DIR', str(private_backend))
    monkeypatch.setattr(pdf, 'PDF_ARCHIVE_BASE', str(tmp_path / 'receipt_pdfs'))
    if TESTING_POSTGRES:
        assert engine.url.database == _test_db_name and engine.url.host == _pg_admin_url.host
        _use_null_pool(engine)
    else:
        assert os.path.normcase(os.path.abspath(engine.url.database)) == os.path.normcase(os.path.abspath(_test_db_path))
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
        await conn.run_sync(Base.metadata.create_all)
    yield
    import asyncio
    from app.routers.orders import _bg_tasks
    tasks = [task for task in _bg_tasks if task.get_loop() is asyncio.get_running_loop()]
    if tasks:
        await asyncio.gather(*tasks, return_exceptions=True)
    await engine.dispose()


@pytest.fixture(autouse=True)
def quiet_printer_status(monkeypatch):
    """No background printer polling in tests; every test starts with nothing learned."""
    from app.core.config import settings
    from app.core.printer_status import book
    monkeypatch.setattr(settings, 'PRINTER_STATUS_POLL_SECONDS', 0)
    book.clear()
    yield
    book.clear()


@pytest.fixture(autouse=True)
def deny_external_test_transports(monkeypatch):
    """Allow local HTTP fixtures; fail closed before contacting a LAN printer or provider."""
    import ipaddress
    import socket
    real_connect = socket.socket.connect
    real_connect_ex = socket.socket.connect_ex

    def check(address):
        if isinstance(address, tuple):
            host = str(address[0]).split('%')[0]
            try:
                local = ipaddress.ip_address(host).is_loopback
            except ValueError:
                local = host.lower() == 'localhost'
            if not local:
                raise RuntimeError('External network transport is disabled in unit tests')

    def connect(sock, address):
        check(address)
        return real_connect(sock, address)

    def connect_ex(sock, address):
        check(address)
        return real_connect_ex(sock, address)

    monkeypatch.setattr(socket.socket, 'connect', connect)
    monkeypatch.setattr(socket.socket, 'connect_ex', connect_ex)
    try:
        import win32print
    except ImportError:
        pass
    else:
        def deny_printer(*args, **kwargs):
            raise RuntimeError('Physical printer transport is disabled in unit tests')
        monkeypatch.setattr(win32print, 'OpenPrinter', deny_printer)
