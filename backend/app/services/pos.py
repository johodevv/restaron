"""Request-scoped pos operations. HTTP dependencies are resolved by the router."""
from sqlalchemy.ext.asyncio import AsyncSession
from app.core.payment_reports import ensure_sqlite_snapshot
from app.models import User
from app.services.table_management import TableManagementService
from app.services.order_queries import OrderQueryService
from app.services.waiter_calls import WaiterCallService

class PosService:
    def __init__(self, db: AsyncSession):
        self.db = db

    async def pos_state(self, restaurant_id: int, user: User=None):
        db = self.db
        role = getattr(user.role, 'value', user.role)
        restaurant_id = restaurant_id if role == 'developer' else user.restaurant_id
        await ensure_sqlite_snapshot(db)
        tables = await TableManagementService(db).list_tables(restaurant_id=restaurant_id, current_user=user)
        params = dict(restaurant_id=restaurant_id, status=None, table_id=None, order_type=None,
                      search=None, limit=300, offset=0, include_items=True, current_user=user)
        orders = await OrderQueryService(db).list_orders(**params, active_only=True, ready_for_delivery=False)
        ready = await OrderQueryService(db).list_orders(**params, active_only=False, ready_for_delivery=True)
        calls = [] if role == 'cashier' else await WaiterCallService(db).list_waiter_calls(restaurant_id=restaurant_id, current_user=user)
        return {'tables': tables, 'orders': orders, 'ready_orders': ready, 'calls': calls}
