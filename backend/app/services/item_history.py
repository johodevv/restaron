"""Capture category names when a line is sold, never backfill historical guesses."""
from sqlalchemy import select
from app.models.menu import Category


async def category_history(db, menu_item):
    cache = db.info.setdefault('order_category_history', {})
    identity = menu_item.category_id
    if identity not in cache:
        cache[identity] = await db.scalar(select(Category.name).where(Category.id == identity))
    return {'category_name_snapshot': cache[identity]}
