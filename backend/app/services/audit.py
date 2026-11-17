"""Request-scoped audit operations. HTTP dependencies are resolved by the router."""
from typing import Optional
from fastapi import HTTPException
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from app.models.user import User
from app.models.audit_log import AuditLog

class AuditService:
    def __init__(self, db: AsyncSession):
        self.db = db

    async def kitchen_cancellations(
        self,
        restaurant_id: int,
        limit: int = None,
        offset: int = None,
        current_user: User = None,
        from_at: Optional[str] = None, to_at: Optional[str] = None,
    ):
        db = self.db
        if current_user.role != 'developer' and current_user.restaurant_id != restaurant_id:
            raise HTTPException(404, 'Restoran topilmadi')
        query=select(AuditLog).where(
            AuditLog.restaurant_id == restaurant_id, AuditLog.user_role == 'waiter',
            AuditLog.action.in_(['delete_kitchen_item', 'cancel_kitchen_item_qty']))
        if from_at is not None or to_at is not None:
            from app.services.reporting_periods import report_period
            start,end=report_period(from_at=from_at,to_at=to_at)
            query=query.where(AuditLog.created_at>=start,AuditLog.created_at<end)
        rows = await db.scalars(query.order_by(AuditLog.created_at.desc(), AuditLog.id.desc()).offset(offset).limit(limit))
        return rows.all()

    async def list_audit_logs(
        self,
        restaurant_id: int,
        action: Optional[str] = None,
        entity_type: Optional[str] = None,
        limit: int = None,
        offset: int = None,
        current_user: User = None,
    ):
        """
        Kassir va xodimlar bajargan barcha amallar (to'lovlar, bekor qilishlar, o'zgartirishlar) jurnali.
        """
        db = self.db
        query = (
            select(AuditLog)
            .where(AuditLog.restaurant_id == restaurant_id)
        )

        if action:
            query = query.where(AuditLog.action == action)
        if entity_type:
            query = query.where(AuditLog.entity_type == entity_type)

        query = query.order_by(AuditLog.created_at.desc()).offset(offset).limit(limit)
        result = await db.execute(query)
        return result.scalars().all()
