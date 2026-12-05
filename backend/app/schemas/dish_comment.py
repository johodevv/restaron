from typing import Optional

from pydantic import BaseModel, Field, field_validator


def _clean_text(value):
    if value is None:
        return value
    value = " ".join(str(value).split())
    if len(value) < 2:
        raise ValueError("Izoh kamida 2 belgi bo‘lsin")
    return value


class DishCommentCreate(BaseModel):
    model_config = {"extra": "forbid"}
    text: str = Field(..., max_length=60)
    category_id: Optional[int] = None
    sort_order: Optional[int] = Field(default=None, ge=0, le=1000)

    _text = field_validator("text")(classmethod(lambda cls, v: _clean_text(v)))


class DishCommentUpdate(BaseModel):
    model_config = {"extra": "forbid"}
    text: Optional[str] = Field(default=None, max_length=60)
    category_id: Optional[int] = None
    is_active: Optional[bool] = None
    sort_order: Optional[int] = Field(default=None, ge=0, le=1000)

    _text = field_validator("text")(classmethod(lambda cls, v: _clean_text(v)))


class DishCommentResponse(BaseModel):
    id: int
    restaurant_id: int
    text: str
    category_id: Optional[int] = None
    is_active: bool
    sort_order: int

    model_config = {"from_attributes": True}
