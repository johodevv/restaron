from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession
from app.core.database import get_db
from app.core.security import require_role
from app.core.payment_reports import ensure_sqlite_snapshot
from app.models import User
from app.schemas.pos import POSStateResponse
from app.routers.tables import list_tables
from app.routers.orders import list_orders, list_waiter_calls

from app.services.pos import PosService

router = APIRouter(prefix='/pos', tags=['POS'])


@router.get('/state', response_model=POSStateResponse)
async def pos_state(restaurant_id: int, db: AsyncSession = Depends(get_db, scope='function'),
                    user: User = Depends(require_role('admin', 'cashier', 'waiter', 'developer'))):
    return await PosService(db).pos_state(restaurant_id=restaurant_id, user=user)
