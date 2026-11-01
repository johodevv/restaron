"""Durable kitchen cancellation history and admin-only live notices."""
import logging
from fastapi import HTTPException
from app.core.audit import log_audit_event
from app.websockets.manager import manager

logger = logging.getLogger(__name__)


async def record_kitchen_cancellation(*, db, restaurant_id, action, user, entity_type, entity_id, details):
    entry = await log_audit_event(db=db, restaurant_id=restaurant_id, action=action,
        user=user, entity_type=entity_type, entity_id=entity_id, details=details)
    if entry is None:
        raise HTTPException(503, 'Bekor qilish tarixi saqlanmadi. Taom o‘chirilmadi; qayta urining.')
    if user.role.value != 'waiter':
        return None
    return {
        'type': 'kitchen_item_cancelled', 'audit_id': entry.id,
        'restaurant_id': restaurant_id, 'waiter_id': user.id,
        'waiter_name': user.full_name or user.username, **details,
    }


async def notify_kitchen_cancellation(event):
    # Call only after commit. A disconnected admin can still read the audit log.
    if event is not None:
        try:
            await manager.broadcast_to_role(event['restaurant_id'], 'admin', event)
        except Exception:
            logger.exception('Saved kitchen cancellation live notice was unavailable')
