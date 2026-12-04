from sqlalchemy import Boolean, Column, ForeignKey, Integer, String
from sqlalchemy.sql import func

from app.core.database import Base
from app.core.types import UTCDateTime


class CancelReason(Base):
    """Why a dish already sent to the kitchen (or a whole order) was cancelled — AliPos «Причины отмены».

    `write_off`: the dish was already made, so it is a loss (списание); otherwise nothing was wasted.
    `comment_required`: staff must also type why (e.g. «Boshqa»).
    Reasons are never deleted, only switched off, so old cancellations keep their reason.
    """
    __tablename__ = "cancel_reasons"

    id = Column(Integer, primary_key=True, index=True)
    restaurant_id = Column(Integer, ForeignKey("restaurants.id", ondelete="CASCADE"), nullable=False, index=True)
    name = Column(String(120), nullable=False)
    write_off = Column(Boolean, nullable=False, default=False, server_default="0")
    comment_required = Column(Boolean, nullable=False, default=False, server_default="0")
    is_active = Column(Boolean, nullable=False, default=True, server_default="1")
    sort_order = Column(Integer, nullable=False, default=0, server_default="0")
    created_at = Column(UTCDateTime(), server_default=func.now())
