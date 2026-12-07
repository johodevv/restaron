"""Request-scoped menu operations. HTTP dependencies are resolved by the router."""
from fastapi import HTTPException, UploadFile
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func
from sqlalchemy.orm import selectinload, with_loader_criteria
from app.core.kitchen_stations import menu_station, validated_menu_station
from app.models.menu import Category, MenuItem
from app.models.order import OrderItem
from app.models.user import User
from app.schemas.menu import CategoryCreate, CategoryUpdate, CategoryResponse, MenuItemCreate, MenuItemUpdate, MenuItemResponse, CategoryWithItems
from app.services.menu_support import (
    check_image_upload,
    save_upload_file,
)
from app.services.customer_menu import group_customer_recommendations


class MenuService:
    def __init__(self, db: AsyncSession):
        self.db = db

    async def create_category(self, payload: CategoryCreate, current_user: User=None):
        db = self.db
        category = Category(**payload.model_dump())
        db.add(category)
        await db.flush()
        await db.refresh(category)
        return CategoryResponse.model_validate(category)

    async def list_categories(self, restaurant_id: int, customer_only=False):
        if customer_only:
            return [CategoryResponse.model_validate(category)
                    for category in await self.get_customer_menu(restaurant_id)]
        db = self.db
        query=select(Category)
        result = await db.execute(
            query
            .where(Category.restaurant_id == restaurant_id, Category.is_active == True)
            .order_by(Category.sort_order, Category.id)
        )
        return [CategoryResponse.model_validate(c) for c in result.scalars().all()]

    async def get_category_with_items(self, category_id: int, customer_only=False):
        if customer_only and category_id < 0:
            groups = await self.get_customer_menu(-category_id)
            group = next((category for category in groups if category.id == category_id), None)
            if group is None:
                raise HTTPException(status_code=404, detail="Kategoriya topilmadi")
            return group
        db = self.db
        query=select(Category)
        condition=MenuItem.is_deleted==False
        if customer_only:
            query=query.where(Category.show_on_landing==True,Category.is_active==True)
            condition=condition & (MenuItem.is_available==True) & (MenuItem.is_stop_list==False) & (MenuItem.show_on_customer_menu==True) & (MenuItem.show_in_recommendations==False)
        result = await db.execute(
            query
            .options(selectinload(Category.items), with_loader_criteria(MenuItem, condition))
            .where(Category.id == category_id)
        )
        category = result.scalar_one_or_none()
        if not category:
            raise HTTPException(status_code=404, detail="Kategoriya topilmadi")
        return CategoryWithItems.model_validate(category)

    async def get_full_menu(self, restaurant_id: int):
        """Complete menu used by staff, including items hidden from customers."""
        db = self.db
        result = await db.execute(
            select(Category)
            .options(selectinload(Category.items), with_loader_criteria(MenuItem, MenuItem.is_deleted == False))
            .where(Category.restaurant_id == restaurant_id, Category.is_active == True)
            .order_by(Category.sort_order, Category.id)
        )
        return [CategoryWithItems.model_validate(c) for c in result.scalars().all()]

    async def get_customer_menu(self, restaurant_id: int):
        result = await self.db.execute(
            select(Category)
            .where(Category.restaurant_id == restaurant_id,
                   Category.is_active == True, Category.show_on_landing == True)
            .options(selectinload(Category.items), with_loader_criteria(
                MenuItem, (MenuItem.is_deleted == False)
                & (MenuItem.is_available == True)
                & (MenuItem.is_stop_list == False)
                & (MenuItem.show_on_customer_menu == True)))
            .execution_options(populate_existing=True)
            .order_by(Category.sort_order, Category.id)
        )
        categories = [CategoryWithItems.model_validate(category)
                      for category in result.scalars().all() if category.items]
        return group_customer_recommendations(categories, restaurant_id)

    async def update_category(self, category_id: int, payload: CategoryUpdate, current_user: User=None):
        db = self.db
        result = await db.execute(select(Category).where(Category.id == category_id))
        category = result.scalar_one_or_none()
        if not category:
            raise HTTPException(status_code=404, detail="Kategoriya topilmadi")
        for field, value in payload.model_dump(exclude_unset=True).items():
            setattr(category, field, value)
        await db.flush()
        await db.refresh(category)
        return CategoryResponse.model_validate(category)

    async def delete_category(self, category_id: int, current_user: User=None):
        db = self.db
        result = await db.execute(select(Category).where(Category.id == category_id))
        category = result.scalar_one_or_none()
        if not category:
            raise HTTPException(status_code=404, detail="Kategoriya topilmadi")

        # Kategoriya o'chirilsa ichidagi taomlar ham o'chadi. Agar o'sha
        # taomlar eski buyurtmalarda ishlatilgan bo'lsa, cheklar arxivi
        # buziladi — shuning uchun to'xtatamiz va nimani qilish kerakligini
        # aytamiz.
        used_res = await db.execute(
            select(MenuItem.name, func.count(OrderItem.id))
            .join(OrderItem, OrderItem.menu_item_id == MenuItem.id)
            .where(MenuItem.category_id == category.id)
            .group_by(MenuItem.id)
        )
        used_names = [row[0] for row in used_res.all()]
        if used_names:
            ro_yxat = ", ".join(used_names[:5])
            agar = " va boshqalar" if len(used_names) > 5 else ""
            raise HTTPException(
                status_code=400,
                detail=f"\"{category.name}\" kategoriyasini o'chirib bo'lmaydi: ichidagi "
                       f"{len(used_names)} ta taom eski buyurtmalarda ishlatilgan "
                       f"({ro_yxat}{agar}). Chek tarixi buzilmasligi uchun avval shu "
                       f"taomlarni boshqa kategoriyaga ko'chiring yoki \"Stop-list\" "
                       f"orqali yashiring.",
            )

        await db.delete(category)

    async def create_menu_item(self, payload: MenuItemCreate, current_user: User=None):
        db = self.db
        data = payload.model_dump()
        data['kitchen_station'] = validated_menu_station(data['kitchen_station'])
        item = MenuItem(**data)
        db.add(item)
        await db.flush()
        await db.refresh(item)
        return MenuItemResponse.model_validate(item)

    async def upload_item_image(self, item_id: int, file: UploadFile=..., current_user: User=None):
        db = self.db
        ext = check_image_upload(file)

        result = await db.execute(select(MenuItem).where(MenuItem.id == item_id))
        item = result.scalar_one_or_none()
        if not item:
            raise HTTPException(status_code=404, detail="Taom topilmadi")

        image_url = await save_upload_file(file, "menu_items", ext)
        item.image_url = image_url
        await db.flush()
        await db.refresh(item)
        # Retain the previous immutable image for shared links/history and rollback.
        # Reference-aware maintenance can remove unreferenced images later.
        return MenuItemResponse.model_validate(item)

    async def update_menu_item(self, item_id: int, payload: MenuItemUpdate, current_user: User=None):
        db = self.db
        result = await db.execute(select(MenuItem).where(MenuItem.id == item_id))
        item = result.scalar_one_or_none()
        if not item:
            raise HTTPException(status_code=404, detail="Taom topilmadi")
        data = payload.model_dump(exclude_unset=True)
        if 'show_on_customer_menu' in data and data['show_on_customer_menu'] is None:
            raise HTTPException(422, "Mijoz menyusida ko‘rsatish tanlovi bo‘sh bo‘lmasligi kerak")
        if 'show_in_recommendations' in data and data['show_in_recommendations'] is None:
            raise HTTPException(422, "Tavsiya etamiz tanlovi bo‘sh bo‘lmasligi kerak")
        if 'price' in data and data['price'] is None:
            raise HTTPException(422, "Taom narxi bo'sh bo'lishi mumkin emas")
        if 'kitchen_station' in data:
            station = data['kitchen_station']
            if station != item.kitchen_station or menu_station(station):
                data['kitchen_station'] = validated_menu_station(station)
        if any(field in data and data[field] != getattr(item, field) for field in ('is_weighted', 'unit')):
            used = await db.scalar(select(OrderItem.id).where(OrderItem.menu_item_id == item.id).limit(1))
            if used:
                raise HTTPException(409, "Buyurtmalarda ishlatilgan taomning o'lchov turini almashtirmang. Yangi taom oching")
        for field, value in data.items():
            setattr(item, field, value)
        await db.flush()
        await db.refresh(item)
        return MenuItemResponse.model_validate(item)

    async def delete_menu_item(self, item_id: int, current_user: User=None):
        db = self.db
        result = await db.execute(select(MenuItem).where(MenuItem.id == item_id))
        item = result.scalar_one_or_none()
        if not item:
            raise HTTPException(status_code=404, detail="Taom topilmadi")

        # Keep the item and its image for historical receipts and open orders.
        item.is_deleted = True
        item.is_available = False
        item.is_stop_list = True
        await db.flush()

    async def toggle_stop_list(self, item_id: int, current_user: User=None):
        """Admin, Ofitsiant yoki Oshpaz taomni 1 bosish bilan Stop-listga kiritadi yoki chiqaradi"""
        db = self.db
        result = await db.execute(
            select(MenuItem).options(selectinload(MenuItem.category)).where(MenuItem.id == item_id)
        )
        item = result.scalar_one_or_none()
        if not item:
            raise HTTPException(status_code=404, detail="Taom topilmadi")

        if item.is_deleted:
            raise HTTPException(409, "O'chirilgan taomni stop-list orqali tiklab bo'lmaydi")
        # Holatni teskarisiga o'zgartirish
        new_stop_state = not bool(item.is_stop_list)
        item.is_stop_list = new_stop_state
        item.is_available = not new_stop_state

        await db.flush()
        await db.commit()
        await db.refresh(item)

        # Real-time WebSocket orqali barcha ulanganlarga tarqatish
        if item.category:
            from app.websockets.manager import manager
            await manager.broadcast_to_restaurant(
                item.category.restaurant_id,
                {
                    "type": "stop_list_updated",
                    "item_id": item.id,
                    "item_name": item.name,
                    "is_stop_list": item.is_stop_list,
                    "is_available": item.is_available,
                    "message": f"Taom '{item.name}' {'stop-listga kiritildi (tugadi)' if item.is_stop_list else 'stop-listdan chiqarildi'}",
                }
            )
            await manager.broadcast_menu_updated(item.category.restaurant_id)

        return MenuItemResponse.model_validate(item)
