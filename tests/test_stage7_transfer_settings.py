from pathlib import Path
import sys
from dotenv import dotenv_values
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from tools.portable_package import portable_settings


def test_transfer_rebases_only_runtime_paths_and_preserves_secret(tmp_path):
    source = tmp_path/'Old server !'; source.mkdir()
    text = ('SECRET_KEY=private-test-key\nDEBUG=False\n'
            f'DATABASE_URL=sqlite+aiosqlite:///{source.as_posix()}/backend/data/sales.db\n'
            f'UPLOAD_DIR={source.as_posix()}/backend/media\n'
            f'BACKUP_DIR={source.as_posix()}/old-backups\n'
            'PDF_ARCHIVE_DIR=C:/custom/receipt-files/PrintPDF\n'
            'BACKUP_EXTRA_DIR=\\\\backup-host\\restaron\n')
    transferred = tmp_path/'new.env'
    transferred.write_text(portable_settings(text))
    values = dotenv_values(transferred)
    assert values['SECRET_KEY'] == 'private-test-key'
    assert values['DATABASE_URL'] == 'sqlite+aiosqlite:///./restaron.db'
    assert values['SYNC_DATABASE_URL'] == 'sqlite:///./restaron.db'
    assert values['SQLITE_DB_PATH'] == './restaron.db'
    assert values['UPLOAD_DIR'] == 'uploads'
    assert values['BACKUP_DIR'] == 'zaxira'
    assert values['PDF_ARCHIVE_DIR'] == 'receipts_archive/PrintPDF'
    assert values['BACKUP_EXTRA_DIR'] == '\\\\backup-host\\restaron'
    assert values['DEBUG'] == 'False'
