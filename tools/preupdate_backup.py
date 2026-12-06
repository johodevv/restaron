"""Create a private, verified recovery bundle from this Windows installation."""
import argparse
from datetime import datetime, timezone
import os
from pathlib import Path
import shutil
import sys

from dotenv import dotenv_values

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend" / "tools"))
from recovery_bundle import create_bundle, verify_bundle
from windows_autostart import database_kind, database_path, backup_postgres


def backup(root, destination):
    backend = root / "backend"
    env_file = backend / ".env"
    if not env_file.is_file():
        raise ValueError("backend/.env topilmadi. O‘rnatilgan loyiha papkasini tekshiring.")
    values = dotenv_values(env_file)

    def configured(key, default):
        raw = os.environ.get(key) or values.get(key) or default
        return (backend / os.path.expanduser(os.path.expandvars(str(raw)))).resolve()

    postgres = database_kind(root) == "postgresql"
    if not postgres:
        database = database_path(root).resolve(strict=True)
        if configured("SQLITE_DB_PATH", database) != database:
            raise ValueError("SQLITE_DB_PATH va DATABASE_URL boshqa bazalarga yo‘naltirilgan.")
    uploads = configured("UPLOAD_DIR", "uploads")
    pdf = configured("PDF_ARCHIVE_DIR", "receipts_archive/PDFs")
    archives = backend / "receipts_archive"
    sources = {"settings": env_file, "uploads": uploads}
    # The standard archive can contain other receipt files alongside PDFs.
    if pdf.is_relative_to(archives) and archives.is_dir():
        sources["receipts_archive"] = archives
    elif not pdf.is_relative_to(archives):
        if archives.is_dir() and any(path.is_file() for path in archives.rglob("*")):
            raise ValueError("Eski va yangi chek papkalari alohida. Yangilashdan oldin ikkala arxivning nusxasini tayyorlang.")
        if not pdf.is_dir():
            raise ValueError(f"Sozlangan chek papkasiga kirib bo‘lmadi: {pdf}")
        sources["receipts_archive"] = pdf
    for label, path in [("frontend_settings", root / "frontend/.env"),
                        ("tunnel_settings", root / "tunnel_sozlama.txt")]:
        if path.is_file():
            sources[label] = path
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    if postgres:
        # P6: a restore-proven pg_dump enters the bundle; the loose copy is removed afterwards.
        dump = backup_postgres(root, destination / ("pg_" + stamp) / ("restaron_" + stamp + ".dump"))
        try:
            bundle = create_bundle(None, destination / ("yangilashdan_oldin_" + stamp), sources, pg_dump=dump)
        finally:
            shutil.rmtree(dump.parent, ignore_errors=True)
    else:
        bundle = create_bundle(database, destination / ("yangilashdan_oldin_" + stamp), sources)
    manifest = verify_bundle(bundle)
    tables = manifest["baseline"]["tables"]
    if not {"categories", "menu_items"}.issubset(tables):
        raise ValueError("Bazada kategoriya yoki taom jadvali topilmadi. Ishchi baza yo‘lini tekshiring.")
    print("ZAXIRA TEKSHIRILDI:", bundle)
    print(f"Kategoriyalar: {tables['categories']['rows']}. Taomlar: {tables['menu_items']['rows']}.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path, default=ROOT / "backups")
    try:
        backup(ROOT, parser.parse_args().output_dir.resolve())
    except (OSError, ValueError, RuntimeError) as exc:
        print(f"XATO: {exc}", file=sys.stderr)
        sys.exit(1)
