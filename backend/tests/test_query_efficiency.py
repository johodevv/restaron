import pytest
from sqlalchemy import event, text
from test_audit_regressions import env
from app.core.database import engine

pytestmark=pytest.mark.anyio


async def test_hundred_lines_do_not_issue_per_line_ownership_queries(env):
    rid,req,_=env
    checks=[]
    def capture(conn,cursor,statement,parameters,context,executemany):
        if statement.startswith('SELECT menu_items.id') or statement.startswith('SELECT orders.id'):
            checks.append(statement)
    event.listen(engine.sync_engine,'before_cursor_execute',capture)
    try:
        response=await req('POST','/orders/waiter-create',{'restaurant_id':rid,
            'order_type':'takeaway','items':[{'menu_item_id':rid,'quantity':1} for _ in range(100)]},'waiter')
    finally:event.remove(engine.sync_engine,'before_cursor_execute',capture)
    assert response.status_code==201,response.text
    assert response.json()['subtotal']==1_000_000
    assert len(checks)<10, len(checks)


@pytest.mark.sqlite_only
async def test_receipt_list_uses_index_without_temporary_sort(env):
    async with engine.connect() as conn:
        plan=(await conn.execute(text('EXPLAIN QUERY PLAN SELECT * FROM receipt_archives WHERE restaurant_id=1 ORDER BY created_at DESC,id DESC LIMIT 50'))).all()
    detail=' '.join(str(row) for row in plan)
    assert 'ix_receipts_restaurant_created_id' in detail
    assert 'TEMP B-TREE' not in detail
