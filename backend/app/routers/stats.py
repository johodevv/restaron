import os
import socket
from fastapi import APIRouter, Depends, Query, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func, and_, case
from datetime import datetime, timedelta, timezone
from typing import Optional, List, Dict, Any

from app.core.timeutil import (
    UZ_TZ,
    to_uz,
    uz_now,
    uz_day_bounds_utc,
    uz_range_bounds_utc,
    format_uz,
)

from app.core.database import get_db
from app.core.security import require_role
from app.models.order import Order, OrderItem, OrderStatus
from app.models.menu import MenuItem
from app.models.table import Table
from app.models.user import User, UserRole, StaffStatusFilter
from app.models.review import Review


from app.services.stats_support import (
    _cached_lan_info,
    _cached_lan_info_time,
    _report_date_bounds,
)
from app.services.network_info import NetworkInfoService
from app.services.reporting import ReportingService
from app.services.server_status import ServerStatusService

from app.services.report_catalog import ReportCatalogService, CATALOG
from app.schemas.reporting import SnapshotCreate, ShiftCashCount

router = APIRouter(prefix="/stats", tags=["📊 Statistika"])


import time


@router.get("/lan-info", summary="Server tarmog'i IP manzillari")
async def get_lan_info():
    """QR kodlar telefon orqali ochilishi uchun serverning lokal va internet manzillarini aniqlash"""
    return await NetworkInfoService().get_lan_info()


@router.get("/server-internet")
async def check_server_internet(
    current_user: User = Depends(require_role("admin", "developer")),
):
    return await NetworkInfoService().check_internet()


@router.get("/dashboard", summary="Admin Dashboard")
async def get_dashboard(
    restaurant_id: int,
    db: AsyncSession = Depends(get_db, scope="function"),
    current_user: User = Depends(require_role("admin", "developer")),
):
    """Asosiy statistika (kunlik)"""
    return await ReportingService(db).get_dashboard(restaurant_id=restaurant_id, current_user=current_user)


@router.get("/top-items", summary="Eng ko'p buyurtma qilingan taomlar")
async def get_top_items(
    restaurant_id: int,
    limit: int = Query(default=10, le=50),
    days: int = Query(default=30, description="Necha kunlik hisobot"),
    db: AsyncSession = Depends(get_db, scope="function"),
    current_user: User = Depends(require_role("admin", "developer")),
):
    """Qaysi taomdan ko'p sotilyapti"""
    return await ReportingService(db).get_top_items(
        restaurant_id=restaurant_id,
        limit=limit,
        days=days,
        current_user=current_user,
    )


@router.get("/revenue-chart", summary="Daromad grafigi")
async def get_revenue_chart(
    restaurant_id: int,
    days: int = Query(default=7, ge=1, le=366, description="Necha kunlik"),
    db: AsyncSession = Depends(get_db, scope="function"),
    current_user: User = Depends(require_role("admin", "developer")),
):
    """Har kunlik daromad (grafik uchun bitta SQL so'rov bilan)"""
    return await ReportingService(db).get_revenue_chart(restaurant_id=restaurant_id, days=days, current_user=current_user)


@router.get("/waiter-performance", summary="Ofitsiantlar ko'rsatkichi")
async def get_waiter_performance(
    restaurant_id: int,
    days: int = Query(default=30, ge=1, le=365),
    db: AsyncSession = Depends(get_db, scope="function"),
    current_user: User = Depends(require_role("admin", "developer")),
):
    """Har bir ofitsiantning ishlash statistikasi (tanlangan davr bo'yicha)"""
    return await ReportingService(db).get_waiter_performance(
        restaurant_id=restaurant_id,
        days=days,
        current_user=current_user,
    )


@router.get("/payments-report", summary="To'lovlar bo'yicha hisobot (Ali Poster uslubida)")
async def get_payments_report(
    restaurant_id: int,
    start_date: Optional[str] = Query(None, description="YYYY-MM-DD"),
    end_date: Optional[str] = Query(None, description="YYYY-MM-DD"),
    waiter_id: Optional[int] = Query(None),
    limit: int = Query(50, ge=1, le=200),
    before_id: Optional[int] = Query(None, gt=0),
    search: str = Query('', max_length=100),
    waiter_search: str = Query('', max_length=100),
    db: AsyncSession = Depends(get_db, scope="function"),
    current_user: User = Depends(require_role("admin", "cashier", "developer", "waiter")),
):
    return await ReportingService(db).get_payments_report(
        restaurant_id=restaurant_id,
        start_date=start_date,
        end_date=end_date,
        waiter_id=waiter_id,
        limit=limit,
        before_id=before_id,
        search=search,
        waiter_search=waiter_search,
        current_user=current_user,
    )


@router.get('/payments-export', summary='Tanlangan to‘lovlarning to‘liq CSV eksporti')
async def export_payments(
    restaurant_id: int,
    start_date: Optional[str] = Query(None), end_date: Optional[str] = Query(None),
    waiter_id: Optional[int] = Query(None), search: str = Query('', max_length=100),
    waiter_search: str = Query('', max_length=100),
    db: AsyncSession = Depends(get_db, scope="function"),
    current_user: User = Depends(require_role('admin', 'cashier', 'developer', 'waiter')),
):
    return await ReportingService(db).export_payments(
        restaurant_id=restaurant_id,
        start_date=start_date,
        end_date=end_date,
        waiter_id=waiter_id,
        search=search,
        waiter_search=waiter_search,
        current_user=current_user,
    )


@router.get("/waiter-kpi-detail", summary="Ofitsiantlar KPI va foiz daromadi batafsil")
async def get_waiter_kpi_detail(
    restaurant_id: int,
    start_date: Optional[str] = Query(None),
    end_date: Optional[str] = Query(None),
    staff_status: StaffStatusFilter = "active",
    from_at: Optional[str] = None,
    to_at: Optional[str] = None,
    db: AsyncSession = Depends(get_db, scope="function"),
    current_user: User = Depends(require_role("admin", "developer")),
):
    """Ofitsiantlarning aniq savdosi, xizmat haqi va daromadlari tahlili (bitta SQL query bilan)"""
    return await ReportingService(db).get_waiter_kpi_detail(
        restaurant_id=restaurant_id,
        start_date=start_date,
        end_date=end_date,
        staff_status=staff_status,
        from_at=from_at, to_at=to_at,
        current_user=current_user,
    )


@router.get("/server-health", summary="Server salomatligi va monitoringi")
async def get_server_health(
    current_user: User = Depends(require_role("developer", "admin")),
):
    return await ServerStatusService().get_server_health(current_user=current_user)


@router.get("/request-timings", summary="Bounded API timing diagnostics")
async def request_timings(current_user: User = Depends(require_role("developer"))):
    return await ServerStatusService().request_timings(current_user=current_user)


@router.get('/payments-period-report', summary='Sana-soat bo‘yicha to‘lov hisoboti')
async def payments_period_report(
    restaurant_id: int, preset: Optional[str] = None,
    from_at: Optional[str] = None, to_at: Optional[str] = None,
    waiter_id: Optional[int] = None, search: str = Query('', max_length=100),
    waiter_search: str = Query('', max_length=100),
    limit: int = Query(50, ge=1, le=200), before_id: Optional[int] = Query(None, gt=0),
    db: AsyncSession = Depends(get_db, scope="function"),
    current_user: User = Depends(require_role('admin', 'cashier', 'developer', 'waiter')),
):
    from app.services.reporting_periods import PeriodPaymentsService
    return await PeriodPaymentsService(db).read(restaurant_id, current_user, preset,
        from_at, to_at, waiter_id, search, waiter_search, limit, before_id)


@router.get('/payments-period-export', summary='Sana-soat filtri bilan CSV')
async def payments_period_export(
    restaurant_id: int, preset: Optional[str] = None,
    from_at: Optional[str] = None, to_at: Optional[str] = None,
    waiter_id: Optional[int] = None, search: str = Query('', max_length=100),
    waiter_search: str = Query('', max_length=100),
    db: AsyncSession = Depends(get_db, scope="function"),
    current_user: User = Depends(require_role('admin', 'cashier', 'developer', 'waiter')),
):
    from app.services.reporting_periods import PeriodPaymentsService
    return await PeriodPaymentsService(db).read(restaurant_id, current_user, preset,
        from_at, to_at, waiter_id, search, waiter_search, exporting=True)


@router.get('/report-catalog')
async def report_catalog(current_user: User = Depends(require_role('admin','cashier','developer'))):
    from app.services.report_final import TITLES
    return [{'type':key,'title':title,'titles':dict(zip(('uz','ru','en'),TITLES.get(key,(title,)*3)))} for key,title in CATALOG]


@router.get('/report-shifts')
async def report_shifts(restaurant_id: int, limit: int = Query(60,ge=1,le=500),
    db: AsyncSession = Depends(get_db,scope='function'),
    current_user: User = Depends(require_role('admin','cashier','developer'))):
    """«По сменам» picker: the open shift first, then the closed ones (number, opened/closed, cashier)."""
    from app.services.report_catalog import scope
    from app.services.report_shifts import shift_list
    return await shift_list(db,scope(current_user,restaurant_id),limit)


@router.get('/report-final')
async def report_final(restaurant_id: int, mode: str = 'shift', from_at: Optional[str] = None, to_at: Optional[str] = None,
    order_type: str = 'all', shift_number: Optional[int] = Query(None,ge=1), db: AsyncSession = Depends(get_db,scope='function'),
    current_user: User = Depends(require_role('admin','cashier','developer'))):
    """AliPos «Итоговый»: «По сменам» (mode=shift, the open one or `shift_number`) or «По фильтру» (mode=filter)."""
    from app.services.report_final import FinalReportService
    return await FinalReportService(db).build(restaurant_id,current_user,mode,from_at,to_at,order_type,shift_number)


@router.post('/report-final/print')
async def print_report_final(restaurant_id: int, mode: str = 'shift', from_at: Optional[str] = None, to_at: Optional[str] = None,
    order_type: str = 'all', shift_number: Optional[int] = Query(None,ge=1), db: AsyncSession = Depends(get_db,scope='function'),
    current_user: User = Depends(require_role('admin','cashier','developer'))):
    """«Печатать» the «Итоговый» report on the receipt printer."""
    from app.services import report_final as rf
    result=await rf.FinalReportService(db).build(restaurant_id,current_user,mode,from_at,to_at,order_type,shift_number)
    return await _print_report(db,current_user,restaurant_id,result,rf.final_report_text)


@router.get('/report-overview')
async def report_overview(restaurant_id: int, from_at: str, to_at: str,
    compare_from: Optional[str] = None, compare_to: Optional[str] = None,
    db: AsyncSession = Depends(get_db,scope='function'),
    current_user: User = Depends(require_role('admin','cashier','developer'))):
    return await ReportCatalogService(db).dashboard(restaurant_id,current_user,from_at,to_at,compare_from,compare_to)


@router.post('/shifts/{shift_id}/cash-count')
async def count_shift_cash(shift_id: int, payload: ShiftCashCount,
    db: AsyncSession = Depends(get_db,scope='function'),
    current_user: User = Depends(require_role('admin','cashier','developer'))):
    return await ReportCatalogService(db).count_shift(shift_id,payload,current_user)


def report_settings(category: Optional[List[str]] = Query(None), weekday: Optional[int] = Query(None),
    interval_hours: Optional[int] = Query(None), variation: Optional[str] = Query(None, max_length=10),
    abc_a: Optional[float] = Query(None), abc_b: Optional[float] = Query(None),
    xyz_x: Optional[float] = Query(None), xyz_y: Optional[float] = Query(None)):
    """O14 settings: categories (repeat `category`), weekday 1–7, interval 1/2/3/4/6 h, «Вариация» day|week,
    ABC limits A/B (C = the rest), XYZ limits X/Y. Checked in `report_analysis.report_options`."""
    if category and len(category) > 100:
        raise HTTPException(422,'Kategoriyalar juda ko‘p')
    return {'categories':category,'weekday':weekday,'interval_hours':interval_hours,'variation':variation,
            'abc_a':abc_a,'abc_b':abc_b,'xyz_x':xyz_x,'xyz_y':xyz_y}


@router.get('/reports/{report_type}')
async def read_catalog_report(report_type: str, restaurant_id: int,
    from_at: str, to_at: str, sort: str = '-sales_amount',
    offset: int = Query(0,ge=0), limit: int = Query(100,ge=1,le=200),
    settings: dict = Depends(report_settings),
    db: AsyncSession = Depends(get_db,scope='function'),
    current_user: User = Depends(require_role('admin','cashier','developer'))):
    result=await ReportCatalogService(db).build(report_type,restaurant_id,current_user,from_at,to_at,sort,options=settings)
    return {**result,'rows':result['rows'][offset:offset+limit],
        'pagination':{'offset':offset,'limit':limit,'total':len(result['rows'])}}


@router.get('/reports/{report_type}/export')
async def export_catalog_report(report_type: str, restaurant_id: int,
    from_at: str, to_at: str, format: str = 'csv', sort: str = '-sales_amount',
    settings: dict = Depends(report_settings),
    db: AsyncSession = Depends(get_db,scope='function'),
    current_user: User = Depends(require_role('admin','cashier','developer'))):
    import asyncio
    from app.services.report_exports import export_report
    result=await ReportCatalogService(db).build(report_type,restaurant_id,current_user,from_at,to_at,sort,options=settings)
    return await asyncio.to_thread(export_report,result,format)


@router.post('/reports/{report_type}/print')
async def print_catalog_report(report_type: str, restaurant_id: int, from_at: str, to_at: str, sort: str = '-sales_amount',
    settings: dict = Depends(report_settings),
    db: AsyncSession = Depends(get_db,scope='function'),
    current_user: User = Depends(require_role('admin','cashier','developer'))):
    """«Печатать»: the report as text on the receipt printer."""
    from app.services import report_final as rf
    result=await ReportCatalogService(db).build(report_type,restaurant_id,current_user,from_at,to_at,sort,options=settings)
    return await _print_report(db,current_user,restaurant_id,result,rf.catalog_report_text)


async def _print_report(db, current_user, restaurant_id, result, formatter):
    from app.services import report_final as rf
    from app.services.report_catalog import scope
    from app.models.restaurant import Restaurant
    rid=scope(current_user,restaurant_id)
    restaurant=await db.get(Restaurant,rid)
    if restaurant is None:
        raise HTTPException(404,'Restoran topilmadi')
    period=result['period']
    start=datetime.fromisoformat(period.get('start') or period['from_at'].replace('Z','+00:00'))
    end=datetime.fromisoformat(period.get('end') or period['to_at'].replace('Z','+00:00'))
    text=formatter(result,restaurant.name,start,end,await rf.report_width(db,rid))
    return await rf.print_report_text(db,rid,text)


@router.post('/report-snapshots',status_code=201)
async def create_report_snapshot(payload: SnapshotCreate,
    db: AsyncSession = Depends(get_db,scope='function'),
    current_user: User = Depends(require_role('admin','developer'))):
    return await ReportCatalogService(db).save(payload,current_user)


@router.get('/report-snapshots')
async def list_report_snapshots(restaurant_id: int,
    offset: int = Query(0,ge=0),limit: int = Query(50,ge=1,le=100),
    db: AsyncSession = Depends(get_db,scope='function'),
    current_user: User = Depends(require_role('admin','cashier','developer'))):
    from app.models.report_snapshot import ReportSnapshot
    from app.services.report_catalog import scope
    query=select(ReportSnapshot).where(ReportSnapshot.restaurant_id==scope(current_user,restaurant_id))
    if current_user.role not in ('admin','developer'):
        query=query.where(ReportSnapshot.report_type.notin_(['ingredients','receipts','ingredient-movements']))
    records=await db.scalars(query.order_by(ReportSnapshot.id.desc()).offset(offset).limit(limit))
    return [{'id':r.id,'report_type':r.report_type,'created_at':r.created_at,
        'created_by':r.created_by_name,'supersedes_id':r.supersedes_id} for r in records]


@router.get('/report-snapshots/{snapshot_id}')
async def read_report_snapshot(snapshot_id: int,
    db: AsyncSession = Depends(get_db,scope='function'),
    current_user: User = Depends(require_role('admin','cashier','developer'))):
    return await ReportCatalogService(db).reopen(snapshot_id,current_user)


@router.get('/report-snapshots/{snapshot_id}/export')
async def export_report_snapshot(snapshot_id: int,format: str = 'csv',
    db: AsyncSession = Depends(get_db,scope='function'),
    current_user: User = Depends(require_role('admin','cashier','developer'))):
    import asyncio
    from app.services.report_exports import export_report
    saved=await ReportCatalogService(db).reopen(snapshot_id,current_user)
    return await asyncio.to_thread(export_report,saved['result'],format)


from app.routers.inventory_reports import router as inventory_reports_router
router.include_router(inventory_reports_router)


@router.get('/report-orders/{order_id}')
async def report_order_detail(order_id: int,
    db: AsyncSession = Depends(get_db,scope='function'),
    current_user: User = Depends(require_role('admin','cashier','developer'))):
    return await ReportCatalogService(db).order_detail(order_id,current_user)
