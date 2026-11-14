"""Typed staff work-screen snapshot using the existing endpoint schemas."""
from pydantic import BaseModel
from app.schemas.table import TableResponse
from app.schemas.order import OrderSummary, WaiterCallResponse


class POSStateResponse(BaseModel):
    tables: list[TableResponse]
    orders: list[OrderSummary]
    ready_orders: list[OrderSummary]
    calls: list[WaiterCallResponse]
