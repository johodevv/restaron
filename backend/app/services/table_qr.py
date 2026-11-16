"""Request-scoped tables operations. HTTP dependencies are resolved by the router."""
import uuid
import random
import qrcode
from io import BytesIO
from fastapi import HTTPException
from fastapi.responses import StreamingResponse
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from app.core.config import settings
from app.models.table import Table, TableStatus
from app.models.user import User
from app.models.restaurant import RestaurantSettings
from app.schemas.table import TablePublic
from app.websockets.manager import manager
from app.services.tables_support import (
    generate_qr_image,
    get_qr_base_url,
    table_responses_with_accounts,
)


class TableQrService:
    def __init__(self, db: AsyncSession):
        self.db = db

    async def qr_image(self, qr_token: str, base_url: str=...):
        db = self.db
        from urllib.parse import urlparse
        parsed = urlparse(base_url)
        if parsed.scheme not in ('http', 'https') or not parsed.netloc:
            raise HTTPException(422, 'QR uchun http yoki https manzil kiriting')
        table = await db.scalar(select(Table).where(Table.qr_token == qr_token, Table.is_active == True))
        if not table:
            raise HTTPException(404, 'Stol topilmadi')
        output = BytesIO()
        qrcode.make(f'{base_url.rstrip("/")}/?table={qr_token}').save(output, format='PNG')
        output.seek(0)
        return StreamingResponse(output, media_type='image/png', headers={'Cache-Control': 'private, max-age=300'})

    async def scan_qr(self, qr_token: str):
        db = self.db
        result = await db.execute(
            select(Table).where(Table.qr_token == qr_token, Table.is_active == True)
        )
        table = result.scalar_one_or_none()

        if not table:
            raise HTTPException(status_code=404, detail="QR kod yaroqsiz yoki stol faol emas")

        # Sozlamalarni tekshirish: direct_qr_access (ruxsatsiz to'g'ridan-to'g'ri kirish)
        from app.models.restaurant import RestaurantSettings
        set_res = await db.execute(select(RestaurantSettings).where(RestaurantSettings.restaurant_id == table.restaurant_id))
        settings = set_res.scalar_one_or_none()
        direct_access = getattr(settings, "direct_qr_access", True) if settings else True

        needs_broadcast = False
        if not table.is_unlocked or table.status == TableStatus.AVAILABLE or table.status == "available":
            table.status = TableStatus.OCCUPIED
            if direct_access:
                table.is_unlocked = True
            else:
                table.current_pin = f"{random.randint(1000, 9999)}"
                table.is_unlocked = False
            needs_broadcast = True

        await db.flush()
        await db.commit()

        if needs_broadcast:
            # Real-time WebSocket orqali Admin va Ofitsiantga xabar berish
            await manager.broadcast_to_roles(
                table.restaurant_id,
                ["admin", "waiter"],
                {
                    "type": "table_guest_arrived",
                    "table_id": table.id,
                    "table_number": table.number,
                    "room": table.room,
                    "pin": table.current_pin,
                    "message": f"🔔 Stol #{table.number} ga yangi mijoz keldi! Tasdiqlash kodi: {table.current_pin}",
                },
            )
            await manager.broadcast_to_roles(
                table.restaurant_id,
                ["admin", "waiter"],
                {
                    "type": "table_status_updated",
                    "table_id": table.id,
                    "table_number": table.number,
                    "status": TableStatus.OCCUPIED.value,
                    "new_status": TableStatus.OCCUPIED.value,
                    "message": f"Stol #{table.number} band qilindi",
                },
            )

        res = TablePublic.model_validate(table)
        # PIN mijozga qaytarilmaydi — faqat ofitsiant POS / WebSocket orqali ko'radi
        res.pin = None
        res.current_pin = None
        res.is_unlocked = bool(table.is_unlocked)
        return res

    async def regenerate_qr(self, table_id: int, current_user: User=None):
        """Stol uchun yangi QR kod generatsiya"""
        db = self.db
        result = await db.execute(select(Table).where(Table.id == table_id))
        table = result.scalar_one_or_none()
        if not table:
            raise HTTPException(status_code=404, detail="Stol topilmadi")

        qr_token = str(uuid.uuid4())
        qr_url = f"{get_qr_base_url()}/?table={qr_token}"
        qr_image_url = generate_qr_image(qr_url, qr_token)

        table.qr_token = qr_token
        table.qr_image_url = qr_image_url

        await db.flush()
        await db.refresh(table)
        return (await table_responses_with_accounts(db, [table]))[0]
