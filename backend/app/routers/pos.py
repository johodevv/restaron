"""Read the staff work screen using one authenticated session/snapshot."""
from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession
from app.core.database import get_db
from app.core.security import require_role
from app.core.payment_reports import ensure_sqlite_snapshot
from app.models import User
from app.schemas.pos import POSStateResponse
from app.routers.tables import list_tables
from app.routers.orders import list_orders, list_waiter_calls

router = APIRouter(prefix='/pos', tags=['POS'])


@router.get('/state', response_model=POSStateResponse)
async def pos_state(restaurant_id: int, db: AsyncSession = Depends(get_db, scope='function'),
                    user: User = Depends(require_role('admin', 'cashier', 'waiter', 'developer'))):
    role = getattr(user.role, 'value', user.role)
    restaurant_id = restaurant_id if role == 'developer' else user.restaurant_id
    await ensure_sqlite_snapshot(db)
    tables = await list_tables(restaurant_id=restaurant_id, db=db, current_user=user)
    params = dict(restaurant_id=restaurant_id, status=None, table_id=None, order_type=None,
                  search=None, limit=300, offset=0, include_items=True, db=db, current_user=user)
    orders = await list_orders(**params, active_only=True, ready_for_delivery=False)
    ready = await list_orders(**params, active_only=False, ready_for_delivery=True)
    calls = [] if role == 'cashier' else await list_waiter_calls(restaurant_id=restaurant_id, db=db, current_user=user)
    return {'tables': tables, 'orders': orders, 'ready_orders': ready, 'calls': calls}
