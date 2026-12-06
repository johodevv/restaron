"""SQLite → PostgreSQL ko'chirish (P3).

    python tools/sqlite_to_postgres.py --sqlite zaxira/restaron_....db [--check-only] [--allow-legacy]

Target: DATABASE_URL from .env (or the variable named by --target-env); it must be
a PostgreSQL database on this computer and must hold no records. The password is
never taken from the command line.

1. The SQLite file is copied with SQLite's backup API (the original is only read)
   and the copy is brought to the current schema, as a server start would do.
2. Every value is checked against the PostgreSQL schema first: text length,
   types, dates, required columns, NUL characters. Any problem stops the run.
   Tables and columns the application no longer uses are listed; their data is
   not copied (it stays in the SQLite file), so they need --allow-legacy.
3. Everything is copied in ONE transaction. Before COMMIT the records are read
   back inside that transaction and compared table by table: row counts, a
   checksum of every row and the sum of every numeric column, plus sales by
   payment type. Any difference rolls everything back and PostgreSQL stays empty.
4. ID counters are set past the copied ids.

The report holds counts, sums, table and column names and ids only — no
names, phone numbers or other personal data.
"""
import argparse
from contextlib import closing
from datetime import date, datetime, time, timezone
from decimal import Decimal
import enum
import hashlib
import importlib
import json
import os
from pathlib import Path
import pkgutil
import shutil
import sqlite3
import sys
import tempfile

BACKEND = Path(__file__).resolve().parents[1]
LOCAL_HOSTS = ('127.0.0.1', 'localhost', '::1')
BATCH = 1000
INT32 = (-2**31, 2**31 - 1)
INT64 = (-2**63, 2**63 - 1)


class MigrationError(RuntimeError):
    pass


def load_metadata():
    if str(BACKEND) not in sys.path:
        sys.path.insert(0, str(BACKEND))
    import app.models
    for module in pkgutil.iter_modules(app.models.__path__):
        importlib.import_module('app.models.' + module.name)
    from app.core.database import Base
    return Base.metadata


def upgrade_schema(connection, metadata):
    """The same steps as app.core.database.create_tables, on a sync connection."""
    from app.core.database import _sync_schema_migrations, _sync_database_indexes
    from app.core.staff_history_migration import allow_historical_ledger_actors
    metadata.create_all(connection)
    _sync_schema_migrations(connection)
    allow_historical_ledger_actors(connection)
    _sync_database_indexes(connection)


def snapshot(source, workdir):
    """A consistent private copy of the SQLite file, brought to the current schema."""
    source = Path(source).resolve(strict=True)
    copy = Path(workdir) / 'source.db'
    with closing(sqlite3.connect(source.as_uri() + '?mode=ro', uri=True, timeout=10)) as src:
        with closing(sqlite3.connect(copy)) as dst:
            src.backup(dst)
            dst.execute('PRAGMA journal_mode=DELETE')
    from sqlalchemy import create_engine
    engine = create_engine('sqlite:///' + copy.as_posix())
    try:
        with engine.begin() as connection:
            upgrade_schema(connection, load_metadata())
    finally:
        engine.dispose()
    return copy


# --- values -----------------------------------------------------------------

def normalize(value):
    """One text form per value, identical for both databases."""
    if value is None:
        return None
    if isinstance(value, enum.Enum):
        return normalize(value.value)
    if isinstance(value, bool):
        return 'true' if value else 'false'
    if isinstance(value, (int, float, Decimal)):
        number = Decimal(str(value))
        return format(number.normalize(), 'f') if number.is_finite() else str(number)
    if isinstance(value, (datetime, date, time)):
        return value.isoformat()
    if isinstance(value, (dict, list)):
        return json.dumps(value, sort_keys=True, ensure_ascii=True, default=normalize)
    if isinstance(value, (bytes, bytearray, memoryview)):
        return bytes(value).hex()
    return str(value)


def number(value):
    return Decimal(str(value.value if isinstance(value, enum.Enum) else value))


class Table:
    """How one model table is read from SQLite and checked for PostgreSQL."""

    def __init__(self, table, sqlite_columns):
        from sqlalchemy.dialects import sqlite, postgresql
        self.table = table
        self.columns = [c for c in table.columns if c.name in sqlite_columns]
        self.keys = [c for c in table.primary_key.columns]
        if not self.keys:
            raise MigrationError(f'{table.name}: no primary key')
        lite, pg = sqlite.dialect(), postgresql.psycopg2.dialect()
        self.processors = [c.type.dialect_impl(lite).result_processor(lite, None) for c in self.columns]
        self.targets = [c.type.dialect_impl(pg) for c in self.columns]
        self.numeric = [c.name for c, t in zip(self.columns, self.targets) if _kind(t) in ('int', 'float', 'numeric')]

    def select_sql(self):
        names = ', '.join(_q(c.name) for c in self.columns)
        order = ', '.join(_q(c.name) for c in self.keys)
        return f'SELECT {names} FROM {_q(self.table.name)} ORDER BY {order}'

    def rows(self, db, problems):
        """Processed rows (dicts); problems are counted per (column, kind)."""
        cursor = db.execute(self.select_sql())
        while raw_rows := cursor.fetchmany(BATCH):
            for raw in raw_rows:
                row, bad = {}, False
                for column, process, target, raw_value in zip(self.columns, self.processors, self.targets, raw):
                    try:
                        value = process(raw_value) if process and raw_value is not None else raw_value
                    except Exception:
                        problems.add(self, column, 'unreadable', raw)
                        bad = True
                        continue
                    # SQLite may keep a whole number as REAL (2.0); PostgreSQL wants 2.
                    if _kind(target) == 'int' and isinstance(value, float) and value.is_integer():
                        value = int(value)
                    kind = check(column, target, value, raw_value=raw_value)
                    if kind:
                        problems.add(self, column, kind, raw)
                        bad = True
                    row[column.name] = value
                if not bad:
                    yield row

    def key_of(self, raw):
        return [raw[self.columns.index(k)] for k in self.keys if k in self.columns]


def _q(name):
    return '"' + name.replace('"', '""') + '"'


def _kind(target):
    from sqlalchemy import types
    if isinstance(target, types.Boolean):
        return 'bool'
    if isinstance(target, types.Enum):
        return 'enum'
    if isinstance(target, types.Integer):
        return 'int'
    if isinstance(target, types.Float):
        return 'float'
    if isinstance(target, types.Numeric):
        return 'numeric'
    if isinstance(target, (types.DateTime, types.Date, types.Time)):
        return 'datetime'
    if isinstance(target, types.JSON):
        return 'json'
    if isinstance(target, (types.String, types.Text)):
        return 'text'
    return 'other'


def check(column, target, value, raw_value=None):
    """None if PostgreSQL will store `value` unchanged, else the kind of problem."""
    from sqlalchemy import types
    if value is None:
        required = not column.nullable and not (column.primary_key and column.autoincrement in (True, 'auto'))
        return 'missing_required' if required else None
    kind = _kind(target)
    if kind == 'bool':
        return None if raw_value in (0, 1, True, False) else 'not_boolean'
    if kind == 'int':
        if isinstance(value, bool) or not isinstance(value, int):
            return 'not_integer'
        low, high = INT64 if isinstance(target, types.BigInteger) else INT32
        return None if low <= value <= high else 'integer_out_of_range'
    if kind in ('float', 'numeric'):
        return None if isinstance(value, (int, float, Decimal)) and not isinstance(value, bool) else 'not_number'
    if kind == 'datetime':
        return None if isinstance(value, (datetime, date, time)) else 'not_datetime'
    if kind == 'enum':
        return None if isinstance(value, enum.Enum) or value in target.enums else 'unknown_enum_value'
    if kind == 'text':
        if not isinstance(value, str):
            return 'not_text'
        if '\x00' in value:
            return 'nul_character'
        if getattr(target, 'length', None) and len(value) > target.length:
            return 'text_too_long'
    if kind == 'json' and isinstance(value, str) and '\\u0000' in value:
        return 'nul_character'
    return None


class Problems:
    def __init__(self):
        self.items = {}

    def add(self, table, column, kind, raw):
        entry = self.items.setdefault((table.table.name, column.name, kind), {'count': 0, 'ids': []})
        entry['count'] += 1
        if len(entry['ids']) < 5:
            entry['ids'].append(table.key_of(raw))

    def report(self):
        return [{'table': t, 'column': c, 'problem': k, **v} for (t, c, k), v in sorted(self.items.items())]


class Summary:
    """Row count, row checksum and numeric column sums of one table."""

    def __init__(self, table):
        self.table = table
        self.rows = 0
        self.digest = hashlib.sha256()
        self.sums = {name: Decimal(0) for name in table.numeric}

    def add(self, row):
        self.rows += 1
        self.digest.update(json.dumps([normalize(row[c.name]) for c in self.table.columns]).encode() + b'\n')
        for name in self.sums:
            if row[name] is not None:
                self.sums[name] += number(row[name])

    def result(self):
        return {'rows': self.rows, 'sha256': self.digest.hexdigest(),
                'sums': {k: format(v.normalize(), 'f') for k, v in self.sums.items()}}


SALES_COLUMNS = ('total', 'cash_amount', 'card_amount', 'click_amount', 'debt_amount', 'advance_amount')


class Sales:
    """Paid, not cancelled orders by payment type — the figures an owner checks."""

    def __init__(self):
        self.count = 0
        self.sums = {name: Decimal(0) for name in SALES_COLUMNS}

    def add(self, row):
        status = row.get('status')
        status = status.value if isinstance(status, enum.Enum) else status
        if row.get('is_paid') and str(status).upper() != 'CANCELLED':
            self.count += 1
            for name in self.sums:
                if row.get(name) is not None:
                    self.sums[name] += number(row[name])

    def result(self):
        return {'paid_orders': self.count, **{k: format(v.normalize(), 'f') for k, v in self.sums.items()}}


# --- source -----------------------------------------------------------------

def inspect_source(copy, metadata):
    """Check every value; returns (tables, problems, legacy, summaries, sales)."""
    with closing(sqlite3.connect(Path(copy).as_uri() + '?mode=ro', uri=True)) as db:
        integrity = db.execute('PRAGMA integrity_check').fetchone()[0]
        foreign = {}
        for table, _, parent, _ in db.execute('PRAGMA foreign_key_check').fetchall():
            foreign[f'{table} -> {parent}'] = foreign.get(f'{table} -> {parent}', 0) + 1
        present = [r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%' ORDER BY name")]
        legacy = {'tables': {}, 'columns': {}}
        tables, problems, summaries, sales = {}, Problems(), {}, Sales()
        for name in present:
            if name not in metadata.tables:
                rows = db.execute(f'SELECT count(*) FROM {_q(name)}').fetchone()[0]
                if rows:
                    legacy['tables'][name] = rows
                continue
            columns = [r[1] for r in db.execute(f'PRAGMA table_info({_q(name)})')]
            model = metadata.tables[name]
            for column in columns:
                if column not in model.columns:
                    used = db.execute(f"SELECT count(*) FROM {_q(name)} WHERE {_q(column)} IS NOT NULL "
                                      f"AND {_q(column)} NOT IN (0, '')").fetchone()[0]
                    if used:
                        legacy['columns'][f'{name}.{column}'] = used
            tables[name] = Table(model, set(columns))
            summary = summaries[name] = Summary(tables[name])
            for row in tables[name].rows(db, problems):
                summary.add(row)
                if name == 'orders':
                    sales.add(row)
    return {'integrity': integrity, 'foreign_key_violations': foreign}, tables, problems, legacy, summaries, sales


# --- target -----------------------------------------------------------------

def target_engine(url):
    from sqlalchemy import create_engine
    from sqlalchemy.engine import make_url
    url = make_url(url)
    if url.get_backend_name() != 'postgresql':
        raise MigrationError('Target DATABASE_URL is not PostgreSQL')
    if (url.host or '127.0.0.1') not in LOCAL_HOSTS:
        raise MigrationError('Target PostgreSQL must be on this computer')
    return create_engine(url.set(drivername='postgresql+psycopg2'), connect_args={'options': '-c timezone=UTC'})


def ensure_empty(connection):
    from sqlalchemy import text
    names = connection.execute(text("SELECT tablename FROM pg_tables WHERE schemaname = 'public'")).scalars().all()
    for name in names:
        if connection.execute(text(f'SELECT EXISTS (SELECT 1 FROM public.{_q(name)})')).scalar():
            raise MigrationError(f'Target database already holds records (table {name}); use a new, empty database')


def load(connection, copy, metadata, tables):
    """Insert every row; foreign keys that form a cycle are filled in afterwards."""
    from sqlalchemy import update, text
    from sqlalchemy.schema import sort_tables_and_constraints
    order = sort_tables_and_constraints([metadata.tables[n] for n in tables])
    cyclic = [fk for table, fks in order if table is None for fk in fks]
    deferred = {}
    for fk in cyclic:
        for column in fk.columns:
            if not column.nullable:
                raise MigrationError(f'{fk.parent.name}.{column.name}: required column in a foreign key cycle')
            deferred.setdefault(fk.parent.name, set()).add(column.name)
    later = {}
    with closing(sqlite3.connect(Path(copy).as_uri() + '?mode=ro', uri=True)) as db:
        for table, _ in order:
            if table is None or table.name not in tables:
                continue
            spec, batch, holds = tables[table.name], [], deferred.get(table.name, set())
            problems = Problems()
            for row in spec.rows(db, problems):
                if holds:
                    values = {c: row[c] for c in holds if row.get(c) is not None}
                    if values:
                        later.setdefault(table.name, []).append(({k.name: row[k.name] for k in spec.keys}, values))
                    row = {**row, **{c: None for c in holds}}
                batch.append(row)
                if len(batch) >= BATCH:
                    connection.execute(table.insert(), batch)
                    batch = []
            if batch:
                connection.execute(table.insert(), batch)
            if problems.items:
                raise MigrationError('Source changed between check and copy')
    for name, entries in later.items():
        table = metadata.tables[name]
        for key, values in entries:
            connection.execute(update(table).where(*[table.c[k] == v for k, v in key.items()]).values(**values))
    # ID counters continue after the copied ids.
    for name in tables:
        for column in metadata.tables[name].primary_key.columns:
            sequence = connection.execute(text('SELECT pg_get_serial_sequence(:t, :c)'),
                                          {'t': 'public.' + _q(name), 'c': column.name}).scalar()
            if sequence:
                connection.execute(text(f'SELECT setval(:s, COALESCE((SELECT max({_q(column.name)}) FROM public.{_q(name)}), 0) + 1, false)'),
                                   {'s': sequence})


def read_back(connection, metadata, tables):
    """Summaries of what PostgreSQL holds, read in the copying transaction."""
    from sqlalchemy import select
    summaries, sales = {}, Sales()
    for name, spec in tables.items():
        table = metadata.tables[name]
        summary = summaries[name] = Summary(spec)
        result = connection.execute(select(*[table.c[c.name] for c in spec.columns]).order_by(*[table.c[k.name] for k in spec.keys]))
        for row in result.mappings():
            summary.add(row)
            if name == 'orders':
                sales.add(row)
    return summaries, sales


# --- run --------------------------------------------------------------------

def migrate(sqlite_path, target_url, *, check_only=False, allow_legacy=False):
    """Returns the report dict; raises MigrationError when nothing was committed."""
    metadata = load_metadata()
    report = {'started_at': datetime.now(timezone.utc).isoformat(), 'source': Path(sqlite_path).name,
              'committed': False}
    workdir = Path(tempfile.mkdtemp(prefix='restaron_p3_'))
    try:
        copy = snapshot(sqlite_path, workdir)
        health, tables, problems, legacy, source, source_sales = inspect_source(copy, metadata)
        report.update(source_health=health, problems=problems.report(), legacy=legacy,
                      tables={n: {'sqlite': s.result()} for n, s in source.items()},
                      sales={'sqlite': source_sales.result()})
        stop = []
        if health['integrity'] != 'ok':
            stop.append('SQLite integrity check failed')
        if health['foreign_key_violations']:
            stop.append('SQLite has broken references')
        if problems.items:
            stop.append('Some values do not fit PostgreSQL')
        if (legacy['tables'] or legacy['columns']) and not allow_legacy:
            stop.append('Unused old tables/columns hold data; review them and run with --allow-legacy')
        report['stopped_because'] = stop
        if stop or check_only:
            return report
        engine = target_engine(target_url)
        try:
            with engine.connect() as connection:
                with connection.begin():
                    ensure_empty(connection)
                    upgrade_schema(connection, metadata)
                with connection.begin() as transaction:
                    load(connection, copy, metadata, tables)
                    target, target_sales = read_back(connection, metadata, tables)
                    differences = []
                    for name in tables:
                        report['tables'][name]['postgresql'] = target[name].result()
                        if target[name].result() != source[name].result():
                            differences.append(name)
                    report['sales']['postgresql'] = target_sales.result()
                    if target_sales.result() != source_sales.result():
                        differences.append('sales')
                    report['differences'] = differences
                    if differences:
                        transaction.rollback()
                        report['stopped_because'] = ['Copied records differ: ' + ', '.join(differences)]
                        return report
                with connection.begin():
                    connection.exec_driver_sql('ANALYZE')
                report['committed'] = True
        finally:
            engine.dispose()
        return report
    finally:
        shutil.rmtree(workdir, ignore_errors=True)  # the copy holds customer data


def print_report(report):
    print('=' * 64)
    print("  SQLite -> PostgreSQL ko'chirish hisoboti")
    print('=' * 64)
    for name, sides in report['tables'].items():
        lite = sides['sqlite']['rows']
        pg = sides.get('postgresql', {}).get('rows', '-')
        mark = 'OK' if sides.get('postgresql') == sides['sqlite'] else ('' if pg == '-' else 'FARQ')
        print(f'  {name:<32} {lite:>9} {pg:>9}  {mark}')
    sales = report['sales']['sqlite']
    print('-' * 64)
    print(f"  To'langan buyurtmalar: {sales['paid_orders']}   jami {sales['total']}")
    print(f"  naqd {sales['cash_amount']}  karta {sales['card_amount']}  click {sales['click_amount']}"
          f"  nasiya {sales['debt_amount']}  avans {sales['advance_amount']}")
    if 'postgresql' in report['sales']:
        print('  PostgreSQL:', 'bir xil' if report['sales']['postgresql'] == sales else 'FARQ BOR')
    for problem in report['problems']:
        print(f"  MUAMMO {problem['table']}.{problem['column']}: {problem['problem']} x{problem['count']} (id {problem['ids']})")
    for name, rows in report['legacy']['tables'].items():
        print(f'  Eski jadval (ko\'chirilmaydi): {name} - {rows} qator')
    for name, rows in report['legacy']['columns'].items():
        print(f'  Eski ustun (ko\'chirilmaydi): {name} - {rows} qatorda qiymat bor')
    for reason in report['stopped_because']:
        print('  TO\'XTATILDI:', reason)
    print('  NATIJA:', "ko'chirildi va tasdiqlandi" if report['committed'] else "PostgreSQL'ga hech narsa yozilmadi")
    print('=' * 64)


def main(argv=None):
    parser = argparse.ArgumentParser(description="RestAron: SQLite bazasini PostgreSQL'ga ko'chirish")
    parser.add_argument('--sqlite', required=True, help='SQLite fayli (masalan, eng oxirgi zaxira)')
    parser.add_argument('--target-env', default='DATABASE_URL', help="PostgreSQL manzili turgan o'zgaruvchi nomi")
    parser.add_argument('--report', help='JSON hisobot fayli')
    parser.add_argument('--check-only', action='store_true', help="faqat tekshirish, hech narsa yozmaslik")
    parser.add_argument('--allow-legacy', action='store_true', help="ishlatilmaydigan eski jadval/ustunlarni ko'chirmaslikka rozilik")
    args = parser.parse_args(argv)
    if str(BACKEND) not in sys.path:
        sys.path.insert(0, str(BACKEND))
    target = os.getenv(args.target_env)
    if not target and args.target_env == 'DATABASE_URL':
        from app.core.config import settings
        target = settings.DATABASE_URL
    if not target:
        print(f"[XATOLIK] {args.target_env} topilmadi", file=sys.stderr)
        return 1
    try:
        report = migrate(args.sqlite, target, check_only=args.check_only, allow_legacy=args.allow_legacy)
    except MigrationError as exc:
        print(f'[XATOLIK] {exc}', file=sys.stderr)
        return 3
    print_report(report)
    path = Path(args.report or f"kochirish_hisoboti_{datetime.now():%Y%m%d_%H%M%S}.json")
    path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')
    print('  Hisobot:', path)
    return 0 if report['committed'] or (args.check_only and not report['stopped_because']) else 2


if __name__ == '__main__':
    sys.exit(main())
