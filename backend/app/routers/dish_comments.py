"""Ready dish comments: staff read the list; admin adds, renames, sorts and switches comments off."""
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.audit import log_audit_event
from app.core.database import get_db
from app.core.dish_comments import ensure_default_comments
from app.core.security import require_role
from app.models.dish_comment import DishComment
from app.models.menu import Category
from app.models.user import User
from app.schemas.dish_comment import DishCommentCreate, DishCommentResponse, DishCommentUpdate

router = APIRouter(prefix="/dish-comments", tags=["Taom izohlari"])
EDITORS = ("admin", "developer")


def _restaurant_of(user: User, asked: Optional[int]) -> int:
    role = user.role.value if hasattr(user.role, "value") else str(user.role)
    if role == "developer" and asked:
        return asked
    return user.restaurant_id or asked or 1


async def _duplicate(db, restaurant_id, text, category_id, skip_id=None) -> bool:
    query = select(DishComment.id).where(DishComment.restaurant_id == restaurant_id,
                                         DishComment.is_active.is_(True),
                                         func.lower(DishComment.text) == text.lower(),
                                         DishComment.category_id.is_(None) if category_id is None
                                         else DishComment.category_id == category_id)
    if skip_id:
        query = query.where(DishComment.id != skip_id)
    return (await db.execute(query)).first() is not None


async def _check_category(db, restaurant_id: int, category_id: Optional[int]) -> None:
    if category_id is None:
        return
    category = await db.get(Category, category_id)
    if not category or category.restaurant_id != restaurant_id:
        raise HTTPException(422, "Kategoriya topilmadi")


async def _own_comment(db, comment_id: int, user: User) -> DishComment:
    comment = await db.get(DishComment, comment_id)
    if not comment or comment.restaurant_id != _restaurant_of(user, comment.restaurant_id if comment else None):
        raise HTTPException(404, "Izoh topilmadi")
    return comment


def _audit(db, comment, user, details):
    return log_audit_event(db=db, restaurant_id=comment.restaurant_id, action="dish_comment_changed", user=user,
                           entity_type="dish_comment", entity_id=comment.id, details=details)


@router.get("/", response_model=List[DishCommentResponse], summary="Taom izohlari (tayyor)")
async def list_comments(
    restaurant_id: Optional[int] = None,
    include_inactive: bool = False,
    db: AsyncSession = Depends(get_db, scope="function"),
    current_user: User = Depends(require_role("waiter", "cashier", "admin", "developer")),
):
    rid = _restaurant_of(current_user, restaurant_id)
    if await ensure_default_comments(db, rid):
        await db.commit()
    query = select(DishComment).where(DishComment.restaurant_id == rid)
    role = current_user.role.value if hasattr(current_user.role, "value") else str(current_user.role)
    if not (include_inactive and role in EDITORS):
        query = query.where(DishComment.is_active.is_(True))
    return (await db.execute(query.order_by(DishComment.sort_order, DishComment.id))).scalars().all()


@router.post("/", response_model=DishCommentResponse, status_code=201, summary="Yangi izoh")
async def create_comment(
    payload: DishCommentCreate,
    restaurant_id: Optional[int] = None,
    db: AsyncSession = Depends(get_db, scope="function"),
    current_user: User = Depends(require_role(*EDITORS)),
):
    rid = _restaurant_of(current_user, restaurant_id)
    await ensure_default_comments(db, rid)
    await _check_category(db, rid, payload.category_id)
    if await _duplicate(db, rid, payload.text, payload.category_id):
        raise HTTPException(409, "Bunday izoh ro‘yxatda bor")
    order = payload.sort_order
    if order is None:
        order = ((await db.execute(select(func.max(DishComment.sort_order))
                                   .where(DishComment.restaurant_id == rid))).scalar() or 0) + 1
    comment = DishComment(restaurant_id=rid, text=payload.text, category_id=payload.category_id,
                          is_active=True, sort_order=order)
    db.add(comment)
    await db.flush()
    await _audit(db, comment, current_user, {"change": "created", "text": comment.text,
                                             "category_id": comment.category_id})
    await db.commit()
    await db.refresh(comment)
    return comment


@router.patch("/{comment_id}", response_model=DishCommentResponse, summary="Izohni o‘zgartirish")
async def update_comment(
    comment_id: int,
    payload: DishCommentUpdate,
    db: AsyncSession = Depends(get_db, scope="function"),
    current_user: User = Depends(require_role(*EDITORS)),
):
    comment = await _own_comment(db, comment_id, current_user)
    changes = payload.model_dump(exclude_unset=True)
    if "category_id" in changes:
        await _check_category(db, comment.restaurant_id, changes["category_id"])
    if (changes.get("is_active", comment.is_active) and
            await _duplicate(db, comment.restaurant_id, changes.get("text", comment.text),
                             changes.get("category_id", comment.category_id), skip_id=comment.id)):
        raise HTTPException(409, "Bunday izoh ro‘yxatda bor")
    before = {key: getattr(comment, key) for key in changes}
    for key, value in changes.items():
        setattr(comment, key, value)
    await _audit(db, comment, current_user, {"change": "updated", "before": before, "after": changes})
    await db.commit()
    await db.refresh(comment)
    return comment


@router.delete("/{comment_id}", status_code=204, summary="Izohni o‘chirish (ro‘yxatdan olinadi)")
async def delete_comment(
    comment_id: int,
    db: AsyncSession = Depends(get_db, scope="function"),
    current_user: User = Depends(require_role(*EDITORS)),
):
    comment = await _own_comment(db, comment_id, current_user)
    if comment.is_active:
        comment.is_active = False
        await _audit(db, comment, current_user, {"change": "switched_off", "text": comment.text})
        await db.commit()
