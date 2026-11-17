from decimal import Decimal
from typing import Literal
from pydantic import BaseModel, Field, ConfigDict


CheckoutPolicy = Literal['off', 'warn', 'block']


class CheckoutPolicyUpdate(BaseModel):
    checkout_policy: CheckoutPolicy


class ItemCreate(BaseModel):
    restaurant_id:int=Field(gt=0)
    name:str=Field(min_length=1,max_length=200)
    unit:Literal['kg','l','dona']


class StockLine(BaseModel):
    item_id:int=Field(gt=0)
    quantity:Decimal=Field(ge=0,max_digits=18,decimal_places=6)
    unit:Literal['kg','g','l','ml','dona']
    unit_cost:Decimal|None=Field(default=None,ge=0,max_digits=18,decimal_places=6)


class DocumentCreate(BaseModel):
    restaurant_id:int=Field(gt=0)
    event_key:str=Field(min_length=8,max_length=100)
    kind:Literal['opening','receipt','waste','count','reversal']
    note:str=Field(min_length=1,max_length=1000)
    supplier:str|None=Field(default=None,max_length=200)
    reverses_id:int|None=Field(default=None,gt=0)
    lines:list[StockLine]=Field(default_factory=list,max_length=200)


class RecipeCreate(BaseModel):
    restaurant_id:int=Field(gt=0)
    menu_item_id:int=Field(gt=0)
    yield_quantity:Decimal=Field(gt=0,max_digits=18,decimal_places=6)
    lines:list[StockLine]=Field(min_length=1,max_length=200)
