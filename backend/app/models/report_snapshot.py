"""Additive report storage. Never cascades into sales or employee accounts."""
from datetime import datetime, timezone
from sqlalchemy import Column, Integer, String, JSON, ForeignKey
from app.core.database import Base
from app.core.types import UTCDateTime


class ReportSnapshot(Base):
    __tablename__ = 'report_snapshots'
    id = Column(Integer, primary_key=True)
    restaurant_id = Column(Integer, ForeignKey('restaurants.id'), nullable=False, index=True)
    created_by_id = Column(Integer, nullable=False)
    created_by_name = Column(String(200), nullable=False)
    created_at = Column(UTCDateTime(), default=lambda: datetime.now(timezone.utc), nullable=False)
    report_type = Column(String(40), nullable=False)
    calculation_version = Column(String(20), nullable=False, default='1')
    supersedes_id = Column(Integer, ForeignKey('report_snapshots.id'), nullable=True)
    request_json = Column(JSON, nullable=False)
    result_json = Column(JSON, nullable=False)
