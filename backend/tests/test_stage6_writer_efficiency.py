import pytest
from sqlalchemy import event, text
from test_audit_regressions import env
from app.core.database import engine, is_sqlite

pytestmark = pytest.mark.anyio


async def test_creating_a_table_order_avoids_repeated_claim_reads(env):
    rid, req, _ = env
    statements = []
    def record(conn, cursor, statement, parameters, context, many): statements.append(statement)
    event.listen(engine.sync_engine, 'before_cursor_execute', record)
    try:
        response = await req('POST', '/orders/waiter-create', {'restaurant_id': rid, 'table_id': rid,
            'items': [{'menu_item_id': rid, 'quantity': 1}]}, role='waiter')
    finally:
        event.remove(engine.sync_engine, 'before_cursor_execute', record)
    assert response.status_code == 201, response.text
    # PostgreSQL adds the restaurant and table locks, row locks with their rechecks and a savepoint for the order insert.
    assert len(statements) <= (24 if is_sqlite else 30), len(statements)


@pytest.mark.sqlite_only
async def test_writer_marker_is_valid_only_for_the_original_begin_immediate_transaction():
    from app.core.database import write_session, AsyncSessionLocal, serialized_sqlite_writer
    async with write_session() as db:
        assert serialized_sqlite_writer(db)
        await db.commit()
        assert not serialized_sqlite_writer(db)
        await db.execute(text('SELECT 1'))
        assert not serialized_sqlite_writer(db)
    async with AsyncSessionLocal() as db:
        db.info['write_request'] = True
        await db.execute(text('SELECT 1'))
        assert not serialized_sqlite_writer(db)
