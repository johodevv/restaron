"""PostgreSQL -> SQLite teskari ko'chirish (P7, 2-qism).

    python tools/postgres_to_sqlite.py --output restaron_qaytish.db

Source: DATABASE_URL from .env (or the variable named by --source-env); it must be RestAron's PostgreSQL on this
computer. Output: a NEW SQLite file; an existing file is never overwritten.

1. The new file is built in a temporary name with the current schema, as a server start would build it.
2. Every table of the application is copied inside one REPEATABLE READ snapshot of PostgreSQL, so the copy is
   consistent even if something writes meanwhile.
3. Proof before the file is kept: for every table the row count, a checksum of every row and the sum of every
   numeric column are read back from SQLite and compared with the same snapshot, plus sales by payment type
   (the same summaries P3 uses). SQLite's integrity and foreign key checks must pass too.
4. Any difference deletes the temporary file; only a proven copy gets the requested name.

PostgreSQL is only read. The report holds counts, sums, table names and ids only — no personal data.
"""
import argparse
from contextlib import closing
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import sqlite3
import sys

BACKEND = Path(__file__).resolve().parents[1]
if str(BACKEND / 'tools') not in sys.path:
    sys.path.insert(0, str(BACKEND / 'tools'))
import sqlite_to_postgres as p3  # noqa: E402  (shared schema, summaries and checks)

BATCH = 1000


class ReverseError(RuntimeError):
    pass


def postgres_tables(connection, metadata):
    """Application tables PostgreSQL holds, with their columns; tables the app does not know are listed apart."""
    from sqlalchemy import text
    present = connection.execute(text(
        "SELECT table_name, column_name FROM information_schema.columns WHERE table_schema = 'public'")).all()
    columns = {}
    for table, column in present:
        columns.setdefault(table, set()).add(column)
    known = {name: p3.Table(metadata.tables[name], cols) for name, cols in columns.items() if name in metadata.tables}
    unknown = sorted(name for name in columns if name not in metadata.tables)
    return known, unknown


def copy_rows(source, target, metadata, tables):
    from sqlalchemy import select
    for name, spec in tables.items():
        table = metadata.tables[name]
        result = source.execution_options(yield_per=BATCH).execute(
            select(*[table.c[c.name] for c in spec.columns]).order_by(*[table.c[k.name] for k in spec.keys]))
        for part in result.mappings().partitions(BATCH):
            target.execute(table.insert(), [dict(row) for row in part])


def copy_to_sqlite(source_url, output):
    """Returns the report; raises ReverseError when no file was kept."""
    from sqlalchemy import create_engine, event
    output = Path(output).resolve()
    if output.exists():
        raise ReverseError(f'{output.name} already exists; a copy never overwrites a database')
    work = output.with_name(output.name + '.tmp')
    for leftover in (work, Path(str(work) + '-journal')):
        leftover.unlink(missing_ok=True)
    metadata = p3.load_metadata()
    report = {'started_at': datetime.now(timezone.utc).isoformat(), 'output': output.name, 'kept': False}
    source_engine = p3.target_engine(source_url)  # the same "local PostgreSQL only" rule as P3
    lite = create_engine('sqlite:///' + work.as_posix())

    @event.listens_for(lite, 'connect')
    def _plain_journal(dbapi, _):
        dbapi.execute('PRAGMA journal_mode=DELETE')  # one self-contained file, no -wal beside it

    try:
        with lite.begin() as target:
            p3.upgrade_schema(target, metadata)
        with source_engine.connect() as source:
            source = source.execution_options(isolation_level='REPEATABLE READ')
            with source.begin():
                tables, unknown = postgres_tables(source, metadata)
                report['unknown_tables'] = unknown
                with lite.begin() as target:
                    copy_rows(source, target, metadata, tables)
                pg, pg_sales = p3.read_back(source, metadata, tables)
        with lite.connect() as check:
            copied, copied_sales = p3.read_back(check, metadata, tables)
        report['tables'] = {name: {'postgresql': pg[name].result(), 'sqlite': copied[name].result()} for name in tables}
        report['sales'] = {'postgresql': pg_sales.result(), 'sqlite': copied_sales.result()}
        differences = [name for name in tables if pg[name].result() != copied[name].result()]
        if pg_sales.result() != copied_sales.result():
            differences.append('sales')
        report['differences'] = differences
        if differences:
            raise ReverseError('Copied records differ: ' + ', '.join(differences))
        lite.dispose()
        with closing(sqlite3.connect(work)) as db:
            integrity = db.execute('PRAGMA integrity_check').fetchone()[0]
            broken = db.execute('PRAGMA foreign_key_check').fetchall()
        report['integrity'] = integrity
        report['foreign_key_violations'] = len(broken)
        if integrity != 'ok' or broken:
            raise ReverseError('The new SQLite file failed its integrity or foreign key check')
        os.replace(work, output)
        report['kept'] = True
        return report
    except BaseException:
        lite.dispose()
        work.unlink(missing_ok=True)  # never leave a half copy of customer data behind
        raise
    finally:
        source_engine.dispose()


def print_report(report):
    print('=' * 64)
    print("  PostgreSQL -> SQLite teskari ko'chirish hisoboti")
    print('=' * 64)
    for name, sides in report.get('tables', {}).items():
        mark = 'OK' if sides['postgresql'] == sides['sqlite'] else 'FARQ'
        print(f"  {name:<32} {sides['postgresql']['rows']:>9} {sides['sqlite']['rows']:>9}  {mark}")
    if 'sales' in report:
        sales = report['sales']['postgresql']
        print('-' * 64)
        print(f"  To'langan buyurtmalar: {sales['paid_orders']}   jami {sales['total']}")
        print(f"  naqd {sales['cash_amount']}  karta {sales['card_amount']}  click {sales['click_amount']}"
              f"  nasiya {sales['debt_amount']}  avans {sales['advance_amount']}")
        print('  SQLite:', 'bir xil' if report['sales']['sqlite'] == sales else 'FARQ BOR')
    for name in report.get('unknown_tables', []):
        print(f"  Ilova bilmaydigan jadval (ko'chirilmadi): {name}")
    print('  NATIJA:', "yangi SQLite fayli yozildi va tasdiqlandi" if report['kept'] else 'fayl saqlanmadi')
    print('=' * 64)


def main(argv=None):
    parser = argparse.ArgumentParser(description="RestAron: PostgreSQL bazasini yangi SQLite fayliga ko'chirish")
    parser.add_argument('--output', required=True, help='yangi SQLite fayli (mavjud bo\'lmasligi kerak)')
    parser.add_argument('--source-env', default='DATABASE_URL', help="PostgreSQL manzili turgan o'zgaruvchi nomi")
    args = parser.parse_args(argv)
    if str(BACKEND) not in sys.path:
        sys.path.insert(0, str(BACKEND))
    source = os.getenv(args.source_env)
    if not source and args.source_env == 'DATABASE_URL':
        from app.core.config import settings
        source = settings.DATABASE_URL
    try:
        report = copy_to_sqlite(source or '', args.output)
    except (ReverseError, p3.MigrationError) as exc:
        print(f'[XATOLIK] {exc}', file=sys.stderr)
        return 2
    print_report(report)
    return 0


if __name__ == '__main__':
    sys.exit(main())
