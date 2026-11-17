from datetime import datetime
from typing import List, Optional, Any, Dict
from pydantic import BaseModel, ConfigDict
from fastapi import APIRouter, Depends, Query, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func

from app.core.database import get_db
from app.core.security import require_role
from app.models.user import User
from app.models.audit_log import AuditLog


from app.schemas.audit import (
    AuditLogResponse,
)
from app.services.audit import AuditService

router = APIRouter(prefix="/audit-logs", tags=["📜 Audit Log"])


@router.get('/kitchen-cancellations', response_model=List[AuditLogResponse])
async def kitchen_cancellations(restaurant_id: int,
    from_at: Optional[str] = None, to_at: Optional[str] = None,
    limit: int = Query(default=20, ge=1, le=100), offset: int = Query(default=0, ge=0),
    db: AsyncSession = Depends(get_db, scope="function"), current_user: User = Depends(require_role('admin', 'developer'))):
    return await AuditService(db).kitchen_cancellations(
        restaurant_id=restaurant_id,
        limit=limit,
        offset=offset,
        current_user=current_user,
        from_at=from_at, to_at=to_at,
    )


@router.get("/", response_model=List[AuditLogResponse], summary="Audit loglar ro'yxati (filtrlash va pagination bilan)")
async def list_audit_logs(
    restaurant_id: int,
    action: Optional[str] = None,
    entity_type: Optional[str] = None,
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    db: AsyncSession = Depends(get_db, scope="function"),
    current_user: User = Depends(require_role("admin", "developer")),
):
    """
    Kassir va xodimlar bajargan barcha amallar (to'lovlar, bekor qilishlar, o'zgartirishlar) jurnali.
    """
    return await AuditService(db).list_audit_logs(
        restaurant_id=restaurant_id,
        action=action,
        entity_type=entity_type,
        limit=limit,
        offset=offset,
        current_user=current_user,
    )
