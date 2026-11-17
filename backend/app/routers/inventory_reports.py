from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from app.core.database import get_db
from app.core.security import require_role
from app.models.user import User
from app.models.inventory import InventoryDocument
from app.models.menu import MenuItem, Category
from app.schemas.inventory import ItemCreate, DocumentCreate, RecipeCreate
from app.services.inventory import InventoryService
from app.services.report_catalog import scope

router=APIRouter(prefix='/inventory',tags=['Ombor'])


@router.get('/status')
async def inventory_status(user:User=Depends(require_role('admin','developer'))):
    from app.services.order_payments import OrderPaymentService
    names=OrderPaymentService.checkout_order.__code__.co_names
    return {'checkout_consumption_connected':'consume_checkout' in names}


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
