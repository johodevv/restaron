from pathlib import Path
import pytest
from app.core import config


def test_shipped_example_can_be_loaded_without_unknown_settings():
    sample = Path(config.BACKEND_DIR)/'.env.example'
    settings = config.Settings(_env_file=sample)
    assert settings.AUTO_SEED is False
    # The example must match the shipped portable SQLite installation.
    from dotenv import dotenv_values
    assert dotenv_values(sample)['DATABASE_URL'].startswith('sqlite+aiosqlite:')


def test_relative_runtime_paths_follow_backend_not_working_directory(tmp_path, monkeypatch):
    backend = tmp_path/'New PC folder !'/'backend'
    backend.mkdir(parents=True)
    monkeypatch.setattr(config, 'BACKEND_DIR', str(backend))
    monkeypatch.chdir(tmp_path)
    settings = config.Settings(_env_file=None, DATABASE_URL='sqlite+aiosqlite:///./data/sales.db',
        SYNC_DATABASE_URL='sqlite:///./data/sales.db', UPLOAD_DIR='media',
        PDF_ARCHIVE_DIR='receipts/PDFs', BACKUP_DIR='zaxira', BACKUP_EXTRA_DIR='extra', SQLITE_DB_PATH=None)
    config.resolve_runtime_paths(settings)
    assert Path(settings.BACKUP_DIR) == backend/'zaxira'
    assert Path(settings.BACKUP_EXTRA_DIR) == backend/'extra'
    assert Path(settings.UPLOAD_DIR) == backend/'media'
    assert Path(settings.PDF_ARCHIVE_DIR) == backend/'receipts/PDFs'
    assert settings.DATABASE_URL.endswith('/backend/data/sales.db')


def test_conflicting_legacy_database_backup_path_is_rejected(tmp_path):
    settings = config.Settings(_env_file=None, DATABASE_URL='sqlite+aiosqlite:///./restaron.db',
        SYNC_DATABASE_URL='sqlite:///./restaron.db', SQLITE_DB_PATH=str(tmp_path/'other.db'))
    with pytest.raises(ValueError, match='SQLITE_DB_PATH'):
        config.resolve_runtime_paths(settings)
