from typing import Literal
from pydantic import BaseModel, Field


class SnapshotCreate(BaseModel):
    restaurant_id: int = Field(gt=0)
    report_type: str = Field(max_length=40)
    from_at: str = Field(max_length=40)
    to_at: str = Field(max_length=40)
    sort: str = Field(default='-sales_amount', max_length=40)
    supersedes_id: int | None = Field(default=None, gt=0)


class ShiftCashCount(BaseModel):
    counted_cash: float = Field(ge=0, le=10_000_000_000, allow_inf_nan=False)
    opening_cash: float = Field(ge=0, le=10_000_000_000, allow_inf_nan=False)
    other_cash_in: float = Field(default=0, ge=0, le=10_000_000_000, allow_inf_nan=False)
    other_cash_out: float = Field(default=0, ge=0, le=10_000_000_000, allow_inf_nan=False)
