from sqlalchemy import Boolean, Column, ForeignKey, Integer, String
from sqlalchemy.sql import func

from app.core.database import Base
from app.core.types import UTCDateTime


class DishComment(Base):
    """A ready comment the waiter taps on a dish — AliPos «Комментарии» (e.g. «Piyozsiz», «Muzsiz»).

    `category_id` empty: offered for every dish; set: only for dishes of that category.
    The chosen text is copied into the order line's `special_note`, so editing or switching a
    comment off never changes orders already taken.
    """
    __tablename__ = "dish_comments"

    id = Column(Integer, primary_key=True, index=True)
    restaurant_id = Column(Integer, ForeignKey("restaurants.id", ondelete="CASCADE"), nullable=False, index=True)
    text = Column(String(60), nullable=False)
    category_id = Column(Integer, ForeignKey("categories.id", ondelete="SET NULL"), nullable=True)
    is_active = Column(Boolean, nullable=False, default=True, server_default="1")
    sort_order = Column(Integer, nullable=False, default=0, server_default="0")
    created_at = Column(UTCDateTime(), server_default=func.now())
