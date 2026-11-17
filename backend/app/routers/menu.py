import os
import uuid
import asyncio
from pathlib import Path
import aiofiles
from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, status, UploadFile, File
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func, delete
from sqlalchemy.orm import selectinload, with_loader_criteria
from typing import List, Optional

from app.core.database import get_db
from app.core.rate_limit import RateLimiter
from app.core.image_utils import compress_image_bytes
from app.core.disk_utils import safe_write_upload
from app.core.kitchen_stations import menu_station, validated_menu_station
from app.core.security import require_role, get_optional_current_user
from app.core.config import settings
from app.models.menu import Category, MenuItem
from app.models.order import OrderItem
from app.models.user import User, UserRole
from app.schemas.menu import (
    CategoryCreate, CategoryUpdate, CategoryResponse,
    MenuItemCreate, MenuItemUpdate, MenuItemResponse, CategoryWithItems
)


from app.services.menu_support import (
    ALLOWED_IMAGE_TYPES,
    ALLOWED_IMAGE_EXTS,
    MAX_IMAGE_BYTES,
    validate_image_magic_bytes,
    _image_ext,
    check_image_upload,
    save_upload_file,
    _remove_upload_file,
)
from app.services.menu import MenuService
from app.websockets.manager import manager

router = APIRouter(prefix="/menu", tags=["🍽️ Menyu"])

# Telefon va Mac'dan kelgan suratlar ko'pincha HEIC bo'ladi, ba'zi
# brauzerlar esa turini umuman yubormaydi. Shuning uchun ro'yxat keng
# va tur noma'lum bo'lsa fayl kengaytmasiga qaraymiz.


# ─── Categories ──────────────────────────────────────────
@router.post("/categories", response_model=CategoryResponse, status_code=201,
             summary="Kategoriya qo'shish")
async def create_category(
    payload: CategoryCreate,
    db: AsyncSession = Depends(get_db, scope="function"),
    current_user: User = Depends(require_role("admin", "developer")),
):
    return await MenuService(db).create_category(payload=payload, current_user=current_user)


@router.get("/categories", response_model=List[CategoryResponse], summary="Kategoriyalar ro'yxati")
async def list_categories(
    restaurant_id: int,
    db: AsyncSession = Depends(get_db, scope="function"),
    current_user: Optional[User] = Depends(get_optional_current_user),
):
    return await MenuService(db).list_categories(restaurant_id=restaurant_id,customer_only=current_user is None)


@router.get("/categories/{category_id}", response_model=CategoryWithItems,
            summary="Kategoriya va taomlar")
async def get_category_with_items(
    category_id: int,
    db: AsyncSession = Depends(get_db, scope="function"),
    current_user: Optional[User] = Depends(get_optional_current_user),
):
    return await MenuService(db).get_category_with_items(category_id=category_id,customer_only=current_user is None)


@router.get("/full/{restaurant_id}", response_model=List[CategoryWithItems],
            summary="Xodimlar uchun to‘liq menyu")
async def get_full_menu(restaurant_id: int, db: AsyncSession = Depends(get_db, scope="function"),
    current_user: Optional[User] = Depends(get_optional_current_user)):
    if current_user is None:
        return await MenuService(db).get_customer_menu(restaurant_id)
    return await MenuService(db).get_full_menu(restaurant_id=restaurant_id)


@router.get("/customer/{restaurant_id}", response_model=List[CategoryWithItems],
            summary="Mijozlarga ko‘rsatiladigan bosh sahifa va QR menyusi")
async def get_customer_menu(restaurant_id: int, db: AsyncSession = Depends(get_db, scope="function")):
    return await MenuService(db).get_customer_menu(restaurant_id)


@router.patch("/categories/{category_id}", response_model=CategoryResponse,
              summary="Kategoriyani yangilash")
async def update_category(
    category_id: int,
    payload: CategoryUpdate,
    background_tasks: BackgroundTasks,
    db: AsyncSession = Depends(get_db, scope="function"),
    current_user: User = Depends(require_role("admin", "developer")),
):
    category = await MenuService(db).update_category(category_id=category_id, payload=payload, current_user=current_user)
    background_tasks.add_task(manager.broadcast_menu_updated, category.restaurant_id)
    return category


@router.delete("/categories/{category_id}", status_code=204, summary="Kategoriyani o'chirish")
async def delete_category(
    category_id: int,
    db: AsyncSession = Depends(get_db, scope="function"),
    current_user: User = Depends(require_role("admin", "developer")),
):
    return await MenuService(db).delete_category(category_id=category_id, current_user=current_user)


# ─── Menu Items ───────────────────────────────────────────
@router.post("/items", response_model=MenuItemResponse, status_code=201,
             summary="Taom qo'shish")
async def create_menu_item(
    payload: MenuItemCreate,
    db: AsyncSession = Depends(get_db, scope="function"),
    current_user: User = Depends(require_role("admin", "developer")),
):
    return await MenuService(db).create_menu_item(payload=payload, current_user=current_user)


@router.post(
    "/items/{item_id}/image",
    response_model=MenuItemResponse,
    summary="Taom rasmi yuklash",
    dependencies=[
        Depends(
            RateLimiter(
                times=10,
                seconds=60,
                detail="Rasm yuklash me'yordan oshdi. Iltimos, 1 daqiqa kuting.",
            )
        )
    ],
)
async def upload_item_image(
    item_id: int,
    file: UploadFile = File(...),
    db: AsyncSession = Depends(get_db, scope="function"),
    current_user: User = Depends(require_role("admin", "developer")),
):
    return await MenuService(db).upload_item_image(item_id=item_id, file=file, current_user=current_user)


@router.patch("/items/{item_id}", response_model=MenuItemResponse, summary="Taomni yangilash")
async def update_menu_item(
    item_id: int,
    payload: MenuItemUpdate,
    background_tasks: BackgroundTasks,
    db: AsyncSession = Depends(get_db, scope="function"),
    current_user: User = Depends(require_role("admin", "developer")),
):
    item = await MenuService(db).update_menu_item(item_id=item_id, payload=payload, current_user=current_user)
    restaurant_id = await db.scalar(select(Category.restaurant_id).where(Category.id == item.category_id))
    background_tasks.add_task(manager.broadcast_menu_updated, restaurant_id)
    return item


@router.delete("/items/{item_id}", status_code=204, summary="Taomni o'chirish")
async def delete_menu_item(
    item_id: int,
    db: AsyncSession = Depends(get_db, scope="function"),
    current_user: User = Depends(require_role("admin", "developer")),
):
    return await MenuService(db).delete_menu_item(item_id=item_id, current_user=current_user)


@router.patch("/items/{item_id}/toggle-stop-list", response_model=MenuItemResponse, summary="Stop-List (Tugadi / Mavjud) 1 bosishda")
async def toggle_stop_list(
    item_id: int,
    db: AsyncSession = Depends(get_db, scope="function"),
    current_user: User = Depends(require_role("admin", "waiter", "chef", "developer")),
):
    """Admin, Ofitsiant yoki Oshpaz taomni 1 bosish bilan Stop-listga kiritadi yoki chiqaradi"""
    return await MenuService(db).toggle_stop_list(item_id=item_id, current_user=current_user)
