from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from app.core.database import get_db
from app.core.security import require_role
from app.models.user import User
from app.models.inventory import InventoryDocument, InventoryCheckoutIssue
from app.models.restaurant import RestaurantSettings
from app.models.menu import MenuItem, Category
from app.schemas.inventory import ItemCreate, DocumentCreate, RecipeCreate, CheckoutPolicyUpdate
from app.services.inventory import InventoryService
from app.services.report_catalog import scope

router=APIRouter(prefix='/inventory',tags=['Ombor'])


async def checkout_settings(db, rid):
    return await db.scalar(select(RestaurantSettings).where(RestaurantSettings.restaurant_id == rid))


@router.get('/status')
async def inventory_status(restaurant_id: int | None = Query(None, gt=0),
    db: AsyncSession = Depends(get_db, scope='function'),
    user: User = Depends(require_role('admin','developer'))):
    settings = await checkout_settings(db, scope(user, restaurant_id or user.restaurant_id))
    return {'checkout_policy': settings.inventory_checkout_policy if settings else 'off'}


@router.patch('/status')
async def set_inventory_status(payload: CheckoutPolicyUpdate, restaurant_id: int = Query(gt=0),
    db: AsyncSession = Depends(get_db, scope='function'),
    user: User = Depends(require_role('admin','developer'))):
    rid = scope(user, restaurant_id)
    await InventoryService(db).lock_restaurant(rid)
    settings = await checkout_settings(db, rid)
    if settings is None:
        settings = RestaurantSettings(restaurant_id=rid)
        db.add(settings)
    settings.inventory_checkout_policy = payload.checkout_policy
    return {'checkout_policy': settings.inventory_checkout_policy}


@router.get('/checkout-issues')
async def checkout_issues(restaurant_id: int = Query(gt=0), before_id: int | None = Query(None, gt=0),
    db: AsyncSession = Depends(get_db, scope='function'),
    user: User = Depends(require_role('admin','developer'))):
    query = select(InventoryCheckoutIssue).where(InventoryCheckoutIssue.restaurant_id == scope(user, restaurant_id))
    if before_id is not None:
        query = query.where(InventoryCheckoutIssue.id < before_id)
    records = (await db.scalars(query.order_by(InventoryCheckoutIssue.id.desc()).limit(51))).all()
    return {'issues': [{'id': r.id, 'order_number': r.order_number, 'reason': r.reason,
                        'created_at': r.created_at} for r in records[:50]],
            'next_before_id': records[49].id if len(records) > 50 else None}


@router.get('/items')
async def items(restaurant_id:int,db:AsyncSession=Depends(get_db,scope='function'),user:User=Depends(require_role('admin','developer'))):
    return await InventoryService(db).items(restaurant_id,user)


@router.post('/items',status_code=201)
async def create_item(payload:ItemCreate,db:AsyncSession=Depends(get_db,scope='function'),user:User=Depends(require_role('admin','developer'))):
    return await InventoryService(db).create_item(payload,user)


@router.get('/documents')
async def documents(restaurant_id:int,offset:int=Query(0,ge=0),limit:int=Query(50,ge=1,le=100),
    db:AsyncSession=Depends(get_db,scope='function'),user:User=Depends(require_role('admin','developer'))):
    records=await db.scalars(select(InventoryDocument).where(InventoryDocument.restaurant_id==scope(user,restaurant_id)).order_by(InventoryDocument.id.desc()).offset(offset).limit(limit))
    service=InventoryService(db)
    return [await service.document_json(r) for r in records]


@router.post('/documents',status_code=201)
async def create_document(payload:DocumentCreate,db:AsyncSession=Depends(get_db,scope='function'),user:User=Depends(require_role('admin','developer'))):
    return await InventoryService(db).document(payload,user)


@router.get('/recipes')
async def recipes(restaurant_id:int,db:AsyncSession=Depends(get_db,scope='function'),user:User=Depends(require_role('admin','developer'))):
    return await InventoryService(db).recipes(restaurant_id,user)


@router.post('/recipes',status_code=201)
async def create_recipe(payload:RecipeCreate,db:AsyncSession=Depends(get_db,scope='function'),user:User=Depends(require_role('admin','developer'))):
    return await InventoryService(db).create_recipe(payload,user)


@router.get('/menu-items')
async def menu_items(restaurant_id:int,db:AsyncSession=Depends(get_db,scope='function'),user:User=Depends(require_role('admin','developer'))):
    records=await db.scalars(select(MenuItem).join(Category).where(Category.restaurant_id==scope(user,restaurant_id),MenuItem.is_deleted==False).order_by(MenuItem.name).limit(5000))
    return [{'id':r.id,'name':r.name,'unit':r.unit if r.is_weighted else 'dona'} for r in records]
