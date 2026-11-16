"""Allow a staff account to be deleted without deleting its money movements."""
import re

from sqlalchemy import inspect, text


def allow_historical_ledger_actors(connection):
    for table in ('debt_payments', 'deposit_movements'):
        columns = inspect(connection).get_columns(table)
        actor = next(column for column in columns if column['name'] == 'user_id')
        if actor['nullable']:
            continue
        if connection.dialect.name == 'postgresql':
            connection.exec_driver_sql(f'ALTER TABLE {table} ALTER COLUMN user_id DROP NOT NULL')
        elif connection.dialect.name == 'sqlite':
            _rebuild_sqlite_ledger(connection, table, columns)
        else:
            raise RuntimeError(f'Unsupported ledger migration dialect: {connection.dialect.name}')


def _rebuild_sqlite_ledger(connection, table, columns):
    inspector = inspect(connection)
    for other in inspector.get_table_names():
        if any(key['referred_table'] == table for key in inspector.get_foreign_keys(other)):
            raise RuntimeError(f'Cannot migrate {table}: referenced by {other}')

    records = connection.execute(text(
        "SELECT type, sql FROM sqlite_schema WHERE tbl_name = :table AND sql IS NOT NULL "
        "ORDER BY CASE type WHEN 'table' THEN 0 ELSE 1 END"
    ), {'table': table}).all()
    if not records or records[0].type != 'table':
        raise RuntimeError(f'Missing SQLite schema for {table}')
    temporary = f'{table}_staff_history_upgrade'
    original = records[0].sql
    create = re.sub(r'^CREATE TABLE\s+[^\s(]+', f'CREATE TABLE "{temporary}"', original, count=1, flags=re.I)
    create, count = re.subn(r'(\buser_id"?\s+INTEGER)\s+NOT NULL\b', r'\1', create, count=1, flags=re.I)
    if count != 1 or create == original:
        raise RuntimeError(f'Unexpected SQLite user_id definition in {table}')
    names = ', '.join(connection.dialect.identifier_preparer.quote(column['name']) for column in columns)
    connection.exec_driver_sql(create)
    connection.exec_driver_sql(f'INSERT INTO "{temporary}" ({names}) SELECT {names} FROM "{table}"')
    connection.exec_driver_sql(f'DROP TABLE "{table}"')
    connection.exec_driver_sql(f'ALTER TABLE "{temporary}" RENAME TO "{table}"')
    for record in records[1:]:
        connection.exec_driver_sql(record.sql)
