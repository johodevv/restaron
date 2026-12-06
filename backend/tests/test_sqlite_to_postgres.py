"""P3: SQLite -> PostgreSQL copy is checked before writing and proven before commit."""
from contextlib import closing
from datetime import datetime, timezone
import json
import secrets
import sqlite3

import pytest
from sqlalchemy import create_engine
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.database import engine
from tools import sqlite_to_postgres as p3

postgres = pytest.mark.skipif(engine.dialect.name != 'postgresql', reason='needs the test PostgreSQL server')
PHONE = '+998901112233'


def build_source(path):
    """A small choyxona: one paid order, one open order the table points back to, one debt."""
    metadata = p3.load_metadata()
    source = create_engine('sqlite:///' + path.as_posix())
    with source.begin() as connection:
        p3.upgrade_schema(connection, metadata)
    from app.models import Restaurant, User, Table, Category, MenuItem, Order, OrderItem, Debt
    from app.models.order import OrderStatus
    with Session(source) as db:
        db.add(Restaurant(id=1, name='Choyxona', slug='choyxona'))
        db.flush()
        db.add(User(id=5, restaurant_id=1, username='ofitsiant', full_name='Олим Ofitsiant', hashed_password='x',
                    role='waiter', is_active=True, is_approved=True))
        db.add(Category(id=1, restaurant_id=1, name='Taomlar'))
        db.flush()
        db.add(MenuItem(id=1, category_id=1, name='Ош', price=45000))
        db.add(MenuItem(id=2, category_id=1, name='Baliq', price=80000, is_weighted=True))
        db.add(Table(id=1, restaurant_id=1, number=1, qr_token='qr-1'))
        db.flush()
        when = datetime(2026, 11, 30, 18, 45, 12, 345678)
        db.add(Order(id=7, order_number='#R1-0007', restaurant_id=1, table_id=1, waiter_id=5, status=OrderStatus.PAID,
                     is_paid=True, subtotal=210000, total=231000, cash_amount=131000, card_amount=100000,
                     created_at=when, closed_at=when))
        db.add(Order(id=8, order_number='#R1-0008', restaurant_id=1, table_id=1, waiter_id=5,
                     status=OrderStatus.PENDING, subtotal=45000, total=49500, created_at=when))
        db.flush()
        db.add(OrderItem(id=1, order_id=7, menu_item_id=1, quantity=2, unit_price=45000, total_price=90000))
        db.add(OrderItem(id=2, order_id=7, menu_item_id=2, quantity=1.5, weight=1.5, unit_price=80000, total_price=120000))
        db.add(OrderItem(id=3, order_id=8, menu_item_id=1, quantity=1, unit_price=45000, total_price=45000))
        db.add(Debt(id=3, restaurant_id=1, customer_name='Qarzdor Mijoz', customer_phone=PHONE, amount=50000,
                    remaining_amount=50000))
        db.flush()
        # The table points at its open order and the order at its table: a foreign key cycle.
        (db.get(Table, 1)).assigned_order_id = 8
        db.commit()
    source.dispose()
    return path


@pytest.fixture
def target():
    """A new, empty database on the test PostgreSQL server, dropped afterwards."""
    name = 'restaron_p3_' + secrets.token_hex(4)
    url = make_url(settings.DATABASE_URL)
    import psycopg2
    def admin():
        connection = psycopg2.connect(host=url.host, port=url.port, user=url.username, password=url.password, dbname='postgres')
        connection.autocommit = True
        return connection
    with closing(admin()) as connection:
        connection.cursor().execute(f'CREATE DATABASE "{name}"')
    yield url.set(database=name).render_as_string(hide_password=False)
    with closing(admin()) as connection:
        connection.cursor().execute(f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)')


def scalar(url, sql):
    check = create_engine(make_url(url).set(drivername='postgresql+psycopg2'))
    try:
        with check.connect() as connection:
            return connection.exec_driver_sql(sql).scalar()
    finally:
        check.dispose()


@postgres
def test_everything_is_copied_proven_and_counters_continue(tmp_path, target):
    source = build_source(tmp_path / 'choyxona.db')
    report = p3.migrate(source, target)
    assert report['committed'] and not report['stopped_because'] and not report['differences']
    assert all(sides['postgresql'] == sides['sqlite'] for sides in report['tables'].values())
    assert report['sales']['postgresql'] == report['sales']['sqlite'] == {
        'paid_orders': 1, 'total': '231000', 'cash_amount': '131000', 'card_amount': '100000',
        'click_amount': '0', 'debt_amount': '0', 'advance_amount': '0'}
    assert report['tables']['order_items']['postgresql']['sums']['quantity'] == '4.5'
    assert scalar(target, 'SELECT assigned_order_id FROM tables WHERE id = 1') == 8
    assert scalar(target, "SELECT full_name FROM users WHERE id = 5") == 'Олим Ofitsiant'
    # SQLite keeps UTC without a zone; PostgreSQL stores the same instant as timestamptz.
    assert scalar(target, "SELECT created_at FROM orders WHERE id = 7") == datetime(2026, 11, 30, 18, 45, 12, 345678, tzinfo=timezone.utc)
    assert scalar(target, "SELECT nextval('orders_id_seq')") == 9
    assert scalar(target, "SELECT nextval('debts_id_seq')") == 4
    # The original file was only read.
    with closing(sqlite3.connect(source)) as db:
        assert db.execute('SELECT count(*) FROM orders').fetchone()[0] == 2
    # A second run never writes over a database that holds records.
    with pytest.raises(p3.MigrationError, match='already holds records'):
        p3.migrate(source, target)
    # Counts, sums and ids only: no names or phone numbers in the report.
    text = json.dumps(report, ensure_ascii=False)
    assert PHONE not in text and 'Qarzdor' not in text and 'Олим' not in text


@postgres
def test_a_difference_after_copying_rolls_everything_back(tmp_path, target, monkeypatch):
    source = build_source(tmp_path / 'choyxona.db')
    real = p3.read_back
    def lossy(*args):
        summaries, sales = real(*args)
        sales.sums['cash_amount'] -= 1000
        return summaries, sales
    monkeypatch.setattr(p3, 'read_back', lossy)
    report = p3.migrate(source, target)
    assert not report['committed'] and report['differences'] == ['sales']
    assert scalar(target, 'SELECT count(*) FROM orders') == 0
    assert scalar(target, 'SELECT count(*) FROM restaurants') == 0


def test_values_postgresql_would_refuse_stop_the_run_before_writing(tmp_path):
    source = build_source(tmp_path / 'choyxona.db')
    with closing(sqlite3.connect(source)) as db:
        db.execute("UPDATE orders SET order_number = '#R1-0007-with-a-much-too-long-suffix' WHERE id = 7")
        db.execute("UPDATE orders SET created_at = 'kecha kechqurun' WHERE id = 8")
        db.execute("UPDATE menu_items SET name = 'Osh' || char(0) WHERE id = 2")
        db.execute('CREATE TABLE themes (id INTEGER PRIMARY KEY, name TEXT)')
        db.execute("INSERT INTO themes VALUES (1, 'Eski mavzu')")
        db.execute('ALTER TABLE orders ADD COLUMN admin_card_number TEXT')
        db.execute("UPDATE orders SET admin_card_number = '8600123412341234' WHERE id = 7")
        db.commit()
    # The target is never contacted: the check stops first.
    report = p3.migrate(source, 'postgresql+asyncpg://unused@127.0.0.1:1/never', check_only=False)
    assert not report['committed']
    found = {(p['table'], p['column'], p['problem']): p for p in report['problems']}
    assert found[('orders', 'order_number', 'text_too_long')]['ids'] == [[7]]
    assert found[('orders', 'created_at', 'unreadable')]['ids'] == [[8]]
    assert ('menu_items', 'name', 'nul_character') in found
    assert report['legacy'] == {'tables': {'themes': 1}, 'columns': {'orders.admin_card_number': 1}}
    assert len(report['stopped_because']) == 2
    text = json.dumps(report, ensure_ascii=False)
    for private in ('8600123412341234', 'Eski mavzu', 'kecha', 'much-too-long', PHONE):
        assert private not in text


def test_only_a_postgresql_database_on_this_computer_is_accepted():
    with pytest.raises(p3.MigrationError, match='this computer'):
        p3.target_engine('postgresql+asyncpg://user:secret@192.0.2.10:5432/restaron')
    with pytest.raises(p3.MigrationError, match='not PostgreSQL'):
        p3.target_engine('sqlite:///restaron.db')
