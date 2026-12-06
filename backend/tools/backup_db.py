"""
RestAron - Ma'lumotlar bazasini xavfsiz zaxira qilish (Backup) skripti
1. SQLite backup API orqali server ishlab turganda ham ma'lumotlar bazasining
   to'liq yaxlit nusxasini yaratadi (backend/zaxira/restaron_YYYYMMDD_HHMM.db).
2. Nusxaning yaxlitligini PRAGMA integrity_check orqali tekshiradi.
   Agar 'ok' bo'lmasa, nusxa 'XATO_' prefiksi bilan saqlanadi va xato kodi (1) bilan chiqiladi.
3. Saqlash (retention) qoidasi:
   - Oxirgi 48 soatdagi barcha soatlik nusxalar saqlanadi.
   - 48 soatdan 14 kungacha bo'lgan davrda har kun uchun bittadan nusxa saqlanadi.
   - 14 kundan eski nusxalar avtomatik o'chiriladi.
4. BACKUP_EXTRA_DIR mavjud bo'lsa:
   - Nusxa qo'shimcha papkaga (tashqi disk / fleshka) ko'chiriladi.
   - receipts_archive va uploads papkalaridagi o'zgargan fayllar sinxronlanadi.
"""
import os
import sys
import re
import shutil
import sqlite3
import logging
from pathlib import Path
from datetime import datetime, timedelta
from typing import Optional, List, Tuple, Dict

# Agar python-dotenv mavjud bo'lsa, .env ni yuklaymiz
try:
    from dotenv import load_dotenv
    _tools_dir = os.path.dirname(os.path.abspath(__file__))
    _backend_dir = os.path.abspath(os.path.join(_tools_dir, ".."))
    load_dotenv(os.path.join(_backend_dir, ".env"))
    load_dotenv(os.path.join(_backend_dir, "..", ".env"))
except Exception:
    pass

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)
logger = logging.getLogger("backup_db")

FILENAME_REGEX = re.compile(r"^restaron_(\d{4})(\d{2})(\d{2})_(\d{2})(\d{2})(?:_\d{8})?\.db$")


def format_size(size_bytes: int) -> str:
    """Baytlarni o'qishga qulay formatga o'tkazish (KB, MB)"""
    if size_bytes < 1024:
        return f"{size_bytes} bayt"
    elif size_bytes < 1024 * 1024:
        return f"{size_bytes / 1024:.1f} KB ({size_bytes:,} bayt)"
    else:
        return f"{size_bytes / (1024 * 1024):.2f} MB ({size_bytes:,} bayt)"


def check_sqlite_integrity(db_path: str) -> bool:
    """PRAGMA integrity_check bajarish va 'ok' ekanligini tasdiqlash"""
    try:
        from contextlib import closing
        with closing(sqlite3.connect(Path(db_path).resolve(strict=True).as_uri()+'?mode=ro', uri=True)) as conn:
            rows = conn.execute('PRAGMA integrity_check').fetchall()
            foreign_keys = conn.execute('PRAGMA foreign_key_check').fetchall()
        if rows == [('ok',)] and not foreign_keys:
            return True
        logger.error('Database integrity or foreign-key verification failed')
        return False
    except Exception as e:
        logger.error(f"Integrity check vaqtida istisno yuz berdi: {e}")
        return False


def create_sqlite_backup(src_db: str, dst_db: str) -> None:
    """SQLite backup API yordamida jonli bazadan xavfsiz nusxa olish"""
    src_conn = sqlite3.connect(Path(src_db).resolve(strict=True).as_uri()+'?mode=ro', uri=True)
    dst_conn = sqlite3.connect(dst_db)
    try:
        with dst_conn:
            src_conn.backup(dst_conn)
        if dst_conn.execute('PRAGMA journal_mode=DELETE').fetchone()[0] != 'delete':
            raise ValueError('Backup could not be finalized as a standalone database')
    finally:
        dst_conn.close()
        src_conn.close()


def clean_retention_backups(
    backup_dir: str,
    now: Optional[datetime] = None,
    *, pattern=None, verify=None, remove=None,
) -> Tuple[List[str], List[str]]:
    """
    Saqlash (retention) qoidasi:
    - Oxirgi 48 soat: barcha nusxalar saqlanadi.
    - 48 soatdan 14 kungacha: har bir kun uchun faqat 1 ta (eng oxirgi) nusxa saqlanadi.
    - 14 kundan eski: barchasi o'chiriladi.
    Qaytaradi: (saqlangan_fayllar, ochirilgan_fayllar)

    pattern/verify/remove: PostgreSQL dumps use their own name pattern, checksum
    check and sidecar removal (tools/pg_backup.py); SQLite files by default.
    """
    pattern = pattern or FILENAME_REGEX
    verify = verify or check_sqlite_integrity
    remove = remove or os.remove
    if now is None:
        now = datetime.now()

    cutoff_48h = now - timedelta(hours=48)
    cutoff_14d = now - timedelta(days=14)

    if not os.path.exists(backup_dir):
        return [], []

    parsed_files: List[Tuple[datetime, str, str]] = []
    for fname in os.listdir(backup_dir):
        m = pattern.match(fname)
        if m:
            year, month, day, hour, minute = map(int, m.groups())
            try:
                dt = datetime(year, month, day, hour, minute)
                full_path = os.path.join(backup_dir, fname)
                candidate = Path(full_path)
                if candidate.is_symlink() or not candidate.is_file() or candidate.resolve().parent != Path(backup_dir).resolve():
                    continue
                parsed_files.append((dt, fname, full_path))
            except ValueError:
                continue

    # Sanasi bo'yicha saralash (eng yangisi oldinda)
    parsed_files.sort(key=lambda x: (x[0], x[1]), reverse=True)

    kept: List[str] = []
    deleted: List[str] = []

    # 48h va 14d oralig'i uchun kunlik guruhlash (YYYY-MM-DD -> [files])
    daily_groups: Dict[str, List[Tuple[datetime, str, str]]] = {}

    for dt, fname, fpath in parsed_files:
        if dt >= cutoff_48h:
            # 1. Oxirgi 48 soatdagi barcha nusxalar
            kept.append(fname)
        elif dt >= cutoff_14d:
            # 2. 48 soatdan 14 kungacha: kunga qarab guruhlaymiz
            day_key = dt.strftime("%Y-%m-%d")
            daily_groups.setdefault(day_key, []).append((dt, fname, fpath))
        else:
            # 3. 14 kundan eski: o'chirish
            deleted.append(fpath)

    # Kunlik guruhlardan har bir kun uchun faqat bittasini (eng oxirgisini) qoldiramiz
    for day_key, group in daily_groups.items():
        # group allaqachon sana bo'yicha kamayish tartibida
        kept.append(group[0][1])  # birinchisini qoldiramiz
        for _, _, old_fpath in group[1:]:
            deleted.append(old_fpath)

    # Eskirgan fayllarni o'chirish
    removed = []
    for fpath in deleted:
        try:
            if os.path.exists(fpath) and verify(fpath):
                remove(fpath)
                removed.append(fpath)
                logger.info(f"Eski zaxira o'chirildi (retention): {os.path.basename(fpath)}")
            else:
                kept.append(os.path.basename(fpath))
                logger.warning('Unverified old backup retained for inspection: %s', os.path.basename(fpath))
        except Exception as e:
            logger.warning(f"Eski zaxirani o'chirib bo'lmadi ({fpath}): {e}")

    return kept, removed


def sync_extra_directory(
    new_backup_path: str,
    backend_dir: str,
    extra_dir: str,
    *, uploads_dir: Optional[str] = None, receipts_dir: Optional[str] = None,
) -> bool:
    """
    BACKUP_EXTRA_DIR ko'rsatilgan bo'lsa:
    - Yangi zaxira faylini nusxalash.
    - receipts_archive va uploads papkalaridagi yangi/o'zgargan fayllarni nusxalash.
    Asosiy zaxirani to'xtatmasligi uchun har qanday xatolik ushlanadi va logga yoziladi.
    """
    try:
        if not extra_dir or not extra_dir.strip():
            return True

        extra_dir = os.path.expanduser(os.path.expandvars(extra_dir.strip()))
        from pathlib import Path
        target = Path(extra_dir).resolve()
        sources = [Path(new_backup_path).resolve().parent,
                   Path(uploads_dir or os.path.join(backend_dir, 'uploads')).resolve(),
                   Path(receipts_dir or os.path.join(backend_dir, 'receipts_archive')).resolve()]
        if any(target == source or target.is_relative_to(source) or source.is_relative_to(target)
               for source in sources):
            raise ValueError('Additional backup must not overlap database backups or media sources')
        os.makedirs(extra_dir, exist_ok=True)

        # 1. Bazaning yangi zaxirasini nusxalash
        backup_filename = os.path.basename(new_backup_path)
        dest_backup = os.path.join(extra_dir, backup_filename)
        shutil.copy2(new_backup_path, dest_backup)
        if not check_sqlite_integrity(dest_backup):
            raise ValueError('Additional database backup integrity check failed')
        logger.info(f"Qo'shimcha joyga nusxalandi: {dest_backup}")

        # 2. receipts_archive va uploads papkalarini sinxronlash
        for folder_name in ("receipts_archive", "uploads"):
            src_folder = ((uploads_dir if folder_name == 'uploads' else receipts_dir)
                          or os.path.join(backend_dir, folder_name))
            if not os.path.exists(src_folder):
                continue

            dst_folder = os.path.join(extra_dir, folder_name)
            os.makedirs(dst_folder, exist_ok=True)

            copied_count = 0
            for root, _, files in os.walk(src_folder):
                rel_dir = os.path.relpath(root, src_folder)
                target_sub = os.path.join(dst_folder, rel_dir) if rel_dir != "." else dst_folder

                for f in files:
                    s_file = os.path.join(root, f)
                    d_file = os.path.join(target_sub, f)

                    should_copy = False
                    if not os.path.exists(d_file):
                        should_copy = True
                    else:
                        s_stat = os.stat(s_file)
                        d_stat = os.stat(d_file)
                        if s_stat.st_mtime > d_stat.st_mtime + 1.0 or s_stat.st_size != d_stat.st_size:
                            should_copy = True

                    if should_copy:
                        os.makedirs(os.path.dirname(d_file), exist_ok=True)
                        shutil.copy2(s_file, d_file)
                        copied_count += 1

            if copied_count > 0:
                logger.info(f"BACKUP_EXTRA_DIR: {folder_name} ichidan {copied_count} ta o'zgargan fayl nusxalandi.")

        return True
    except Exception as e:
        logger.warning(f"BACKUP_EXTRA_DIR nusxalashda xatolik (asosiy zaxira ta'sirlanmadi): {e}")
        return False


def main() -> int:
    """Asosiy zaxira olish funksiyasi"""
    tools_dir = os.path.dirname(os.path.abspath(__file__))
    backend_dir = os.path.abspath(os.path.join(tools_dir, ".."))
    if backend_dir not in sys.path:
        sys.path.insert(0, backend_dir)
    from app.core.config import settings, runtime_path
    db_path = os.path.join(backend_dir, "restaron.db")
    backup_dir = runtime_path(os.getenv('BACKUP_DIR') or settings.BACKUP_DIR)

    # Muhit o'zgaruvchisidan DB yo'li o'zgargan bo'lsa tekshirish
    custom_db = os.getenv("SQLITE_DB_PATH")
    if custom_db:
        db_path = runtime_path(custom_db)
    else:
        from sqlalchemy.engine import make_url
        if backend_dir not in sys.path:
            sys.path.insert(0, backend_dir)
        from app.core.config import settings
        url = make_url(settings.DATABASE_URL)
        if url.get_backend_name() == 'postgresql':
            return postgres_main()
        if url.get_backend_name() != 'sqlite':
            logger.error('Faqat SQLite va PostgreSQL zaxirasi qo\'llab-quvvatlanadi')
            return 1
        db_path = url.database

    if not os.path.exists(db_path):
        logger.error(f"Asosiy ma'lumotlar bazasi topilmadi: {db_path}")
        return 1

    os.makedirs(backup_dir, exist_ok=True)

    now = datetime.now()
    timestamp_str = now.strftime("%Y%m%d_%H%M_%S%f")
    backup_filename = f"restaron_{timestamp_str}.db"
    backup_path = os.path.join(backup_dir, backup_filename)

    logger.info(f"Zaxira nusxa olinmoqda: {db_path} -> {backup_path}")

    try:
        create_sqlite_backup(db_path, backup_path)
    except Exception as e:
        logger.error(f"SQLite backup API orqali nusxa olishda xatolik: {e}")
        if os.path.exists(backup_path):
            try:
                os.remove(backup_path)
            except Exception:
                pass
        return 1

    # Yaxlitlik tekshiruvi (PRAGMA integrity_check)
    is_valid = check_sqlite_integrity(backup_path)
    if not is_valid:
        bad_filename = f"XATO_{backup_filename}"
        bad_path = os.path.join(backup_dir, bad_filename)
        try:
            if os.path.exists(bad_path):
                os.remove(bad_path)
            os.rename(backup_path, bad_path)
            logger.critical(f"PRAGMA integrity_check 'ok' qaytarmadi! Fayl saqlandi: {bad_path}")
        except Exception as rename_err:
            logger.critical(f"Xato faylni qayta nomlashda xatolik: {rename_err}")
        return 1

    # Natija: papka va hajmni chiqarish
    file_size = os.path.getsize(backup_path)
    formatted_sz = format_size(file_size)
    print("=" * 60)
    print("  RESTARON MA'LUMOTLAR BAZASI ZAXIRA NUSXASI YARATILDI")
    print("=" * 60)
    print(f"  Fayl:      {backup_filename}")
    print(f"  Papka:     {backup_dir}")
    print(f"  Hajmi:     {formatted_sz}")
    print(f"  Yaxlitlik: OK (PRAGMA integrity_check muvaffaqiyatli)")
    print("=" * 60)

    # Retention tozalash
    try:
        kept, deleted = clean_retention_backups(backup_dir, now)
        logger.info(f"Retention natijasi: {len(kept)} ta nusxa saqlab qolindi, {len(deleted)} ta eskilari tozalandi.")
    except Exception as e:
        logger.warning(f"Retention tozalashda xatolik: {e}")

    # BACKUP_EXTRA_DIR qo'shimcha nusxa olish
    extra_dir = os.getenv("BACKUP_EXTRA_DIR", settings.BACKUP_EXTRA_DIR)
    if extra_dir and extra_dir.strip():
        pdf_directory = runtime_path(os.getenv('PDF_ARCHIVE_DIR') or settings.PDF_ARCHIVE_DIR) if (os.getenv('PDF_ARCHIVE_DIR') or settings.PDF_ARCHIVE_DIR) else None
        if not sync_extra_directory(backup_path, backend_dir, runtime_path(extra_dir.strip()),
                uploads_dir=runtime_path(os.getenv('UPLOAD_DIR') or settings.UPLOAD_DIR),
                receipts_dir=os.path.dirname(pdf_directory.rstrip('/\\')) if pdf_directory else None):
            return 2

    return 0


def postgres_main() -> int:
    """Windows vazifasi (RESTARON_ZAXIRA_JADVAL.bat) PostgreSQL bazada ham shu faylni chaqiradi."""
    from app.core.maintenance import backup_cycle
    try:
        backup_cycle()
    except Exception as exc:
        logger.error(f"PostgreSQL zaxirasi olinmadi: {exc}")
        return 1
    print("PostgreSQL zaxirasi olindi va vaqtinchalik bazaga tiklab tekshirildi.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
