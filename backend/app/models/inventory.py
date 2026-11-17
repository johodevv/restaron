"""Append-only warehouse ledger with versioned recipes and decimal stock values."""
from datetime import datetime, timezone
from sqlalchemy import Column, Integer, String, Text, Numeric, JSON, ForeignKey, UniqueConstraint, Index
from app.core.database import Base
from app.core.types import UTCDateTime


class InventoryItem(Base):
    __tablename__='inventory_items'
    __table_args__=(UniqueConstraint('restaurant_id','name'),)
    id=Column(Integer,primary_key=True)
    restaurant_id=Column(Integer,ForeignKey('restaurants.id'),nullable=False,index=True)
    name=Column(String(200),nullable=False)
    unit=Column(String(10),nullable=False)
    quantity=Column(Numeric(24,6),nullable=False,default=0)
    stock_value=Column(Numeric(24,6),nullable=False,default=0)
    opening_recorded=Column(Integer,nullable=False,default=0)


class InventoryDocument(Base):
    __tablename__='inventory_documents'
    __table_args__=(UniqueConstraint('restaurant_id','event_key'),UniqueConstraint('reverses_id'))
    id=Column(Integer,primary_key=True)
    restaurant_id=Column(Integer,ForeignKey('restaurants.id'),nullable=False,index=True)
    event_key=Column(String(120),nullable=False)
    kind=Column(String(30),nullable=False)
    request_hash=Column(String(64),nullable=False)
    user_id=Column(Integer,nullable=False)
    user_name=Column(String(200),nullable=False)
    note=Column(Text,nullable=False)
    supplier=Column(String(200),nullable=True)
    order_id=Column(Integer,nullable=True,index=True)
    reverses_id=Column(Integer,ForeignKey('inventory_documents.id'),nullable=True)
    created_at=Column(UTCDateTime(),default=lambda:datetime.now(timezone.utc),nullable=False)


class InventoryCheckoutIssue(Base):
    """A paid order whose recipe consumption could not be recorded."""
    __tablename__ = 'inventory_checkout_issues'
    __table_args__ = (UniqueConstraint('restaurant_id', 'order_id'),
                      Index('ix_inventory_checkout_issues_period', 'restaurant_id', 'created_at'))
    id = Column(Integer, primary_key=True)
    restaurant_id = Column(Integer, ForeignKey('restaurants.id'), nullable=False)
    order_id = Column(Integer, nullable=False)
    order_number = Column(String(100), nullable=False)
    reason = Column(Text, nullable=False)
    created_at = Column(UTCDateTime(), default=lambda: datetime.now(timezone.utc), nullable=False)


class InventoryMovement(Base):
    __tablename__='inventory_movements'
    id=Column(Integer,primary_key=True)
    document_id=Column(Integer,ForeignKey('inventory_documents.id'),nullable=False,index=True)
    item_id=Column(Integer,ForeignKey('inventory_items.id'),nullable=False,index=True)
    item_name=Column(String(200),nullable=False)
    unit=Column(String(10),nullable=False)
    quantity=Column(Numeric(24,6),nullable=False)
    value=Column(Numeric(24,6),nullable=False)
    recipe_version_id=Column(Integer,nullable=True)


class RecipeVersion(Base):
    __tablename__='inventory_recipe_versions'
    id=Column(Integer,primary_key=True)
    restaurant_id=Column(Integer,ForeignKey('restaurants.id'),nullable=False,index=True)
    menu_item_id=Column(Integer,ForeignKey('menu_items.id'),nullable=False,index=True)
    menu_name=Column(String(200),nullable=False)
    output_unit=Column(String(10),nullable=False)
    yield_quantity=Column(Numeric(24,6),nullable=False)
    lines_json=Column(JSON,nullable=False)
    created_at=Column(UTCDateTime(),default=lambda:datetime.now(timezone.utc),nullable=False)
