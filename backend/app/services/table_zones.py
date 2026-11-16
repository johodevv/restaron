"""Request-scoped tables operations. HTTP dependencies are resolved by the router."""
from fastapi import HTTPException
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func
from app.models.table import Table, TableZone
from app.models.user import User
from app.services.tables_support import (
    _zone_rows,
)
from app.schemas.table import (
    TableZoneCreate,
    TableZoneResponse,
    TableZoneUpdate,
)


class TableZoneService:
    def __init__(self, db: AsyncSession):
        self.db = db

    async def list_zones(self, restaurant_id: int=1):
        """Zonalar ro'yxati.

        Eski stollarda zona nomi faqat matn sifatida saqlangan edi. Shuning
        uchun bu yerda ular bir marta ro'yxatga ham qo'shiladi — shunda admin
        ularni panelda ko'radi va boshqara oladi. Amal takrorlansa ham yangi
        yozuv yaratmaydi.
        """
        db = self.db
        existing_res = await db.execute(
            select(TableZone.name).where(TableZone.restaurant_id == restaurant_id)
        )
        existing = {(n or "").strip().lower() for n in existing_res.scalars().all()}

        rooms_res = await db.execute(
            select(Table.room).where(Table.restaurant_id == restaurant_id).distinct()
        )
        added = False
        for room in rooms_res.scalars().all():
            name = (room or "").strip()
            if not name or name.lower() in existing:
                continue
            db.add(TableZone(restaurant_id=restaurant_id, name=name, sort_order=0))
            existing.add(name.lower())
            added = True
        if added:
            await db.flush()

        return await _zone_rows(db, restaurant_id)

    async def create_zone(self, payload: TableZoneCreate, current_user: User=None):
        db = self.db
        name = (payload.name or "").strip()
        if not name:
            raise HTTPException(status_code=400, detail="Zona nomi bo'sh bo'lishi mumkin emas")
        if len(name) > 100:
            raise HTTPException(status_code=400, detail="Zona nomi juda uzun (100 belgidan ko'p)")

        dup_res = await db.execute(
            select(TableZone).where(
                TableZone.restaurant_id == payload.restaurant_id,
                func.lower(TableZone.name) == name.lower(),
            )
        )
        if dup_res.scalar_one_or_none():
            raise HTTPException(status_code=400, detail=f"\"{name}\" nomli zona allaqachon mavjud")

        max_res = await db.execute(
            select(func.max(TableZone.sort_order)).where(TableZone.restaurant_id == payload.restaurant_id)
        )
        next_order = (max_res.scalar() or 0) + 1

        zone = TableZone(restaurant_id=payload.restaurant_id, name=name, sort_order=next_order)
        db.add(zone)
        await db.flush()
        return TableZoneResponse(
            id=zone.id, restaurant_id=zone.restaurant_id, name=zone.name,
            sort_order=zone.sort_order or 0, tables_count=0,
        )

    async def update_zone(self, zone_id: int, payload: TableZoneUpdate, current_user: User=None):
        db = self.db
        res = await db.execute(select(TableZone).where(TableZone.id == zone_id))
        zone = res.scalar_one_or_none()
        if not zone:
            raise HTTPException(status_code=404, detail="Zona topilmadi")

        if payload.name is not None:
            new_name = payload.name.strip()
            if not new_name:
                raise HTTPException(status_code=400, detail="Zona nomi bo'sh bo'lishi mumkin emas")
            dup_res = await db.execute(
                select(TableZone).where(
                    TableZone.restaurant_id == zone.restaurant_id,
                    func.lower(TableZone.name) == new_name.lower(),
                    TableZone.id != zone.id,
                )
            )
            if dup_res.scalar_one_or_none():
                raise HTTPException(status_code=400, detail=f"\"{new_name}\" nomli zona allaqachon mavjud")

            old_name = zone.name
            zone.name = new_name
            # Shu zonadagi stollarning nomi ham yangilanadi, aks holda
            # ular zonasiz qolib ketadi.
            if old_name and old_name != new_name:
                t_res = await db.execute(
                    select(Table).where(
                        Table.restaurant_id == zone.restaurant_id,
                        Table.room == old_name,
                    )
                )
                for t in t_res.scalars().all():
                    t.room = new_name

        if payload.sort_order is not None:
            zone.sort_order = payload.sort_order

        await db.flush()
        rows = await _zone_rows(db, zone.restaurant_id)
        for r in rows:
            if r.id == zone.id:
                return r
        return TableZoneResponse(
            id=zone.id, restaurant_id=zone.restaurant_id, name=zone.name,
            sort_order=zone.sort_order or 0, tables_count=0,
        )

    async def delete_zone(self, zone_id: int, current_user: User=None):
        db = self.db
        res = await db.execute(select(TableZone).where(TableZone.id == zone_id))
        zone = res.scalar_one_or_none()
        if not zone:
            raise HTTPException(status_code=404, detail="Zona topilmadi")

        cnt_res = await db.execute(
            select(func.count(Table.id)).where(
                Table.restaurant_id == zone.restaurant_id,
                Table.room == zone.name,
            )
        )
        used = cnt_res.scalar() or 0
        if used > 0:
            raise HTTPException(
                status_code=400,
                detail=f"\"{zone.name}\" zonasini o'chirib bo'lmaydi: unda {used} ta stol bor. "
                       f"Avval stollarni boshqa zonaga ko'chiring yoki o'chiring.",
            )

        await db.delete(zone)
        await db.flush()
        return None
