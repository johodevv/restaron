"""Safety checks for the test process, without importing private live configuration."""
import os
from pathlib import Path
import socket

import pytest
from app.core.config import settings


def test_every_runtime_write_path_and_secret_is_isolated():
    from conftest import _sandbox, _test_db_path, TESTING_POSTGRES
    from sqlalchemy.engine import make_url
    paths = ['UPLOAD_DIR', 'PDF_ARCHIVE_DIR', 'BACKUP_DIR']
    if TESTING_POSTGRES:
        # A throwaway database on this computer's own PostgreSQL, never the configured one.
        url = make_url(settings.DATABASE_URL)
        assert url.host in ('127.0.0.1', 'localhost', '::1') and url.database.startswith('restaron_test_')
        assert not settings.SQLITE_DB_PATH
    else:
        assert settings.SQLITE_DB_PATH == _test_db_path
        paths.append('SQLITE_DB_PATH')
    for name in paths:
        assert Path(getattr(settings, name)).resolve().is_relative_to(_sandbox.resolve())
    assert not settings.BACKUP_EXTRA_DIR and not settings.AUTO_SEED
    assert settings.SECRET_KEY == os.environ['SECRET_KEY']
    assert settings.SECRET_KEY.startswith('isolated-pytest-')


def test_unit_tests_cannot_contact_lan_printer_or_external_provider():
    with socket.socket() as connection:
        for target in [('192.0.2.10', 9100), ('api.telegram.org', 443)]:
            with pytest.raises(RuntimeError, match='External network'):
                connection.connect(target)
            with pytest.raises(RuntimeError, match='External network'):
                connection.connect_ex(target)


def test_maintenance_uses_synthetic_private_settings():
    from app.core import maintenance
    private = Path(maintenance.BACKEND_DIR)
    assert private != Path(__file__).resolve().parents[1]
    assert 'SYNTHETIC' in (private / '.env').read_text(encoding='utf-8')
