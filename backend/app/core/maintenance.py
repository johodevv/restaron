"""Bounded housekeeping and hourly backups; business records are never deleted."""
import asyncio
from datetime import datetime, timedelta, timezone
import logging
import json
import os
import re
from pathlib import Path
import shutil
from sqlalchemy import delete, func
from app.core.config import settings, BACKEND_DIR, runtime_path

logger = logging.getLogger('maintenance')
backup_state = {'last_success_at': None, 'last_error': None, 'last_attempt_at': None,
                'local_success_at': None, 'extra_success_at': None}


def backup_root():
    return Path(runtime_path(os.getenv('BACKUP_DIR') or settings.BACKUP_DIR))


def backup_status(now=None):
    now = now or datetime.now(timezone.utc)
    # Reload persisted results after a server restart. No private paths are exposed.
    state = dict(backup_state)
    if state['last_attempt_at'] is None:
        try:
            saved = json.loads((backup_root()/'backup-status.json').read_text(encoding='utf-8'))
            state.update({k:saved[k] for k in state if k in saved})
        except (OSError, ValueError, TypeError):
            pass
    age = None
    try:
        age = max(0, (now-datetime.fromisoformat(state['last_success_at'])).total_seconds())
    except (ValueError, TypeError):
        pass
    return {**state, 'age_seconds': round(age,1) if age is not None else None,
            'stale': age is None or age > 7200,
            'status': 'missing' if age is None else 'stale' if age > 7200 else 'current',
            'extra_configured': bool(os.getenv('BACKUP_EXTRA_DIR', settings.BACKUP_EXTRA_DIR)),
            'independent_copy_status': 'not_verified'}


def _persist_backup_status():
    root = backup_root()
    root.mkdir(parents=True, exist_ok=True)
    pending = root/'backup-status.json.pending'
    pending.write_text(json.dumps(backup_state, indent=2), encoding='utf-8')
    os.replace(pending, root/'backup-status.json')


async def cleanup_technical_records(now=None):
    from app.core.database import write_session
    from app.models.idempotency import IdempotencyKey
    from app.models.token_revocation import TokenRevocation
    from app.models.print_job import PrintJob
    now = now or datetime.now(timezone.utc)
    async with write_session() as db:
        await db.execute(delete(TokenRevocation).where(TokenRevocation.expires_at < now.timestamp()))
        await db.execute(delete(IdempotencyKey).where(IdempotencyKey.created_at < now-timedelta(hours=24)))
        await db.execute(delete(PrintJob).where(PrintJob.status == 'done',
            func.coalesce(PrintJob.printed_at, PrintJob.created_at) < now-timedelta(days=7)))


def _backup_cycle():
    from tools.backup_db import main as backup_database
    from tools.recovery_bundle import create_bundle, verify_bundle
    from app.core.database import engine, is_sqlite
    if not is_sqlite:
        raise RuntimeError('PostgreSQL requires an externally configured pg_dump backup')
    result = backup_database()
    if result in (0, 2):
        backup_state['local_success_at'] = datetime.now(timezone.utc).isoformat()
    if result != 0:
        raise RuntimeError('Hourly database backup failed; inspect the backup log')
    root = backup_root()
    now = datetime.now(timezone.utc)
    bundles = []
    for candidate in sorted(root.glob('full_*'), reverse=True):
        if (not re.fullmatch(r'full_\d{8}T\d{12}Z', candidate.name) or candidate.is_symlink()
                or getattr(candidate,'is_junction',lambda:False)()):
            continue
        try:
            manifest = json.loads((candidate / 'manifest.json').read_text(encoding='utf-8'))
            datetime.fromisoformat(manifest['created_at'])
        except (OSError, ValueError, KeyError, TypeError):
            logger.warning('Incomplete/damaged recovery bundle retained for inspection: %s', candidate.name)
            continue
        bundles.append((candidate, manifest))
    # Do not rehash two weeks of media every hour. Verify the latest usable
    # bundle; older bundles are fully checked only before retention removes them.
    while bundles:
        try:
            verify_bundle(bundles[0][0])
            break
        except (OSError, ValueError):
            logger.warning('Damaged latest recovery bundle retained for inspection: %s', bundles[0][0].name)
            bundles.pop(0)
    latest = bundles[0][1] if bundles else None
    if latest is None or now-datetime.fromisoformat(latest['created_at']) >= timedelta(days=1):
        sources = {'uploads': settings.UPLOAD_DIR}
        pdf = Path(settings.PDF_ARCHIVE_DIR or Path(BACKEND_DIR)/'receipts_archive/PDFs')
        if pdf.parent.is_dir():sources['receipts_archive'] = pdf.parent
        for label, path in [('settings', Path(BACKEND_DIR)/'.env'),
                            ('tunnel_settings', Path(BACKEND_DIR).parent/'tunnel_sozlama.txt')]:
            if path.is_file():sources[label] = path
        bundle = root / ('full_' + now.strftime('%Y%m%dT%H%M%S%fZ'))
        create_bundle(engine.url.database, bundle, sources)
    else:
        bundle = bundles[0][0]
    extra = os.getenv('BACKUP_EXTRA_DIR', settings.BACKUP_EXTRA_DIR)
    if extra:
        external = Path(runtime_path(extra)) / bundle.name
        if external.is_symlink() or getattr(external,'is_junction',lambda:False)():
            raise ValueError('Linked backup bundles cannot be replaced')
        try:
            copied = verify_bundle(external) == verify_bundle(bundle)
        except (OSError, ValueError):
            copied = False
        if not copied:
            # Resume an interrupted copy of this uniquely named bundle.
            shutil.copytree(bundle, external, dirs_exist_ok=True)
            verify_bundle(external)
        backup_state['extra_success_at'] = now.isoformat()
    # Only verified full bundles created by this worker are eligible for expiry.
    for bundle, manifest in bundles:
        if bundle.is_symlink() or bundle.resolve().parent != root:
            continue
        if now-datetime.fromisoformat(manifest['created_at']) > timedelta(days=14):
            verify_bundle(bundle)
            shutil.rmtree(bundle)
    backup_state.update(last_success_at=now.isoformat(), last_error=None)


def backup_cycle():
    backup_state['last_attempt_at'] = datetime.now(timezone.utc).isoformat()
    try:
        _backup_cycle()
    except Exception:
        backup_state['last_error'] = 'Scheduled backup failed; inspect the server log'
        raise
    finally:
        try:
            _persist_backup_status()
        except OSError:
            backup_state['last_error'] = 'Backup status could not be saved; inspect the server log'
            logger.exception('Backup status persistence failed')


async def maintenance_loop(interval=3600):
    # Delay the first cycle: startup/restore must not run backups or housekeeping
    # before schema initialization and normal request handling have completed.
    delay = min(interval, 60)
    while True:
        await asyncio.sleep(delay)
        delay = interval
        try:
            await cleanup_technical_records()
            await asyncio.to_thread(backup_cycle)
        except asyncio.CancelledError:
            raise
        except Exception:
            backup_state['last_error'] = 'Scheduled maintenance failed; inspect the server log'
            logger.exception('Scheduled maintenance failed')
