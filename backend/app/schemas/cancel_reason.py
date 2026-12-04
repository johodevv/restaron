from typing import Optional

from pydantic import BaseModel, Field, field_validator


def _clean_name(value):
    if value is None:
        return value
    value = " ".join(str(value).split())
    if len(value) < 2:
        raise ValueError("Sabab nomi kamida 2 belgi bo‘lsin")
    return value


class CancelReasonCreate(BaseModel):
    model_config = {"extra": "forbid"}
    name: str = Field(..., max_length=120)
    write_off: bool = False
    comment_required: bool = False
    sort_order: Optional[int] = Field(default=None, ge=0, le=1000)

    _name = field_validator("name")(classmethod(lambda cls, v: _clean_name(v)))


class CancelReasonUpdate(BaseModel):
    model_config = {"extra": "forbid"}
    name: Optional[str] = Field(default=None, max_length=120)
    write_off: Optional[bool] = None
    comment_required: Optional[bool] = None
    is_active: Optional[bool] = None
    sort_order: Optional[int] = Field(default=None, ge=0, le=1000)

    _name = field_validator("name")(classmethod(lambda cls, v: _clean_name(v)))


class CancelReasonResponse(BaseModel):
    id: int
    restaurant_id: int
    name: str
    write_off: bool
    comment_required: bool
    is_active: bool
    sort_order: int

    model_config = {"from_attributes": True}
