"""Request-scoped tables operations. HTTP dependencies are resolved by the router."""
import uuid
from fastapi import HTTPException
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func
from typing import Optional, Dict, Any
from app.core.transactions import lock_rows
from app.core.deposits import set_deposit
from app.models.table import Table, TableStatus
from app.models.user import User
from app.models.order import Order
from app.schemas.table import TableCreate, TableUpdate, TableReserveRequest
from app.websockets.manager import manager
from app.core.audit import log_audit_event
from app.services.tables_support import (
    ensure_table_number_free,
    generate_qr_image,
    get_open_orders,
    get_qr_base_url,
    norm_zone,
    open_orders_count,
    table_responses_with_accounts,
)


class TableManagementService:
    def __init__(self, db: AsyncSession):
        self.db = db

    async def create_table(self, payload: TableCreate, current_user: User=None):
        """Yangi stol yaratish va avtomatik QR kod generatsiya"""
        db = self.db
        await ensure_table_number_free(
            db, payload.restaurant_id, payload.number, payload.room
        )

        qr_token = str(uuid.uuid4())
        qr_url = f"{get_qr_base_url()}/?table={qr_token}"
        qr_image_url = generate_qr_image(qr_url, qr_token)

        table = Table(
            restaurant_id=payload.restaurant_id,
            number=payload.number,
            name=payload.name,
            room=norm_zone(payload.room),
            capacity=payload.capacity,
            qr_token=qr_token,
            qr_image_url=qr_image_url,
        )
        db.add(table)
        await db.flush()
        await db.refresh(table)
        return (await table_responses_with_accounts(db, [table]))[0]

    async def list_tables(self, restaurant_id: int, current_user: User=None):
        db = self.db
        result = await db.execute(
            select(Table)
            .where(Table.restaurant_id == restaurant_id)
            .order_by(Table.number)
        )
        tables = result.scalars().all()
        return await table_responses_with_accounts(db, tables)

    async def get_table(self, table_id: int, current_user: User=None):
        db = self.db
        result = await db.execute(select(Table).where(Table.id == table_id))
        table = result.scalar_one_or_none()
        if not table:
            raise HTTPException(status_code=404, detail="Stol topilmadi")
        return (await table_responses_with_accounts(db, [table]))[0]

    async def update_table(self, table_id: int, payload: TableUpdate, current_user: User=None):
        db = self.db
        await lock_rows(db, Table, [table_id])
        result = await db.execute(select(Table).where(Table.id == table_id))
        table = result.scalar_one_or_none()
        if not table:
            raise HTTPException(status_code=404, detail="Stol topilmadi")

        data = payload.model_dump(exclude_unset=True)
        if any(data.get(field, True) is None for field in ('number', 'capacity', 'is_active', 'status')):
            raise HTTPException(422, "Stol raqami, sig'imi va holati bo'sh bo'lishi mumkin emas")
        if await open_orders_count(db, table.id):
            if data.get('is_active') is False or ('status' in data and data['status'] != TableStatus.OCCUPIED):
                raise HTTPException(409, "Ochiq hisob bor stolni yashirish yoki bo'shatish mumkin emas")
        if data.get('is_active') is False and (table.deposit_amount or 0) > 0:
            raise HTTPException(409, "Avansi bor stolni yashirish mumkin emas")
        if "room" in data:
            data["room"] = norm_zone(data["room"])

        # Raqam yoki zona o'zgarsa — yangi joyda bo'sh ekanini tekshiramiz
        if "number" in data or "room" in data:
            await ensure_table_number_free(
                db,
                table.restaurant_id,
                data.get("number", table.number),
                data.get("room", table.room),
                exclude_id=table.id,
            )

        if 'deposit_amount' in data:
            await set_deposit(db, table, current_user, data.pop('deposit_amount'))
        for field, value in data.items():
            setattr(table, field, value)

        await db.flush()
        await db.refresh(table)
        return (await table_responses_with_accounts(db, [table]))[0]

    async def reserve_table(self, table_id: int, payload: TableReserveRequest, current_user: User=None):
        """Stolni bron qilish va mijoz ma'lumotlari hamda zakalat summasini saqlash"""
        db = self.db
        await lock_rows(db, Table, [table_id])
        result = await db.execute(select(Table).where(Table.id == table_id))
        table = result.scalar_one_or_none()
        if not table:
            raise HTTPException(status_code=404, detail="Stol topilmadi")

        if await open_orders_count(db, table.id):
            raise HTTPException(409, "Ochiq hisob bor stolni bron qilib bo'lmaydi")
        await set_deposit(db, table, current_user, float(payload.deposit_amount or 0))
        table.status = TableStatus.RESERVED
        c_name = payload.reserved_by_name or payload.name
        table.reserved_by_name = c_name.strip() if c_name else None
        c_phone = payload.reserved_by_phone or payload.phone
        table.reserved_by_phone = c_phone.strip() if c_phone else None
        c_time = payload.reserved_time or payload.time
        table.reserved_time = c_time.strip() if c_time else None
        table.reserved_guests = payload.reserved_guests if payload.reserved_guests is not None else payload.guests
        c_note = payload.reservation_note or payload.note
        table.reservation_note = c_note.strip() if c_note else None

        await db.flush()
        await db.commit()

        await manager.broadcast_to_restaurant(
            table.restaurant_id,
            {
                "type": "table_status_updated",
                "table_id": table.id,
                "table_number": table.number,
                "status": TableStatus.RESERVED.value,
                "new_status": TableStatus.RESERVED.value,
                "reserved_time": table.reserved_time,
                "deposit_amount": table.deposit_amount,
                "reserved_by_name": table.reserved_by_name,
                "reserved_by_phone": table.reserved_by_phone,
            },
        )
        return (await table_responses_with_accounts(db, [table]))[0]

    async def update_table_status(
        self,
        table_id: int,
        table_status: Optional[str] = None,
        payload: Optional[Dict[str, Any]] = None,
        force: bool = False,
        current_user: User = None,
    ):
        """Ofitsiant yoki Admin stol holatini (available, occupied, reserved) o'zgartiradi"""
        db = self.db
        await lock_rows(db, Table, [table_id])
        result = await db.execute(select(Table).where(Table.id == table_id))
        table = result.scalar_one_or_none()
        if not table:
            raise HTTPException(status_code=404, detail="Stol topilmadi")

        raw_status = None
        if payload and isinstance(payload, dict):
            raw_status = payload.get("status") or payload.get("table_status")
        if not raw_status and table_status:
            raw_status = table_status

        if not raw_status or not str(raw_status).strip():
            raise HTTPException(status_code=400, detail="Stol statusi ko'rsatilmadi")

        status_str = str(raw_status).lower().strip()
        try:
            new_enum_status = TableStatus(status_str)
        except ValueError:
            valid_statuses = [s.value for s in TableStatus]
            raise HTTPException(
                status_code=400,
                detail=f"Noto'g'ri status: '{raw_status}'. Ruxsat etilgan statuslar: {valid_statuses}",
            )

        if new_enum_status == TableStatus.AVAILABLE:
            open_count = await open_orders_count(db, table.id)
            if open_count > 0:
                user_role_str = current_user.role.value if hasattr(current_user.role, "value") else str(current_user.role)
                if force and user_role_str in ("admin", "developer"):
                    open_orders = await get_open_orders(db, table.id)
                    await log_audit_event(
                        db=db,
                        restaurant_id=table.restaurant_id,
                        action="table_force_cleared",
                        user=current_user,
                        entity_type="table",
                        entity_id=table.id,
                        details={
                            "table_number": table.number,
                            "source": "update_table_status",
                            "order_numbers": [o.order_number for o in open_orders],
                            "open_orders_count": open_count,
                        },
                    )
                else:
                    raise HTTPException(status_code=409, detail="Stolda ochiq hisob bor")

        old_status = table.status.value if hasattr(table.status, "value") else str(table.status)
        table.status = new_enum_status

        if new_enum_status == TableStatus.AVAILABLE:
            if table.deposit_amount:
                raise HTTPException(409, "Avansni hisobga o'tkazing yoki bron oynasida qaytaring")
            table.reserved_by_name = None
            table.reserved_by_phone = None
            table.reserved_time = None
            table.reserved_guests = None
            table.deposit_amount = 0.0
            table.reservation_note = None
            table.current_pin = None
            table.is_unlocked = False

        await db.flush()
        await db.commit()

        # Real-time WebSocket orqali xabar tarqatish
        await manager.broadcast_to_restaurant(
            table.restaurant_id,
            {
                "type": "table_status_updated",
                "table_id": table.id,
                "table_number": table.number,
                "old_status": old_status,
                "status": new_enum_status.value,
                "new_status": new_enum_status.value,
            },
        )

        return (await table_responses_with_accounts(db, [table]))[0]

    async def clear_table(self, table_id: int, force: bool=False, current_user: User=None):
        """Mijoz ketganidan keyin stolni bo'sh deb belgilash"""
        db = self.db
        await lock_rows(db, Table, [table_id])
        result = await db.execute(select(Table).where(Table.id == table_id))
        table = result.scalar_one_or_none()
        if not table:
            raise HTTPException(status_code=404, detail="Stol topilmadi")

        open_count = await open_orders_count(db, table.id)
        if open_count > 0:
            user_role_str = current_user.role.value if hasattr(current_user.role, "value") else str(current_user.role)
            if force and user_role_str in ("admin", "developer"):
                open_orders = await get_open_orders(db, table.id)
                await log_audit_event(
                    db=db,
                    restaurant_id=table.restaurant_id,
                    action="table_force_cleared",
                    user=current_user,
                    entity_type="table",
                    entity_id=table.id,
                    details={
                        "table_number": table.number,
                        "source": "clear_table",
                        "order_numbers": [o.order_number for o in open_orders],
                        "open_orders_count": open_count,
                    },
                )
            else:
                raise HTTPException(status_code=409, detail="Stolda ochiq hisob bor")

        if table.deposit_amount:
            raise HTTPException(409, "Avans bor: avval uni hisobga o'tkazing yoki bron oynasida qaytaring")
        table.status = TableStatus.AVAILABLE
        table.is_unlocked = False
        table.current_pin = None
        table.reserved_by_name = None
        table.reserved_by_phone = None
        table.reserved_time = None
        table.reserved_guests = None
        table.deposit_amount = 0.0
        table.reservation_note = None
        await db.flush()
        await db.commit()

        await manager.broadcast_to_restaurant(
            table.restaurant_id,
            {
                "type": "table_cleared",
                "table_id": table.id,
                "table_number": table.number,
                "status": TableStatus.AVAILABLE.value,
                "new_status": TableStatus.AVAILABLE.value,
            },
        )

        return (await table_responses_with_accounts(db, [table]))[0]

    async def delete_table(self, table_id: int, current_user: User=None):
        db = self.db
        result = await db.execute(select(Table).where(Table.id == table_id))
        table = result.scalar_one_or_none()
        if not table:
            raise HTTPException(status_code=404, detail="Stol topilmadi")

        # MUHIM: buyurtmalar -- moliyaviy yozuvlar, ular O'CHIRILMASLIGI kerak.
        # Ilgari stolni o'chirishga urinilganda SQLAlchemy bog'liq buyurtmalarning
        # table_id sini NULL qilishga harakat qilardi va server 500 qaytarardi:
        #   IntegrityError: NOT NULL constraint failed: orders.table_id
        # Endi bunday stolni o'chirmaymiz, faqat NOFAOL qilishni taklif qilamiz.
        cnt_res = await db.execute(
            select(func.count(Order.id)).where(Order.table_id == table.id)
        )
        orders_count = cnt_res.scalar() or 0
        if orders_count > 0:
            raise HTTPException(
                status_code=400,
                detail=(
                    f"Stol #{table.number} ni o'chirib bo'lmaydi: unga bog'liq "
                    f"{orders_count} ta buyurtma bor va ular cheklar arxivi uchun "
                    f"saqlanishi kerak. Stolni ro'yxatdan yashirish uchun uni "
                    f"NOFAOL qiling (is_active = false)."
                ),
            )

        await db.delete(table)
