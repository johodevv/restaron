"""PostgreSQL backups: pg_dump, proven by a restore into a throwaway database.

Every dump is taken from one exported snapshot. In that same snapshot the row
count and a checksum of every table are recorded in a sidecar file
(`restaron_..._.dump.json`). The dump then counts as a backup only after it was
restored into a temporary database that shows exactly those counts and checksums.

Passwords reach pg_dump/pg_restore only through the PGPASSWORD environment
variable of the child process, never on a command line or in a file.
"""
from contextlib import closing
from datetime import datetime, timezone
import glob
import hashlib
import json
import os
from pathlib import Path
import re
import secrets
import shutil
import subprocess
import sys

DUMP_SUFFIX = '.dump'
SIDECAR_SUFFIX = '.dump.json'
FILENAME_REGEX = re.compile(r"^restaron_(\d{4})(\d{2})(\d{2})_(\d{2})(\d{2})(?:_\d{8})?\.dump$")
TOOL_TIMEOUT = 3600


class BackupError(RuntimeError):
    """A backup or restore step failed; the message holds no password."""


def connection_settings(url):
    """Connection fields of a SQLAlchemy URL string or object."""
    from sqlalchemy.engine import make_url
    url = make_url(url)
    if url.get_backend_name() != 'postgresql':
        raise BackupError('Not a PostgreSQL database URL')
    return {'host': url.host or '127.0.0.1', 'port': int(url.port or 5432),
            'user': url.username, 'password': url.password, 'dbname': url.database}


def connect(conn, dbname=None):
    import psycopg2
    return psycopg2.connect(host=conn['host'], port=conn['port'], user=conn['user'],
                            password=conn['password'], dbname=dbname or conn['dbname'], connect_timeout=10)


def tool_env(conn):
    env = {k: v for k, v in os.environ.items() if not k.startswith('PG')}
    env.update(PGHOST=conn['host'], PGPORT=str(conn['port']), PGCONNECT_TIMEOUT='10')
    if conn['user']:
        env['PGUSER'] = conn['user']
    if conn['password']:
        env['PGPASSWORD'] = conn['password']
    return env


def find_tool(name):
    """pg_dump / pg_restore: PG_BIN_DIR, then PATH, then the newest EDB install."""
    exe = name + ('.exe' if os.name == 'nt' else '')
    configured = os.getenv('PG_BIN_DIR')
    if not configured:
        try:
            from app.core.config import settings
            configured = settings.PG_BIN_DIR
        except Exception:
            configured = None
    if configured:
        candidate = Path(configured) / exe
        if candidate.is_file():
            return str(candidate)
        raise BackupError(f'{exe} not found in PG_BIN_DIR')
    found = shutil.which(name)
    if found:
        return found
    installs = glob.glob(os.path.join(os.environ.get('ProgramFiles', r'C:\Program Files'), 'PostgreSQL', '*', 'bin', exe))
    installs.sort(key=lambda p: int(re.sub(r'\D', '', Path(p).parent.parent.name) or 0), reverse=True)
    if installs:
        return installs[0]
    raise BackupError(f'{exe} not found; set PG_BIN_DIR to the PostgreSQL bin folder')


def run_tool(args, conn, timeout=TOOL_TIMEOUT):
    result = subprocess.run(args, env=tool_env(conn), capture_output=True, text=True,
                            timeout=timeout, encoding='utf-8', errors='replace')
    if result.returncode != 0:
        # pg tools print connection problems without the password.
        detail = (result.stderr or result.stdout).strip().splitlines()[-3:]
        raise BackupError(f'{Path(args[0]).name} failed: ' + ' | '.join(detail))
    return result.stdout


def check_tool_version(tool, server_version_num):
    output = subprocess.run([tool, '--version'], capture_output=True, text=True, timeout=30).stdout
    match = re.search(r'(\d+)(?:\.(\d+))?', output)
    if not match or int(match.group(1)) < server_version_num // 10000:
        raise BackupError(f'{Path(tool).name} is older than the PostgreSQL server; install a matching version')


def sha256(path):
    digest = hashlib.sha256()
    with Path(path).open('rb') as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b''):
            digest.update(chunk)
    return digest.hexdigest()


def _encode(value):
    if isinstance(value, (bytes, bytearray, memoryview)):
        return {'blob': bytes(value).hex()}
    if hasattr(value, 'isoformat'):
        return value.isoformat()
    return str(value)


MEDIA_COLUMNS = [('menu_items', 'image_url'), ('categories', 'image_url'),
                 ('restaurants', 'logo_url'), ('users', 'avatar_url')]


def inventory(cursor):
    """Row counts and ordered row checksums of every table in schema public."""
    cursor.execute("""SELECT c.relname FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace
                      WHERE n.nspname = 'public' AND c.relkind IN ('r', 'p') ORDER BY c.relname""")
    tables = {}
    for (name,) in cursor.fetchall():
        cursor.execute("""SELECT a.attname FROM pg_attribute a WHERE a.attrelid = %s::regclass
                          AND a.attnum > 0 AND NOT a.attisdropped ORDER BY a.attnum""", ('public.' + quote(name),))
        columns = [row[0] for row in cursor.fetchall()]
        cursor.execute("""SELECT a.attname FROM pg_index i JOIN pg_attribute a ON a.attrelid = i.indrelid
                          AND a.attnum = ANY(i.indkey) WHERE i.indrelid = %s::regclass AND i.indisprimary
                          ORDER BY array_position(i.indkey, a.attnum)""", ('public.' + quote(name),))
        keys = [row[0] for row in cursor.fetchall()]
        # The primary key is unique; without one, every column as text (json has no ordering).
        ordering = ', '.join([quote(c) for c in keys] or [quote(c) + '::text' for c in columns])
        digest, count = hashlib.sha256(), 0
        cursor.execute(f'SELECT {", ".join(quote(c) for c in columns)} FROM public.{quote(name)} ORDER BY {ordering}')
        while rows := cursor.fetchmany(2000):
            for row in rows:
                digest.update(json.dumps(list(row), ensure_ascii=True, default=_encode).encode() + b'\n')
                count += 1
        tables[name] = {'rows': count, 'sha256': digest.hexdigest()}
    media = set()
    for table, column in MEDIA_COLUMNS:
        if table in tables:
            cursor.execute("SELECT 1 FROM pg_attribute WHERE attrelid = %s::regclass AND attname = %s AND NOT attisdropped",
                           ('public.' + quote(table), column))
            if cursor.fetchone():
                cursor.execute(f"SELECT DISTINCT {quote(column)} FROM public.{quote(table)} WHERE {quote(column)} LIKE '/uploads/%%'")
                media.update(row[0] for row in cursor.fetchall())
    return {'engine': 'postgresql', 'tables': tables, 'media': sorted(media)}


def quote(identifier):
    return '"' + identifier.replace('"', '""') + '"'


def create_dump(url, output):
    """pg_dump into `output` (custom format) with the inventory of the same snapshot."""
    conn = connection_settings(url)
    output = Path(output)
    pending = output.with_name(output.name + '.pending')
    tool = find_tool('pg_dump')
    with closing(connect(conn)) as db:
        db.set_session(isolation_level='REPEATABLE READ', readonly=True)
        with db.cursor() as cursor:
            cursor.execute('SHOW server_version_num')
            server_version = int(cursor.fetchone()[0])
            check_tool_version(tool, server_version)
            cursor.execute('SELECT pg_export_snapshot()')
            snapshot = cursor.fetchone()[0]
            baseline = inventory(cursor)
            try:
                run_tool([tool, '--format=custom', '--no-owner', '--no-privileges', '--snapshot=' + snapshot,
                          '--file=' + str(pending), '--dbname=' + conn['dbname']], conn)
            except BaseException:
                pending.unlink(missing_ok=True)
                raise
        db.rollback()
    sidecar = {'version': 1, 'created_at': datetime.now(timezone.utc).isoformat(),
               'server_version_num': server_version, 'dump': output.name,
               'sha256': sha256(pending), 'baseline': baseline, 'verified_at': None}
    os.replace(pending, output)
    write_sidecar(output, sidecar)
    return sidecar


def sidecar_path(dump):
    return Path(str(dump)[:-len(DUMP_SUFFIX)] + SIDECAR_SUFFIX)


def write_sidecar(dump, data):
    target = sidecar_path(dump)
    pending = target.with_name(target.name + '.pending')
    pending.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding='utf-8')
    os.replace(pending, target)


def read_sidecar(dump):
    data = json.loads(sidecar_path(dump).read_text(encoding='utf-8'))
    if data.get('version') != 1 or data.get('baseline', {}).get('engine') != 'postgresql':
        raise BackupError('Unsupported backup description')
    return data


def check_file(dump):
    """The dump's bytes are the ones described by its sidecar."""
    data = read_sidecar(dump)
    if sha256(dump) != data['sha256']:
        raise BackupError('Backup checksum mismatch')
    return data


def _drop_database(conn, name):
    with closing(connect(conn, 'postgres')) as admin:
        admin.autocommit = True
        with admin.cursor() as cursor:
            cursor.execute(f'DROP DATABASE IF EXISTS {quote(name)} WITH (FORCE)')


def restore_into(url, dump, name):
    """Restore `dump` into the new, empty database `name` and return its inventory."""
    conn = connection_settings(url)
    with closing(connect(conn, 'postgres')) as admin:
        admin.autocommit = True
        with admin.cursor() as cursor:
            cursor.execute(f'CREATE DATABASE {quote(name)} TEMPLATE template0 ENCODING UTF8')
    run_tool([find_tool('pg_restore'), '--no-owner', '--no-privileges', '--exit-on-error',
              '--single-transaction', '--dbname=' + name, str(dump)], conn)
    with closing(connect(conn, name)) as db:
        db.set_session(readonly=True)
        with db.cursor() as cursor:
            return inventory(cursor)


def verify_dump(url, dump):
    """Restore into a throwaway database; it must match the recorded inventory."""
    data = check_file(dump)
    conn = connection_settings(url)
    name = f"{conn['dbname'][:40]}_verify_{secrets.token_hex(4)}"
    try:
        restored = restore_into(url, dump, name)
    finally:
        _drop_database(conn, name)
    if restored != data['baseline']:
        raise BackupError('Restored records differ from the recorded inventory')
    data['verified_at'] = datetime.now(timezone.utc).isoformat()
    write_sidecar(dump, data)
    return data


def hourly(url, backup_dir, now=None):
    """Take, prove and keep one hourly dump. Returns the dump path.

    A dump that fails its restore check is kept as XATO_<name> for inspection.
    """
    backup_dir = Path(backup_dir)
    backup_dir.mkdir(parents=True, exist_ok=True)
    now = now or datetime.now()
    dump = backup_dir / f"restaron_{now.strftime('%Y%m%d_%H%M_%S%f')}{DUMP_SUFFIX}"
    create_dump(url, dump)
    try:
        verify_dump(url, dump)
    except Exception:
        for path in (dump, sidecar_path(dump)):
            if path.exists():
                os.replace(path, path.with_name('XATO_' + path.name))
        raise
    return dump


def copy_verified(dump, directory):
    """Copy a dump and its sidecar to another folder; the copy must match byte for byte."""
    directory = Path(directory)
    directory.mkdir(parents=True, exist_ok=True)
    target = directory / Path(dump).name
    shutil.copy2(sidecar_path(dump), sidecar_path(target))
    shutil.copy2(dump, target)
    check_file(target)
    return target


def removable(dump):
    """Retention may delete only a dump that still matches its sidecar."""
    try:
        check_file(dump)
        return True
    except (OSError, ValueError, KeyError, BackupError):
        return False


def remove(dump):
    Path(dump).unlink()
    sidecar_path(dump).unlink(missing_ok=True)


def list_dumps(backup_dir):
    """Usable dumps, newest first: (name, path, created_at, size, verified)."""
    result = []
    for path in Path(backup_dir).glob('restaron_*' + DUMP_SUFFIX):
        if not FILENAME_REGEX.match(path.name) or path.is_symlink() or not path.is_file():
            continue
        try:
            data = read_sidecar(path)
        except (OSError, ValueError, KeyError, BackupError):
            continue
        result.append((path.name, path, datetime.fromisoformat(data['created_at']), path.stat().st_size,
                       bool(data.get('verified_at'))))
    result.sort(key=lambda row: row[2], reverse=True)
    return result


def restore_live(url, dump, stamp=None):
    """Replace the live database with `dump`; the old one is kept under a new name.

    Refuses while anything else is connected: stop the RestAron server first.
    Returns the name under which the previous database was kept.
    """
    data = check_file(dump)
    conn = connection_settings(url)
    live = conn['dbname']
    stamp = stamp or datetime.now().strftime('%Y%m%d_%H%M%S')
    staged, kept = f'{live[:30]}_restore_{stamp}', f'{live[:30]}_oldingi_{stamp}'
    with closing(connect(conn, 'postgres')) as admin:
        admin.autocommit = True
        with admin.cursor() as cursor:
            cursor.execute('SELECT count(*) FROM pg_stat_activity WHERE datname = %s AND pid <> pg_backend_pid()', (live,))
            if cursor.fetchone()[0]:
                raise BackupError("Baza ishlatilmoqda. Avval RestAron serverini to'xtating")
    try:
        restored = restore_into(url, dump, staged)
        if restored != data['baseline']:
            raise BackupError('Restored records differ from the recorded inventory')
    except BaseException:
        _drop_database(conn, staged)
        raise
    with closing(connect(conn, 'postgres')) as admin:
        admin.autocommit = True
        with admin.cursor() as cursor:
            cursor.execute(f'ALTER DATABASE {quote(live)} RENAME TO {quote(kept)}')
            try:
                cursor.execute(f'ALTER DATABASE {quote(staged)} RENAME TO {quote(live)}')
            except BaseException:
                cursor.execute(f'ALTER DATABASE {quote(kept)} RENAME TO {quote(live)}')
                raise
    return kept


def main(argv=None):
    import argparse
    backend = Path(__file__).resolve().parents[1]
    if str(backend) not in sys.path:
        sys.path.insert(0, str(backend))
    from app.core.config import settings, runtime_path
    parser = argparse.ArgumentParser(description='RestAron PostgreSQL zaxirasi')
    parser.add_argument('command', choices=['backup', 'verify', 'list'])
    parser.add_argument('dump', nargs='?')
    args = parser.parse_args(argv)
    backup_dir = runtime_path(os.getenv('BACKUP_DIR') or settings.BACKUP_DIR)
    if args.command == 'backup':
        print('Zaxira tayyor va tiklab tekshirildi:', hourly(settings.DATABASE_URL, backup_dir).name)
    elif args.command == 'verify':
        verify_dump(settings.DATABASE_URL, Path(args.dump))
        print('Zaxira tiklab tekshirildi:', Path(args.dump).name)
    else:
        for name, _, created, size, verified in list_dumps(backup_dir):
            print(f"{name}  {created:%d.%m.%Y %H:%M}  {size // 1024} KB  {'tekshirilgan' if verified else 'TEKSHIRILMAGAN'}")
    return 0


if __name__ == '__main__':
    sys.exit(main())
