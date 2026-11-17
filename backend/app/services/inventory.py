import hashlib
import json
from decimal import Decimal, ROUND_HALF_UP
from fastapi import HTTPException
from sqlalchemy import select, func
from app.models.inventory import InventoryItem, InventoryDocument, InventoryMovement, RecipeVersion, InventoryCheckoutIssue
from app.models.menu import MenuItem, Category
from app.models.restaurant import Restaurant
from app.core.money import decimal
from app.core.transactions import lock_rows
from app.services.report_catalog import scope

PRECISION=Decimal('.000001')
UNITS={'kg':('kg',Decimal(1)),'g':('kg',Decimal('.001')),
    'l':('l',Decimal(1)),'ml':('l',Decimal('.001')),'dona':('dona',Decimal(1))}


def quant(value):
    raw=decimal(value)
    if abs(raw)>=Decimal('1000000000000000000'):
        raise HTTPException(400,'Ombor miqdori yoki qiymati chegaradan katta')
    return raw.quantize(PRECISION,rounding=ROUND_HALF_UP)


def converted(quantity,unit,base,allow_zero=False):
    if UNITS[unit][0]!=base:
        raise HTTPException(400,'O‘lchov birliklari mos emas')
    result=quant(decimal(quantity)*UNITS[unit][1])
    if result<0 or (result==0 and not allow_zero):
        raise HTTPException(400,'Miqdor ombor aniqligidan kichik')
    return result


class InventoryStockConflict(HTTPException):
    def __init__(self, detail):
        super().__init__(status_code=409, detail=detail)


async def apply_checkout_inventory(db, order, user, policy):
    inventory = InventoryService(db)
    if policy == 'block':
        await inventory.consume_checkout(order, user)
        return
    if policy != 'warn':
        raise ValueError('Expected an enabled inventory checkout policy')
    try:
        # If one ingredient cannot be deducted, undo the whole stock document
        # and all of its movements. Keep payment and the warning in one commit.
        async with db.begin_nested():
            await inventory.consume_checkout(order, user)
    except InventoryStockConflict as exc:
        db.add(InventoryCheckoutIssue(restaurant_id=order.restaurant_id, order_id=order.id,
                                      order_number=order.order_number, reason=exc.detail))


class InventoryService:
    def __init__(self,db):
        self.db=db

    async def lock_restaurant(self,rid):
        await lock_rows(self.db,Restaurant,[rid])
        if await self.db.scalar(select(Restaurant.id).where(Restaurant.id==rid)) is None:
            raise HTTPException(404,'Restoran topilmadi')

    @staticmethod
    def item_json(item):
        quantity=decimal(item.quantity)
        return {'id':item.id,'name':item.name,'unit':item.unit,'quantity':str(quant(quantity)),
            'stock_value':str(quant(item.stock_value)),
            'average_cost':str(quant(decimal(item.stock_value)/quantity)) if quantity else None,
            'opening_recorded':bool(item.opening_recorded)}

    async def create_item(self,payload,user):
        rid=scope(user,payload.restaurant_id)
        await self.lock_restaurant(rid)
        name=payload.name.strip()
        if not name:
            raise HTTPException(400,'Mahsulot nomini kiriting')
        existing=await self.db.scalar(select(InventoryItem.id).where(InventoryItem.restaurant_id==rid,InventoryItem.name==name))
        if existing:
            raise HTTPException(409,'Bu nomli ombor mahsuloti mavjud')
        item=InventoryItem(restaurant_id=rid,name=name,unit=payload.unit)
        self.db.add(item)
        await self.db.flush()
        return self.item_json(item)

    async def items(self,rid,user):
        rows=await self.db.scalars(select(InventoryItem).where(InventoryItem.restaurant_id==scope(user,rid)).order_by(InventoryItem.name).limit(5001))
        items=rows.all()
        if len(items)>5000:
            raise HTTPException(413,'Ombor katalogi juda katta')
        return [self.item_json(i) for i in items]

    async def item(self,iid,rid):
        item=await self.db.scalar(select(InventoryItem).where(InventoryItem.id==iid,InventoryItem.restaurant_id==rid).execution_options(populate_existing=True))
        if item is None:
            raise HTTPException(404,'Ombor mahsuloti topilmadi')
        return item

    async def document(self,payload,user):
        rid=scope(user,payload.restaurant_id)
        if payload.event_key.strip().startswith('checkout:'):
            raise HTTPException(400,'Bu amal kaliti avtomatik hisob sarfi uchun ajratilgan')
        if not payload.note.strip():
            raise HTTPException(400,'Hujjat uchun sabab yoki izoh kiriting')
        await self.lock_restaurant(rid)
        request_hash=hashlib.sha256(json.dumps(payload.model_dump(mode='json'),sort_keys=True).encode()).hexdigest()
        replay=await self.db.scalar(select(InventoryDocument).where(InventoryDocument.restaurant_id==rid,InventoryDocument.event_key==payload.event_key))
        if replay:
            if replay.request_hash!=request_hash:
                raise HTTPException(409,'Amal kaliti boshqa hujjat uchun ishlatilgan')
            return await self.document_json(replay)
        kind=payload.kind
        if kind=='reversal':
            if not payload.reverses_id or payload.lines:
                raise HTTPException(400,'Qaytarishda asl hujjat beriladi, satrlar berilmaydi')
            original=await self.db.scalar(select(InventoryDocument).where(InventoryDocument.id==payload.reverses_id,InventoryDocument.restaurant_id==rid))
            if original is None:
                raise HTTPException(404,'Asl hujjat topilmadi')
            if original.kind=='reversal':
                raise HTTPException(409,'Qaytarish hujjati yana qaytarilmaydi')
            if await self.db.scalar(select(InventoryDocument.id).where(InventoryDocument.reverses_id==original.id)):
                raise HTTPException(409,'Bu hujjat allaqachon qaytarilgan')
            movements=(await self.db.scalars(select(InventoryMovement).where(InventoryMovement.document_id==original.id))).all()
            prepared=[(await self.item(m.item_id,rid),-decimal(m.quantity),-decimal(m.value),m.recipe_version_id) for m in movements]
        else:
            if not payload.lines or payload.reverses_id:
                raise HTTPException(400,'Hujjat satrlari kerak; reverses_id faqat qaytarishda')
            if len({line.item_id for line in payload.lines})!=len(payload.lines):
                raise HTTPException(400,'Mahsulot hujjatda bir marta berilsin')
            prepared=[]
            for line in payload.lines:
                item=await self.item(line.item_id,rid)
                qty=converted(line.quantity,line.unit,item.unit,allow_zero=kind in ('opening','count'))
                if kind=='opening' and item.opening_recorded:
                    raise HTTPException(409,'Boshlang‘ich qoldiq allaqachon kiritilgan')
                if kind!='opening' and not item.opening_recorded:
                    raise HTTPException(409,'Avval boshlang‘ich qoldiqni kiriting (nol qoldiq ham qayd qilinsin)')
                if kind in ('opening','receipt'):
                    if line.unit_cost is None:
                        raise HTTPException(400,'Xarid narxi kiritilishi kerak')
                    value=quant(decimal(line.quantity)*decimal(line.unit_cost))
                    if qty and abs(value/qty)>=Decimal('1000000000000000000'):
                        raise HTTPException(400,'Asosiy birlik xarid narxi chegaradan katta')
                else:
                    if line.unit_cost is not None:
                        raise HTTPException(400,'Sarf/sanashda narx o‘rtacha tannarxdan olinadi')
                    if kind=='count':
                        qty=qty-decimal(item.quantity)
                    else:
                        qty=-qty
                    if not item.quantity and qty>0:
                        raise HTTPException(409,'Nol qoldiqdan ortiqcha sanash uchun xarid narxi bilan kirim kiriting')
                    value=quant(qty*(decimal(item.stock_value)/decimal(item.quantity) if item.quantity else 0))
                prepared.append((item,qty,value,None))
        record=InventoryDocument(restaurant_id=rid,event_key=payload.event_key,request_hash=request_hash,kind=kind,
            user_id=user.id,user_name=user.full_name or user.username,note=payload.note.strip(),
            supplier=payload.supplier,reverses_id=payload.reverses_id)
        self.db.add(record)
        await self.db.flush()
        for item,qty,value,recipe_id in prepared:
            await self.move(record,item,qty,value,recipe_id)
            if kind=='opening':
                item.opening_recorded=1
        await self.db.flush()
        return await self.document_json(record)

    async def move(self,record,item,qty,value,recipe_id=None):
        next_qty=quant(decimal(item.quantity)+qty)
        next_value=quant(decimal(item.stock_value)+value)
        if next_qty==0:
            if abs(next_value)>PRECISION:
                raise InventoryStockConflict('Nol qoldiqda qiymat qolmoqda. Avval bog‘liq sarflarni qaytaring yoki sanash hujjati bilan tuzating.')
            value=-decimal(item.stock_value)
            next_value=Decimal(0)
        if next_qty<0 or next_value<0:
            raise InventoryStockConflict(f'{item.name}: qoldiq yoki qiymat yetarli emas')
        item.quantity=next_qty
        item.stock_value=next_value
        self.db.add(InventoryMovement(document_id=record.id,item_id=item.id,item_name=item.name,unit=item.unit,
            quantity=quant(qty),value=quant(value),recipe_version_id=recipe_id))

    async def document_json(self,record):
        lines=await self.db.scalars(select(InventoryMovement).where(InventoryMovement.document_id==record.id).order_by(InventoryMovement.id))
        return {'id':record.id,'kind':record.kind,'created_at':record.created_at,'note':record.note,
            'supplier':record.supplier,'user_name':record.user_name,'reverses_id':record.reverses_id,'order_id':record.order_id,
            'lines':[{'item_id':m.item_id,'name':m.item_name,'quantity':str(quant(m.quantity)),
                'unit':m.unit,'value':str(quant(m.value)),'recipe_version_id':m.recipe_version_id} for m in lines]}

    async def recipes(self,rid,user):
        recipes=await self.db.scalars(select(RecipeVersion).where(RecipeVersion.restaurant_id==scope(user,rid)).order_by(RecipeVersion.id.desc()).limit(1000))
        return [self.recipe_json(r) for r in recipes]

    @staticmethod
    def recipe_json(r):
        return {'id':r.id,'menu_item_id':r.menu_item_id,'name':r.menu_name,'output_unit':r.output_unit,
            'yield_quantity':str(quant(r.yield_quantity)),'lines':r.lines_json,'created_at':r.created_at}

    async def create_recipe(self,payload,user):
        rid=scope(user,payload.restaurant_id)
        await self.lock_restaurant(rid)
        menu=await self.db.scalar(select(MenuItem).join(Category).where(MenuItem.id==payload.menu_item_id,Category.restaurant_id==rid))
        if menu is None:
            raise HTTPException(404,'Taom topilmadi')
        if len({line.item_id for line in payload.lines})!=len(payload.lines):
            raise HTTPException(400,'Ingredient retseptda bir marta berilsin')
        lines=[]
        for line in payload.lines:
            item=await self.item(line.item_id,rid)
            lines.append({'item_id':item.id,'name':item.name,'unit':item.unit,
                'quantity':str(converted(line.quantity,line.unit,item.unit))})
        record=RecipeVersion(restaurant_id=rid,menu_item_id=menu.id,menu_name=menu.name,
            output_unit=menu.unit if menu.is_weighted else 'dona',yield_quantity=payload.yield_quantity,lines_json=lines)
        self.db.add(record)
        await self.db.flush()
        return self.recipe_json(record)

    async def consume_checkout(self,order,user):
        """Apply the latest recipes to the order in the caller's transaction."""
        rid=order.restaurant_id
        await self.lock_restaurant(rid)
        key=f'checkout:{order.id}'
        existing=await self.db.scalar(select(InventoryDocument).where(InventoryDocument.restaurant_id==rid,InventoryDocument.event_key==key))
        if existing:
            if existing.kind!='consumption' or existing.order_id!=order.id:
                raise HTTPException(409,'Hisob sarfi kaliti boshqa hujjatga tegishli')
            return await self.document_json(existing)
        menu_ids = {line.menu_item_id for line in order.items if line.menu_item_id is not None}
        version_ids = select(func.max(RecipeVersion.id)).where(
            RecipeVersion.restaurant_id == rid, RecipeVersion.menu_item_id.in_(menu_ids)
        ).group_by(RecipeVersion.menu_item_id)
        versions = (await self.db.scalars(select(RecipeVersion).where(RecipeVersion.id.in_(version_ids)))).all()
        latest = {version.menu_item_id: version for version in versions}
        item_ids = {line['item_id'] for version in versions for line in version.lines_json}
        items = (await self.db.scalars(select(InventoryItem).where(
            InventoryItem.restaurant_id == rid, InventoryItem.id.in_(item_ids)))).all() if item_ids else []
        stock = {item.id: item for item in items}
        prepared=[]
        missing=[]
        for order_item in order.items:
            recipe=latest.get(order_item.menu_item_id)
            if recipe is None:
                missing.append(order_item.menu_item_id)
                continue
            output=decimal(order_item.quantity)
            if recipe.output_unit!='dona':
                if order_item.weight is None:
                    raise InventoryStockConflict('Retsept sarfi uchun aniq taom og‘irligi kerak')
                output*=decimal(order_item.weight)
            size = decimal(recipe.yield_quantity)
            if size <= 0:
                raise InventoryStockConflict(f'{recipe.menu_name}: retsept chiqish miqdori noto‘g‘ri')
            for line in recipe.lines_json:
                item = stock.get(line['item_id'])
                if item is None:
                    raise InventoryStockConflict(f'{recipe.menu_name}: retseptdagi mahsulot topilmadi')
                if not item.opening_recorded:
                    raise InventoryStockConflict(f'{item.name}: boshlang‘ich qoldiq kiritilmagan')
                try:
                    qty=quant(decimal(line['quantity'])*output/size)
                except HTTPException as exc:
                    raise InventoryStockConflict(f'{item.name}: {exc.detail}') from exc
                if qty <= 0:
                    raise InventoryStockConflict(f'{item.name}: hisoblangan sarf ombor aniqligidan kichik')
                prepared.append((item,qty,recipe.id))
        if not prepared:
            return {'recorded':False,'missing_recipes':missing}
        record=InventoryDocument(restaurant_id=rid,event_key=key,request_hash=key,kind='consumption',
            user_id=user.id,user_name=user.full_name or user.username,note=json.dumps({'missing_recipes':missing}),order_id=order.id)
        self.db.add(record)
        await self.db.flush()
        for item,qty,recipe_id in prepared:
            if decimal(item.quantity) < qty:
                raise InventoryStockConflict(f'{item.name}: qoldiq yetarli emas')
            value=quant(qty*decimal(item.stock_value)/decimal(item.quantity))
            await self.move(record,item,-qty,-value,recipe_id)
        await self.db.flush()
        return await self.document_json(record)
