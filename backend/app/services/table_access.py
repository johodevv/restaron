"""Request-scoped tables operations. HTTP dependencies are resolved by the router."""
import random
from fastapi import HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from app.models.table import Table, TableStatus
from app.models.user import User, UserRole
from app.websockets.manager import manager
from app.services.tables_support import (
    _assignment_result,
)
from app.schemas.table import (
    TableAssignmentRequest,
)


class TableAccessService:
    def __init__(self, db: AsyncSession):
        self.db = db

    async def assignment_waiters(self, restaurant_id: int, user=None):
        db = self.db
        if user.role != UserRole.DEVELOPER and restaurant_id != user.restaurant_id:
            raise HTTPException(403, 'Boshqa restoran xodimlarini ko‘rish mumkin emas')
        rows = (await db.execute(select(User.id, User.full_name).where(
            User.restaurant_id == restaurant_id, User.role == UserRole.WAITER,
            User.is_active == True, User.is_approved == True).order_by(User.full_name, User.id))).all()
        return [{'id':row[0], 'full_name':row[1]} for row in rows]

    async def claim_table(self, table_id: int, user=None):
        db = self.db
        from app.core.table_assignment import assign_table
        table, changed = await assign_table(db, table_id, user, helper=True)
        return await _assignment_result(db, table, changed)

    async def open_waiter_table(self, table_id: int, user=None):
        db = self.db
        from app.core.table_assignment import assign_table, open_accounts
        from app.services.orders_support import load_order_full, build_order_response
        # Another waiter's occupied table opens for adding items; it keeps its waiter.
        table, changed = await assign_table(db, table_id, user, helper=True)
        accounts = (await open_accounts(db, [table_id]))[table_id]
        orders = [build_order_response(await load_order_full(db, row[0].id)) for row in accounts]
        response = await _assignment_result(db, table, changed)
        return {'table': response, 'orders': orders}

    async def release_table_claim(self, table_id: int, user=None):
        db = self.db
        from app.core.table_assignment import assign_table
        table, changed = await assign_table(db, table_id, user, release=True, helper=True)
        return await _assignment_result(db, table, changed)

    async def reassign_table(self, table_id: int, payload: TableAssignmentRequest, user=None):
        db = self.db
        from app.core.table_assignment import assign_table
        table, changed = await assign_table(db, table_id, user, waiter_id=payload.waiter_id, admin=True)
        return await _assignment_result(db, table, changed)

    async def unlock_table(self, table_id: int, current_user: User=None):
        """Ofitsiant stolga borib kodni ko'rib stolni faollashtiradi"""
        db = self.db
        result = await db.execute(select(Table).where(Table.id == table_id))
        table = result.scalar_one_or_none()
        if not table:
            raise HTTPException(status_code=404, detail="Stol topilmadi")

        # Stol va foydalanuvchi restorani mos bo'lsin (developer istisno)
        user_role = current_user.role.value if hasattr(current_user.role, "value") else str(current_user.role)
        if user_role != "developer" and table.restaurant_id != current_user.restaurant_id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Boshqa restoranning stolini ochishga ruxsat yo'q",
            )

        table.is_unlocked = True
        table.status = TableStatus.OCCUPIED
        await db.flush()
        await db.commit()

        # Barcha mijoz va xodimlarga e'lon qilish
        await manager.broadcast_to_restaurant(
            table.restaurant_id,
            {
                "type": "table_unlocked",
                "table_id": table.id,
                "table_number": table.number,
                "message": f"Stol #{table.number} ofitsiant tomonidan faollashtirildi!",
            },
        )
        return {"status": "success", "message": f"Stol #{table.number} muvaffaqiyatli ochildi", "is_unlocked": True}

    async def lock_table(self, table_id: int, current_user: User=None):
        """Ofitsiant yoki Admin stolni qayta bloklaydi va yangi PIN generatsiya qiladi"""
        db = self.db
        result = await db.execute(select(Table).where(Table.id == table_id))
        table = result.scalar_one_or_none()
        if not table:
            raise HTTPException(status_code=404, detail="Stol topilmadi")

        table.is_unlocked = False
        table.current_pin = f"{random.randint(1000, 9999)}"
        await db.flush()
        await db.commit()

        await manager.broadcast_to_restaurant(
            table.restaurant_id,
            {
                "type": "table_status_updated",
                "table_id": table.id,
                "table_number": table.number,
                "is_unlocked": False,
                "pin": table.current_pin,
                "message": f"Stol #{table.number} qayta qulflandi. Yangi kod: {table.current_pin}",
            },
        )
        return {"status": "success", "message": f"Stol #{table.number} qulflandi", "pin": table.current_pin, "is_unlocked": False}
