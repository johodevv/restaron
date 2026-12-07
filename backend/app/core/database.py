import logging
import json
import asyncio
import weakref
from time import perf_counter
from contextlib import asynccontextmanager
from fastapi import Request
from sqlalchemy import event, text, inspect
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine, async_sessionmaker
from sqlalchemy.orm import DeclarativeBase
from app.core.config import settings
from app.core.telemetry import TimedConnectionPool, instrument_engine, add_timing
from app.core.writer_gate import SQLiteWriterGate

logger = logging.getLogger("database")

is_sqlite = "sqlite" in settings.DATABASE_URL
engine_kwargs = {
    "echo": settings.DEBUG,
}
if is_sqlite:
    from pathlib import Path
    from sqlalchemy.engine import make_url
    database_file = make_url(settings.DATABASE_URL).database
    if database_file and database_file != ':memory:':
        Path(database_file).parent.mkdir(parents=True, exist_ok=True)
    # SQLite uchun bloklanishlarni oldini oluvchi 30 soniyalik kutish va multi-threading sozlamalari
    engine_kwargs.update({
        # SQLAlchemy 2.0.30 defaults to NullPool for file-based aiosqlite.
        # Reuse a bounded set of connections/worker threads instead of creating
        # and tearing down one for every request and printer status update.
        "poolclass": TimedConnectionPool,
        "pool_size": settings.SQLITE_POOL_SIZE,
        "max_overflow": settings.SQLITE_MAX_OVERFLOW,
        "pool_timeout": 30,
        "connect_args": {
            "timeout": 30.0,
            "check_same_thread": False,
        },
    })
else:
    # PostgreSQL (asyncpg) uchun Connection Pooling — High Concurrency (10,000+ buyurtma va rush hour)
    engine_kwargs.update({
        "poolclass": TimedConnectionPool,
        "pool_pre_ping": True,                      # Uzilgan ulanishlarni avtomatik aniqlash va tiklash
        "pool_size": getattr(settings, "DB_POOL_SIZE", 10),        # Asosiy doimiy faol ulanishlar soni
        "max_overflow": getattr(settings, "DB_MAX_OVERFLOW", 20),  # Rushtaymda qo'shimcha ochiladigan ulanishlar (jami 30 ta)
        "pool_timeout": getattr(settings, "DB_POOL_TIMEOUT", 30),  # Pool band bo'lsa navbatda kutish vaqti (soniya)
        "pool_recycle": getattr(settings, "DB_POOL_RECYCLE", 1800), # 30 daqiqada ulanishni yangilash (firewall/TCP drop oldini olish)
    })

# Async engine
engine = create_async_engine(settings.DATABASE_URL, **engine_kwargs)
instrument_engine(engine)

if is_sqlite:
    @event.listens_for(engine.sync_engine, "connect")
    def set_sqlite_pragma(dbapi_connection, connection_record):
        """SQLite WAL (Write-Ahead Logging) rejimi: bir vaqtda bir nechta o'qish va yozish imkoni"""
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA journal_mode=WAL")
        cursor.execute("PRAGMA synchronous=FULL")
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.execute("PRAGMA busy_timeout=30000")
        cursor.close()
        dbapi_connection.create_function('unicode_casefold', 1,
            lambda value: str(value).casefold() if value is not None else '', deterministic=True)

# Session factory
AsyncSessionLocal = async_sessionmaker(
    engine,
    class_=AsyncSession,
    expire_on_commit=False,
    autocommit=False,
    autoflush=False,
)
async_session_factory = AsyncSessionLocal



class Base(DeclarativeBase):
    pass


_sqlite_write_gates = weakref.WeakKeyDictionary()


async def get_db(request: Request = None) -> AsyncSession:
    """FastAPI Dependency — DB session olish"""
    # Queue SQLite writers before opening a connection or reading auth data.
    # BEGIN IMMEDIATE also serializes writers in other processes. Reads use WAL.
    writes = request is not None and (
        request.method not in ('GET', 'HEAD', 'OPTIONS')
        or '/tables/scan/' in request.url.path
        or request.url.path.rstrip('/').endswith('/tables/zones')
    ) and not request.url.path.rstrip('/').endswith('/auth/login')
    gate = None
    gate_owned = False
    acquired_at = None
    if is_sqlite and writes:
        loop = asyncio.get_running_loop()
        gate = _sqlite_write_gates.setdefault(loop, SQLiteWriterGate())
        waiting = perf_counter()
        # Opening a waiter table is an interactive claim. Queue it alongside short
        # printer writes so a burst of kitchen submissions does not block navigation.
        route = request.scope.get('route')
        opening_table = request.method == 'POST' and getattr(route, 'path', '').endswith('/tables/{table_id}/open')
        await gate.acquire(priority=bool(request.scope.get('_sqlite_print_priority')) or opening_table)
        gate_owned = True
        acquired_at = perf_counter()
        add_timing('gate_ms', perf_counter() - waiting)
    transaction_start = perf_counter()
    try:
        async with AsyncSessionLocal() as session:
            session.info['write_request'] = writes
            # The matched route template, e.g. ('POST', '/orders/{order_id}/checkout'). FastAPI
            # leaves the include_router prefix out of it; strip it too in case that changes.
            route = request.scope.get('route') if request is not None else None
            session.info['route'] = (request.method, getattr(route, 'path', '').removeprefix('/api/v1')) if request is not None else None
            def release_gate():
                nonlocal gate_owned
                if gate_owned:
                    gate_owned = False
                    add_timing('gate_hold_ms', perf_counter() - acquired_at)
                    gate.release()
            session.info['_release_writer_gate'] = release_gate
            try:
                if is_sqlite and writes:
                    await session.execute(text('BEGIN IMMEDIATE'))
                    session.info['sqlite_writer_transaction'] = session.sync_session.get_transaction()
                elif not is_sqlite and not writes:
                    # Like a SQLite WAL read: one snapshot for the whole request, so a report's
                    # totals and its rows cannot straddle a payment committed in between.
                    await session.connection(execution_options={'isolation_level': 'REPEATABLE READ'})
                yield session
                await session.commit()
            except Exception:
                await session.rollback()
                raise
            finally:
                session.info.pop('sqlite_writer_transaction', None)
                session.info.pop('_release_writer_gate', None)
                await session.close()
    finally:
        add_timing('session_ms', perf_counter() - transaction_start)
        if gate_owned:
            gate_owned = False
            add_timing('gate_hold_ms', perf_counter() - acquired_at)
            gate.release()


def release_committed_writer(db):
    """Finalized handlers can notify clients without blocking the next writer."""
    if serialized_sqlite_writer(db):
        raise RuntimeError('Cannot release an uncommitted SQLite writer')
    release = db.info.pop('_release_writer_gate', None)
    if release:
        release()


def serialized_sqlite_writer(db):
    """True only while our original BEGIN IMMEDIATE transaction is still held."""
    transaction = db.sync_session.get_transaction()
    return (db.bind.dialect.name == 'sqlite' and transaction is not None
            and db.info.get('sqlite_writer_transaction') is transaction)


def write_session(*, priority=False):
    """Background writers use the same SQLite queue as authenticated requests."""
    request = Request({'type': 'http', 'method': 'POST', 'path': '/background',
                       'scheme': 'http', 'server': ('localhost', 80), 'headers': [], 'query_string': b'',
                       '_sqlite_print_priority': priority})
    return asynccontextmanager(get_db)(request)


def _sync_schema_migrations(sync_conn):
    """SQLite jadvallariga yangi ustunlarni avtomatik qo'shish"""
    from sqlalchemy import text
    from app.core.usernames import migrate_username_keys
    migrate_username_keys(sync_conn)
    migrations = {
        # Additive; rollback can leave the unused nullable anchor in place.
        "restaurants": [("cash_shift_opened_at", "TIMESTAMP")],
        "idempotency_keys": [("request_hash", "VARCHAR(64)")],
        "shift_reports": [("counted_cash", "FLOAT"), ("opening_cash", "FLOAT"), ("other_cash_in", "FLOAT"),
                          ("other_cash_out", "FLOAT"), ("expected_cash", "FLOAT"), ("cash_difference", "FLOAT"),
                          ("counted_at", "TIMESTAMP"), ("counted_by_name", "VARCHAR(200)"),
                          ("total_delivery_fee", "FLOAT NOT NULL DEFAULT 0"),
                          ("historical_cashier_id", "INTEGER")],
        "reviews": [("historical_waiter_id", "INTEGER")],
        "debt_payments": [("historical_user_id", "INTEGER")],
        "deposit_movements": [("historical_user_id", "INTEGER")],
        "restaurant_settings": [
            ("lock_after_precheck", "BOOLEAN NOT NULL DEFAULT 1"),
            ("kitchen_ticket_show_guests", "BOOLEAN NOT NULL DEFAULT 1"),
            ("service_fee_takeaway_items", "BOOLEAN NOT NULL DEFAULT 0"),
            ("inventory_checkout_policy", "VARCHAR(8) NOT NULL DEFAULT 'off'"),
            ("delivery_fee_mode", "VARCHAR(12) NOT NULL DEFAULT 'none'"),
            ("delivery_fee_value", "FLOAT NOT NULL DEFAULT 0"),
            ("service_fee_percent", "FLOAT DEFAULT 12.0"),
            # Sukut bo'yicha BO'SH — shunda chek tepasida restoran nomi
            # chiqadi. Ilgari bu yerda 'RestAron' turib, haqiqiy nomni
            # bosib ketardi.
            ("receipt_header", "VARCHAR(200)"),
            ("receipt_footer", "VARCHAR(500) DEFAULT 'Tashrifingiz uchun rahmat!'"),
            ("receipt_address", "VARCHAR(500)"),
            ("receipt_phone", "VARCHAR(50)"),
            ("receipt_wifi_pass", "VARCHAR(100)"),
            ("printer_paper_width", "INTEGER DEFAULT 80"),
            ("printer_font_size", "VARCHAR(20) DEFAULT 'katta'"),
            ("customer_receipt_style", "VARCHAR(20) NOT NULL DEFAULT 'dunyo'"),
            ("kitchen_receipt_style", "VARCHAR(20) NOT NULL DEFAULT 'dunyo'"),
            ("customer_receipt_options", "JSON DEFAULT NULL"),
            ("kitchen_receipt_options", "JSON DEFAULT NULL"),
            ("printer_char_spacing", "INTEGER DEFAULT 1"),
            ("printer_line_spacing", "VARCHAR(20) DEFAULT 'oddiy'"),
            ("printer_bar_name", "VARCHAR(100) DEFAULT ''"),
            ("bar_title", "VARCHAR(100) DEFAULT 'BAR (Ichimliklar)'"),
            ("printer_codepage", "INTEGER DEFAULT 17"),
            ("archive_retention_years", "INTEGER DEFAULT 3"),
            ("allow_debt_payment", "BOOLEAN DEFAULT 1"),
            ("allow_orders_from_qr", "BOOLEAN DEFAULT 0"),
            ("enable_telegram_notifications", "BOOLEAN DEFAULT 0"),
            ("telegram_bot_token", "VARCHAR(255)"),
            ("telegram_chat_id", "VARCHAR(100)"),
            ("enable_sms_reminders", "BOOLEAN DEFAULT 0"),
            ("sms_provider_api_key", "VARCHAR(255)"),
            ("sms_template", "TEXT"),
            ("printer_customer_name", "VARCHAR(100) DEFAULT NULL"),
            ("printer_kitchen1_name", "VARCHAR(100) DEFAULT NULL"),
            ("printer_kitchen2_name", "VARCHAR(100) DEFAULT NULL"),
            ("kitchen1_title", "VARCHAR(100) DEFAULT '1-Oshxona (Qozon taomlari)'"),
            ("kitchen2_title", "VARCHAR(100) DEFAULT '2-Oshxona (Baliq / Somsa)'"),
            ("auto_print_kitchen", "BOOLEAN DEFAULT 1"),
            ("auto_print_customer_bill", "BOOLEAN DEFAULT 1"),
            ("direct_qr_access", "BOOLEAN DEFAULT 1"),
            ("enable_chef_kds", "BOOLEAN DEFAULT 0"),
        ],
        "categories": [
            ("name_cyrillic", "VARCHAR(100)"),
            ("show_on_landing", "BOOLEAN DEFAULT 1"),
        ],
        "orders": [
            ("precheck_at", "TIMESTAMP"),
            ("precheck_locked", "BOOLEAN NOT NULL DEFAULT 0"),
            ("guest_count", "INTEGER NOT NULL DEFAULT 1"),
            ("service_fee_takeaway_items", "BOOLEAN NOT NULL DEFAULT 0"),
            ("historical_waiter_id", "INTEGER"),
            ("waiter_name_snapshot", "VARCHAR(100)"),
            ("delivery_fee_mode", "VARCHAR(12)"),
            ("service_fee_fixed", "FLOAT NOT NULL DEFAULT 0"),
            ("merged_into_order_id", "INTEGER"),
            ("discount_percent", "FLOAT"),
            ("version", "INTEGER NOT NULL DEFAULT 1"),
            ("advance_amount", "FLOAT NOT NULL DEFAULT 0"),
            ("order_type", "VARCHAR(50) DEFAULT 'table'"),
            ("hall_name", "VARCHAR(100)"),
            ("kitchen_note", "TEXT"),
            ("receipt_note", "TEXT"),
            ("service_fee_percent", "FLOAT DEFAULT 12.0"),
            ("service_fee_amount", "FLOAT DEFAULT 0.0"),
            ("discount", "FLOAT DEFAULT 0.0"),
            ("payment_method", "VARCHAR(50) DEFAULT 'cash'"),
            ("cash_amount", "FLOAT DEFAULT 0.0"),
            ("card_amount", "FLOAT DEFAULT 0.0"),
            ("click_amount", "FLOAT DEFAULT 0.0"),
            ("debt_amount", "FLOAT DEFAULT 0.0"),
            ("waiter_share_percent", "FLOAT DEFAULT 0.0"),
            ("waiter_share_amount", "FLOAT DEFAULT 0.0"),
            ("closed_at", "TIMESTAMP"),
        ],
        "tables": [
            ("assigned_waiter_id", "INTEGER REFERENCES users(id)"),
            ("assigned_order_id", "INTEGER"),
            ("assignment_expires_at", "TIMESTAMP"),
            ("reserved_by_name", "VARCHAR(100)"),
            ("reserved_by_phone", "VARCHAR(50)"),
            ("reserved_time", "VARCHAR(50)"),
            ("reserved_guests", "INTEGER"),
            ("deposit_amount", "FLOAT DEFAULT 0.0"),
            ("reservation_note", "TEXT"),
        ],
        "order_items": [
            ("name_snapshot", "VARCHAR(200)"),
            ("added_by_name", "VARCHAR(100)"),
            ("added_by_user_id", "INTEGER"),
            ("category_name_snapshot", "VARCHAR(200)"),
            ("kitchen_dispatches", "JSON DEFAULT NULL"),
            ("prepared_quantity", "INTEGER NOT NULL DEFAULT 0"),
            ("item_time", "VARCHAR(20)"),
            ("portion_size", "VARCHAR(50)"),
            ("weight", "FLOAT"),
            ("sent_to_kitchen", "BOOLEAN DEFAULT 0"),
            ("sent_to_kitchen_at", "TIMESTAMP"),
            ("sent_quantity", "INTEGER DEFAULT 0"),
            ("manual_price", "FLOAT"),
            ("is_takeaway", "BOOLEAN NOT NULL DEFAULT 0"),
            ("guest_number", "INTEGER NOT NULL DEFAULT 1"),
        ],
        "menu_items": [
            ("show_on_customer_menu", "BOOLEAN NOT NULL DEFAULT TRUE"),
            # Additive migration: old dishes keep their customer categories.
            # Rollback: leave this unused column in place when rolling code back.
            ("show_in_recommendations", "BOOLEAN NOT NULL DEFAULT FALSE"),
            ("is_deleted", "BOOLEAN NOT NULL DEFAULT 0"),
            ("is_stop_list", "BOOLEAN DEFAULT 0"),
            ("name_cyrillic", "VARCHAR(200)"),
            ("description_cyrillic", "TEXT"),
            ("kitchen_station", "VARCHAR(50) DEFAULT 'hot_kitchen'"),
            ("is_weighted", "BOOLEAN DEFAULT 0"),
            ("unit", "VARCHAR(10) DEFAULT 'dona'"),
        ],
        "users": [
            ("encrypted_staff_password", "VARCHAR(1024)"),
            ("is_dismissed", "BOOLEAN NOT NULL DEFAULT FALSE"),
            ("released_username", "VARCHAR(50)"),
            ("pos_favorites", "JSON"),
            ("pos_menu_quantities", "BOOLEAN NOT NULL DEFAULT TRUE"),
            ("tokens_valid_after", "FLOAT NOT NULL DEFAULT 0"),
            ("commission_percent", "FLOAT DEFAULT 0.0"),
            ("is_approved", "BOOLEAN DEFAULT 0"),
        ],
        "receipt_archives": [("advance_amount", "FLOAT NOT NULL DEFAULT 0"), ("print_document", "JSON DEFAULT NULL"),
                             ("kitchen_dispatch", "JSON DEFAULT NULL")],
    }

    added = set()

    for table_name, cols in migrations.items():
        try:
            inspector = inspect(sync_conn)
            existing_cols = {c['name'] for c in inspector.get_columns(table_name)} if inspector.has_table(table_name) else set()
            if not existing_cols:
                continue
            for col_name, col_def in cols:
                if col_name not in existing_cols:
                    if sync_conn.dialect.name == 'postgresql':
                        col_def = col_def.replace('BOOLEAN DEFAULT 1', 'BOOLEAN DEFAULT TRUE').replace('BOOLEAN DEFAULT 0', 'BOOLEAN DEFAULT FALSE').replace('BOOLEAN NOT NULL DEFAULT 0', 'BOOLEAN NOT NULL DEFAULT FALSE')
                    sync_conn.execute(text(f"ALTER TABLE {table_name} ADD COLUMN {col_name} {col_def}"))
                    added.add((table_name, col_name))
        except Exception as exc:
            raise RuntimeError(f'Schema migration failed for {table_name}') from exc

    if sync_conn.dialect.name == 'postgresql':
        for table, names in {'order_items': ('quantity', 'sent_quantity', 'prepared_quantity'),
                             'menu_items': ('total_ordered',)}.items():
            for column in inspect(sync_conn).get_columns(table):
                name = column['name']
                if name in names and column['type'].python_type is int:
                    sync_conn.execute(text(f'ALTER TABLE {table} ALTER COLUMN {name} TYPE DOUBLE PRECISION'))

    if ('users', 'is_dismissed') in added and inspect(sync_conn).has_table('audit_logs'):
        _backfill_dismissed_users(sync_conn)

    if ('receipt_archives', 'kitchen_dispatch') in added and inspect(sync_conn).has_table('print_jobs'):
        _hold_preupgrade_print_jobs(sync_conn)

    if ('orders', 'service_fee_fixed') in added:
        sync_conn.execute(text("""
            UPDATE orders
               SET service_fee_percent = 0, service_fee_amount = 0,
                   total = COALESCE(subtotal, 0) - COALESCE(discount, 0),
                   version = COALESCE(version, 0) + 1
             WHERE order_type = 'takeaway' AND is_paid = FALSE
               AND UPPER(CAST(status AS VARCHAR)) NOT IN ('PAID', 'CANCELLED')
               AND (COALESCE(service_fee_percent, 0) <> 0 OR COALESCE(service_fee_amount, 0) <> 0)
        """))

    if ('order_items', 'name_snapshot') in added:
        sync_conn.execute(text('UPDATE order_items SET name_snapshot = (SELECT name FROM menu_items WHERE menu_items.id = order_items.menu_item_id) WHERE name_snapshot IS NULL'))

    if ('order_items', 'prepared_quantity') in added:
        sync_conn.execute(text('UPDATE order_items SET prepared_quantity = COALESCE(sent_quantity, 0) WHERE is_prepared = TRUE'))

    # Mavjud xodimlar is_approved holati bo'sh bo'lsa tasdiqlangan (1) deb belgilaymiz
    try:
        sync_conn.execute(text("UPDATE users SET is_approved = TRUE WHERE is_approved IS NULL"))
    except Exception:
        pass

    # Chek sarlavhasida dasturning eski sukut nomi ("RestAron") qolib
    # ketgan bo'lsa tozalaymiz — u restoran nomini bosib, chek tepasida
    # "Dunyo Choyxonasi" o'rniga "RestAron" chiqarardi. Admin ataylab
    # yozgan boshqa nom o'z holicha qoladi.
    try:
        sync_conn.execute(text(
            "UPDATE restaurant_settings SET receipt_header = NULL "
            "WHERE LOWER(TRIM(COALESCE(receipt_header, ''))) IN "
            "('restaron', 'restaron restaurant', 'restaron pos')"
        ))
    except Exception:
        pass

    inspector = inspect(sync_conn)
    if inspector.has_table('restaurants') and any(
        column['name'] == 'description' for column in inspector.get_columns('restaurants')
    ):
        sync_conn.execute(text(
            "UPDATE restaurants SET description = '' WHERE TRIM(description) = :sample"
        ), {'sample': "RestAron tizimini sinab ko'rish uchun namuna restoran"})

    # Yangi "sent_quantity" ustuni qo'shilganda: oshxonaga ALLAQACHON
    # yuborilgan qatorlarni yuborilgan deb belgilaymiz. Aks holda
    # yangilangandan keyin ochiq stollardagi barcha taomlar oshxonaga
    # qaytadan chiqib ketardi.
    if ("order_items", "sent_quantity") in added:
        try:
            sync_conn.execute(text(
                "UPDATE order_items SET sent_quantity = quantity "
                "WHERE sent_to_kitchen = TRUE"
            ))
            sync_conn.execute(text(
                "UPDATE order_items SET sent_quantity = 0 "
                "WHERE sent_quantity IS NULL"
            ))
        except Exception:
            pass


def _hold_preupgrade_print_jobs(conn):
    """Old pending tickets need an operator to distinguish work already prepared by hand."""
    from app.models.audit_log import AuditLog
    from app.models.print_job import PrintJob
    from sqlalchemy import select, update
    jobs = conn.execute(select(PrintJob.id, PrintJob.restaurant_id, PrintJob.order_id,
                               PrintJob.printer_name, PrintJob.last_error, PrintJob.attempts)
                        .where(PrintJob.status == 'pending')).mappings().all()
    reason = 'Yangilashdan oldingi chek. Oshxona bilan tekshirib, qayta yuboring yoki qo‘lda bajarilganini belgilang.'
    if jobs:
        conn.execute(AuditLog.__table__.insert(), [
            {'restaurant_id': job.restaurant_id, 'action': 'print_upgrade_hold', 'entity_type': 'print_job',
             'entity_id': str(job.id), 'details': {'previous_error': job.last_error, 'previous_status': 'pending',
                 'attempts': job.attempts, 'order_id': job.order_id, 'printer': job.printer_name, 'reason': reason}}
            for job in jobs])
        conn.execute(update(PrintJob).where(PrintJob.status == 'pending').values(
            status='paused', alerted=True, last_error=reason))


def _backfill_dismissed_users(conn):
    # Old DELETE recorded user_deactivated. A later PATCH of is_active supersedes it.
    rows = conn.execute(text("""
        SELECT u.id, a.action, a.details FROM users u JOIN audit_logs a
          ON a.entity_type = 'user' AND a.entity_id = CAST(u.id AS VARCHAR)
          AND a.restaurant_id = COALESCE(u.restaurant_id, 1)
        WHERE u.is_active = FALSE AND a.action IN ('user_updated', 'user_deactivated')
        ORDER BY a.id DESC
    """))
    resolved = set()
    dismissed = []
    for user_id, action, details in rows:
        if user_id in resolved:
            continue
        if action == 'user_updated':
            if isinstance(details, str):
                try:
                    details = json.loads(details)
                except ValueError:
                    continue
            if not isinstance(details, dict) or 'is_active' not in (details.get('updated_fields') or []):
                continue
        else:
            dismissed.append({'id': user_id})
        resolved.add(user_id)
    if dismissed:
        conn.execute(text('UPDATE users SET is_dismissed = TRUE WHERE id = :id'), dismissed)


def _sync_database_indexes(sync_conn):
    """SQLite jadvallari uchun zarur indekslar va unikal qisman indeksni yaratish"""
    indexes = [
        ('ix_orders_restaurant_paid_closed', 'orders', ['restaurant_id','is_paid','closed_at'],
         'CREATE INDEX IF NOT EXISTS ix_orders_restaurant_paid_closed ON orders(restaurant_id,is_paid,closed_at)'),
        ('ix_receipts_restaurant_created_id', 'receipt_archives', ['restaurant_id', 'created_at', 'id'],
         'CREATE INDEX IF NOT EXISTS ix_receipts_restaurant_created_id ON receipt_archives(restaurant_id, created_at, id)'),
        ("ix_orders_table_id", "orders", ["table_id"], "CREATE INDEX IF NOT EXISTS ix_orders_table_id ON orders(table_id)"),
        ("ix_orders_status", "orders", ["status"], "CREATE INDEX IF NOT EXISTS ix_orders_status ON orders(status)"),
        ("ix_orders_is_paid", "orders", ["is_paid"], "CREATE INDEX IF NOT EXISTS ix_orders_is_paid ON orders(is_paid)"),
        ("ix_orders_created_at", "orders", ["created_at"], "CREATE INDEX IF NOT EXISTS ix_orders_created_at ON orders(created_at)"),
        ("ix_orders_closed_at", "orders", ["closed_at"], "CREATE INDEX IF NOT EXISTS ix_orders_closed_at ON orders(closed_at)"),
        ("ix_orders_waiter_id", "orders", ["waiter_id"], "CREATE INDEX IF NOT EXISTS ix_orders_waiter_id ON orders(waiter_id)"),
        ("ix_orders_restaurant_id_created_at", "orders", ["restaurant_id", "created_at"], "CREATE INDEX IF NOT EXISTS ix_orders_restaurant_id_created_at ON orders(restaurant_id, created_at)"),
        ("ix_order_items_order_id", "order_items", ["order_id"], "CREATE INDEX IF NOT EXISTS ix_order_items_order_id ON order_items(order_id)"),
        ("ix_order_items_menu_item_id", "order_items", ["menu_item_id"], "CREATE INDEX IF NOT EXISTS ix_order_items_menu_item_id ON order_items(menu_item_id)"),
        ("ix_tables_restaurant_id", "tables", ["restaurant_id"], "CREATE INDEX IF NOT EXISTS ix_tables_restaurant_id ON tables(restaurant_id)"),
        ("ix_receipt_archives_order_id", "receipt_archives", ["order_id"], "CREATE INDEX IF NOT EXISTS ix_receipt_archives_order_id ON receipt_archives(order_id)"),
        ("ix_debts_order_id", "debts", ["order_id"], "CREATE INDEX IF NOT EXISTS ix_debts_order_id ON debts(order_id)"),
        ("ix_notifications_restaurant_id", "notifications", ["restaurant_id"], "CREATE INDEX IF NOT EXISTS ix_notifications_restaurant_id ON notifications(restaurant_id)"),
    ]

    for idx_name, table_name, cols, create_sql in indexes:
        try:
            inspector = inspect(sync_conn)
            existing_cols = {c['name'] for c in inspector.get_columns(table_name)} if inspector.has_table(table_name) else set()
            if not existing_cols:
                logger.warning("Indeks yaratilmadi: '%s' jadvali mavjud emas", table_name)
                continue
            missing = [c for c in cols if c not in existing_cols]
            if missing:
                logger.warning("Indeks '%s' yaratilmadi: '%s' jadvalida ustunlar mavjud emas: %s", idx_name, table_name, missing)
                continue
            sync_conn.execute(text(create_sql))
        except Exception as exc:
            logger.warning("Indeks '%s' yaratishda xatolik yuz berdi: %s", idx_name, exc)

    # O8 (AliPos «Новый заказ на стол»): stolda bir nechta ochiq buyurtma bo'lishi mumkin.
    # Eski bazalardagi «bitta stol — bitta ochiq buyurtma» unikal indeksi olib tashlanadi.
    try:
        sync_conn.execute(text("DROP INDEX IF EXISTS ux_orders_one_open_per_table"))
    except Exception as exc:
        logger.warning("ux_orders_one_open_per_table indeksini o'chirishda xatolik: %s", exc)


async def create_tables():
    """Barcha jadvallarni yaratish va mavjud jadvallarni yangilash"""
    import app.models  # noqa: F401
    async with engine.begin() as conn:
        if is_sqlite:
            await conn.execute(text('BEGIN IMMEDIATE'))
        await conn.run_sync(Base.metadata.create_all)
        await conn.run_sync(_sync_schema_migrations)
        from app.core.staff_history_migration import allow_historical_ledger_actors
        await conn.run_sync(allow_historical_ledger_actors)
        await conn.run_sync(_sync_database_indexes)
        # Har safar server ishga tushganda bo'sh bo'lgan tasdiqlarni tiklash
        try:
            await conn.execute(text("UPDATE users SET is_approved = TRUE WHERE is_approved IS NULL"))
        except Exception:
            pass
        # 24 soatdan eski idempotency yozuvlarini startda tozalash
        try:
            from app.core.idempotency import cleanup_expired_idempotency_keys_sync
            await conn.run_sync(cleanup_expired_idempotency_keys_sync)
        except Exception:
            pass

