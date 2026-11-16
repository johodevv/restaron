"""Validated audit API data models."""

from datetime import datetime
from typing import Optional, Any, Dict
from pydantic import BaseModel, ConfigDict

class AuditLogResponse(BaseModel):
    id: int
    restaurant_id: int
    user_id: Optional[int] = None
    user_name: Optional[str] = None
    user_role: Optional[str] = None
    action: str
    entity_type: Optional[str] = None
    entity_id: Optional[str] = None
    details: Optional[Dict[str, Any]] = None
    ip_address: Optional[str] = None
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)
