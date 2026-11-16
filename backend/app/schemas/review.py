"""Validated review API data models."""

from pydantic import BaseModel, Field
from typing import Optional

class ReviewCreate(BaseModel):
    restaurant_id: int
    order_id: Optional[int] = None
    menu_item_id: Optional[int] = None
    food_rating: Optional[int] = Field(None, ge=1, le=5)
    food_comment: Optional[str] = None
    comment: Optional[str] = None
    waiter_id: Optional[int] = None
    service_rating: Optional[int] = Field(None, ge=1, le=5)
    service_comment: Optional[str] = None
    customer_name: Optional[str] = None
    qr_token: Optional[str] = Field(None, max_length=100)
