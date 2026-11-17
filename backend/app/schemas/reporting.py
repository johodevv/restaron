from typing import Literal
from pydantic import BaseModel, Field


class SnapshotCreate(BaseModel):
    restaurant_id: int = Field(gt=0)
    report_type: str = Field(max_length=40)
    from_at: str = Field(max_length=40)
    to_at: str = Field(max_length=40)
    sort: str = Field(default='-sales_amount', max_length=40)
    supersedes_id: int | None = Field(default=None, gt=0)
