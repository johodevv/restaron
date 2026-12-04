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
os.environ["DATABASE_URL"] = f"sqlite+aiosqlite:///{_test_db_path}"
os.environ["SYNC_DATABASE_URL"] = f"sqlite:///{_test_db_path}"
os.environ["SQLITE_DB_PATH"] = _test_db_path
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
