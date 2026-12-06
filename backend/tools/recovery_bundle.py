"""Create and verify a private recovery bundle; restore only into an empty directory.

Contains credentials and business data. Keep bundles outside Git and restrict access.
The live database is opened read-only; SQLite's backup API includes committed WAL data.
No application lifespan or printer worker is started by this tool.
"""
import argparse
from contextlib import closing
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import shutil
import sqlite3


def sha256(path):
    digest = hashlib.sha256()
    with Path(path).open('rb') as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b''):
            digest.update(chunk)
    return digest.hexdigest()


def database_inventory(database, ordered=True):
    with closing(sqlite3.connect(Path(database).resolve(strict=True).as_uri() + '?mode=ro', uri=True)) as db:
        db.execute('PRAGMA query_only=ON')
        db.execute('BEGIN')
        integrity = [r[0] for r in db.execute('PRAGMA integrity_check')]
        foreign_keys = db.execute('PRAGMA foreign_key_check').fetchall()
        if integrity != ['ok'] or foreign_keys:
            raise ValueError('Database integrity or foreign-key verification failed')
        tables = {}
        for (name,) in db.execute("SELECT name FROM sqlite_master WHERE type='table' ORDER BY name"):
            quoted = '"' + name.replace('"', '""') + '"'
            columns = db.execute('PRAGMA table_info(' + quoted + ')').fetchall()
            keys = [column[1] for column in sorted(columns, key=lambda column: column[5]) if column[5]]
            names = keys + [column[1] for column in columns if column[1] not in keys]
            ordering = ','.join('"' + name.replace('"', '""') + '"' for name in names)
            rows = []  # Used only to verify bundles made by the original tool.
            digest = hashlib.sha256()
            count = 0
            query = 'SELECT * FROM ' + quoted + (' ORDER BY ' + ordering if ordered else '')
            for row in db.execute(query):
                encoded = json.dumps(row, ensure_ascii=True, default=lambda x: {'blob': x.hex()}, allow_nan=False)
                if ordered:
                    digest.update(encoded.encode() + b'\n')
                else:
                    rows.append(hashlib.sha256(encoded.encode()).digest())
                count += 1
            tables[name] = {'rows': count, 'sha256': digest.hexdigest() if ordered else hashlib.sha256(b''.join(sorted(rows))).hexdigest()}
        result = {'tables': tables, 'integrity': integrity}
        if ordered:
            result['inventory_ordering'] = 'primary_key_v2'
        if 'print_jobs' in tables:
            db.row_factory = sqlite3.Row
            result['print_inventory'] = [dict(r) for r in db.execute('''SELECT id, restaurant_id,
                order_id, ticket_type, printer_name, status, attempts, created_at, last_error
                FROM print_jobs WHERE status NOT IN ('done','cancelled') ORDER BY id''')]
        return result


def _safe_file(root, relative):
    path = root / relative
    resolved = path.resolve(strict=True)
    if not resolved.is_relative_to(root.resolve()) or path.is_symlink() or not resolved.is_file():
        raise ValueError('Unsafe bundle file: ' + str(relative))
    return path


def _pg_backup():
    try:
        from tools import pg_backup
    except ImportError:  # run as a script from the tools folder
        import pg_backup
    return pg_backup


def create_bundle(database, output, sources, *, pg_dump=None):
    """sources maps bundle labels to directories or files; never overwrites a bundle.

    PostgreSQL: `database` is None and `pg_dump` is an hourly dump that was already
    proven by a restore (tools/pg_backup.py); its recorded inventory is the baseline.
    """
    output = Path(output).resolve()
    if pg_dump is None:
        database = Path(database).resolve(strict=True)
    for label, source in sources.items():
        if label not in ('uploads', 'receipts_archive', 'settings', 'frontend_settings', 'tunnel_settings'):
            raise ValueError('Unknown recovery source')
        source = Path(source).resolve(strict=True)
        if output == source or output.is_relative_to(source):
            raise ValueError('Bundle cannot be placed inside its source')
    output.mkdir(parents=True, exist_ok=False)
    # An incomplete bundle intentionally has no manifest and cannot be restored.
    if pg_dump is not None:
        description = _pg_backup().check_file(pg_dump)
        if not description.get('verified_at'):
            raise ValueError('Only a restore-verified dump can enter a recovery bundle')
        shutil.copy2(pg_dump, output / 'database.dump')
        if sha256(output / 'database.dump') != description['sha256']:
            raise ValueError('Dump changed while it was copied; create a fresh bundle')
        baseline = description['baseline']
    else:
        with closing(sqlite3.connect(database.as_uri() + '?mode=ro', uri=True, timeout=5)) as src:
            with closing(sqlite3.connect(output / 'database.db')) as dst:
                src.backup(dst)
                # A WAL-mode source also copies its journal-mode header. Finalize
                # only this isolated copy so it has no machine-specific WAL/SHM files.
                if dst.execute('PRAGMA journal_mode=DELETE').fetchone()[0] != 'delete':
                    raise ValueError('Recovery database could not be finalized')
        baseline = database_inventory(output / 'database.db')
    for label, source in sources.items():
        source = Path(source).resolve(strict=True)
        if source.is_file():
            before = sha256(source)
            shutil.copy2(source, output / label)
            if before != sha256(output / label) or before != sha256(source):
                raise ValueError('Source changed during backup; create a fresh bundle')
        else:
            (output / label).mkdir()
            for entry in sorted(source.rglob('*')):
                if entry.is_symlink() or getattr(entry, 'is_junction', lambda: False)():
                    raise ValueError('Linked recovery sources are not supported')
                if not entry.is_file():
                    continue
                # Atomic PDF writes keep private staging files beside the final
                # archive. They may disappear at publish and are not receipts.
                if (label == 'receipts_archive' and entry.name.startswith('.receipt-')
                        and entry.name.endswith('.pending')):
                    continue
                relative = entry.relative_to(source)
                before = sha256(entry)
                target = output / label / relative
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(entry, target)
                if before != sha256(target) or before != sha256(entry):
                    raise ValueError('Source changed during backup; create a fresh bundle')
    manifest = {'version': 1, 'created_at': datetime.now(timezone.utc).isoformat(),
                'baseline': baseline, 'files': {}}
    for path in sorted(output.rglob('*')):
        if path.is_file():
            manifest['files'][path.relative_to(output).as_posix()] = sha256(path)
    (output / 'manifest.json').write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding='utf-8')
    verify_bundle(output)
    return output


def verify_bundle(bundle):
    bundle = Path(bundle).resolve(strict=True)
    manifest = json.loads(_safe_file(bundle, 'manifest.json').read_text(encoding='utf-8'))
    postgres = is_postgres(manifest)
    if manifest.get('version') != 1 or ('database.dump' if postgres else 'database.db') not in manifest.get('files', {}):
        raise ValueError('Unsupported or incomplete recovery bundle')
    for name, expected in manifest['files'].items():
        relative = Path(name)
        if relative.is_absolute() or '..' in relative.parts:
            raise ValueError('Unsafe manifest path')
        if sha256(_safe_file(bundle, relative)) != expected:
            raise ValueError('Recovery file checksum mismatch: ' + name)
    actual = {p.relative_to(bundle).as_posix() for p in bundle.rglob('*') if p.is_file()}
    if actual != set(manifest['files']) | {'manifest.json'}:
        raise ValueError('Unexpected files in recovery bundle')
    # A PostgreSQL dump's records were proven by a restore when it was taken;
    # matching checksums show these are the same bytes.
    if not postgres and database_inventory(bundle / 'database.db', ordered=manifest['baseline'].get('inventory_ordering') == 'primary_key_v2') != manifest['baseline']:
        raise ValueError('Restored records differ from the recorded baseline')
    if (bundle / 'uploads').is_dir():
        verify_media_references(bundle, manifest['baseline']['media'] if postgres else None)
    return manifest


def is_postgres(manifest):
    return manifest.get('baseline', {}).get('engine') == 'postgresql'


def verify_media_references(bundle, urls=None):
    """A matching inventory is insufficient if a snapshot points to missing media."""
    from urllib.parse import unquote, urlsplit
    if urls is not None:
        for url in urls:
            _safe_file(bundle, unquote(urlsplit(url).path).removeprefix('/'))
        return
    targets = [('menu_items', 'image_url'), ('categories', 'image_url'),
               ('restaurants', 'logo_url'), ('users', 'avatar_url')]
    with closing(sqlite3.connect((bundle/'database.db').as_uri()+'?mode=ro', uri=True)) as db:
        for table, column in targets:
            columns = {row[1] for row in db.execute(f'PRAGMA table_info("{table}")')}
            if column not in columns:
                continue
            for (url,) in db.execute(f'SELECT "{column}" FROM "{table}" WHERE "{column}" IS NOT NULL'):
                if not isinstance(url, str) or not url.startswith('/uploads/'):
                    continue
                relative = unquote(urlsplit(url).path).removeprefix('/')
                _safe_file(bundle, relative)


def restore_isolated(bundle, destination):
    manifest = verify_bundle(bundle)
    bundle, destination = Path(bundle).resolve(), Path(destination).resolve()
    if destination == bundle or destination.is_relative_to(bundle):
        raise ValueError('Restore destination overlaps the bundle')
    # Refuse even an existing empty directory: this is never a live restore command.
    destination.mkdir(parents=True, exist_ok=False)
    for name in manifest['files']:
        target = destination / name
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(_safe_file(bundle, name), target)
        if sha256(target) != manifest['files'][name]:
            raise ValueError('Restored file checksum mismatch')
    if not is_postgres(manifest) and database_inventory(destination / 'database.db', ordered=manifest['baseline'].get('inventory_ordering') == 'primary_key_v2') != manifest['baseline']:
        raise ValueError('Restored database content mismatch')
    return destination


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest='command', required=True)
    create = commands.add_parser('create')
    create.add_argument('--database', required=True)
    create.add_argument('--output', required=True)
    for name in ('uploads', 'receipts-archive', 'settings'):
        create.add_argument('--' + name)
    verify = commands.add_parser('verify')
    verify.add_argument('bundle')
    restore = commands.add_parser('restore-isolated')
    restore.add_argument('bundle')
    restore.add_argument('destination')
    args = parser.parse_args()
    if args.command == 'create':
        sources = {name: getattr(args, name) for name in ('uploads', 'receipts_archive', 'settings') if getattr(args, name)}
        result = create_bundle(args.database, args.output, sources)
    elif args.command == 'verify':
        result = {'verified': True, 'tables': len(verify_bundle(args.bundle)['baseline']['tables'])}
    else:
        result = restore_isolated(args.bundle, args.destination)
    print(json.dumps({'result': str(result)}))


if __name__ == '__main__':
    main()
