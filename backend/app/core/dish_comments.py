"""Ready dish comments (AliPos «Комментарии»): the waiter taps them on the dish sheet instead of typing."""
from sqlalchemy import func, select

from app.models.dish_comment import DishComment

# Seeded once per restaurant, the first time its list is read; the admin edits or switches them off.
DEFAULT_COMMENTS = ("Piyozsiz", "Achchiq qilmang", "Achchiqroq", "Tuzi kam", "Muzsiz", "Tezroq")


async def ensure_default_comments(db, restaurant_id: int) -> bool:
    """Create the default list for a restaurant that has never had one. Returns True when added."""
    count = (await db.execute(select(func.count(DishComment.id))
                              .where(DishComment.restaurant_id == restaurant_id))).scalar() or 0
    if count:
        return False
    for order, text in enumerate(DEFAULT_COMMENTS):
        db.add(DishComment(restaurant_id=restaurant_id, text=text, is_active=True, sort_order=order))
    await db.flush()
    return True
