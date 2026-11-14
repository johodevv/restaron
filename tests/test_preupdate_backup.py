import json
import os
from pathlib import Path
import shutil
import sqlite3
import subprocess
import sys


ROOT = Path(__file__).resolve().parents[1]


def test_exact_preupdate_backup_command_copies_installed_data_and_settings(tmp_path):
    source = tmp_path / "Installed RestAron"
    for name in ["tools/preupdate_backup.py", "tools/windows_autostart.py", "backend/tools/recovery_bundle.py"]:
        target = source / name
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(ROOT / name, target)
    backend = source / "backend"
    (backend / ".env").write_text("DATABASE_URL=sqlite+aiosqlite:///./restaron.db\n"
                                 "SQLITE_DB_PATH=./restaron.db\nUPLOAD_DIR=uploads\n"
                                 "PDF_ARCHIVE_DIR=receipts_archive/PDFs\n", encoding="utf-8")
    (backend / "uploads").mkdir()
    (backend / "uploads/somsa.jpg").write_bytes(b"synthetic photo")
    (backend / "receipts_archive/PDFs").mkdir(parents=True)
    (backend / "receipts_archive/PDFs/sample.pdf").write_bytes(b"synthetic receipt")
    (source / "tunnel_sozlama.txt").write_text("test-only")
    (source / "frontend").mkdir()
    (source / "frontend/.env").write_text("test-only")
    with sqlite3.connect(backend / "restaron.db") as db:
        db.executescript("""
            CREATE TABLE categories(id INTEGER PRIMARY KEY, name TEXT);
            CREATE TABLE menu_items(id INTEGER PRIMARY KEY, name TEXT, price INTEGER, image_url TEXT);
            INSERT INTO categories VALUES(1, 'Joyida o‘zgargan');
            INSERT INTO menu_items VALUES(5, 'Joyida qo‘shilgan', 220000, '/uploads/somsa.jpg');
        """)
    command = [sys.executable, "-X", "utf8", str(Path("tools") / "preupdate_backup.py")]
    env = {k: v for k, v in os.environ.items() if k not in {"DATABASE_URL", "SQLITE_DB_PATH", "UPLOAD_DIR", "PDF_ARCHIVE_DIR"}}
    result = subprocess.run(command, cwd=source, env=env, capture_output=True, encoding="utf-8")
    assert result.returncode == 0, result.stderr
    assert "ZAXIRA TEKSHIRILDI:" in result.stdout and "Kategoriyalar: 1. Taomlar: 1." in result.stdout
    bundle, = (source / "backups").iterdir()
    manifest = json.loads((bundle / "manifest.json").read_text(encoding="utf-8"))
    assert set(manifest["files"]) == {"database.db", "uploads/somsa.jpg", "receipts_archive/PDFs/sample.pdf",
                                      "settings", "frontend_settings", "tunnel_settings"}
    with sqlite3.connect(bundle / "database.db") as db:
        assert db.execute("SELECT name, price FROM menu_items").fetchone() == ("Joyida qo‘shilgan", 220000)
    (backend / "uploads/somsa.jpg").unlink()
    failed = subprocess.run(command, cwd=source, env=env, capture_output=True)
    assert failed.returncode != 0
    assert "ZAXIRA TEKSHIRILDI" not in failed.stdout.decode()
