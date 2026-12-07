"""
RestAron — Asosiy FastAPI ilovasi
"""
import os
import asyncio
import re
from datetime import datetime, timezone
import sys
from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.staticfiles import StaticFiles

if sys.platform == "win32":
    try:
        sys.stdout.reconfigure(encoding='utf-8', errors='replace')
        sys.stderr.reconfigure(encoding='utf-8', errors='replace')
    except Exception:
        pass

from app.core.config import settings
from app.core.database import create_tables

# Routerlar
from app.routers import auth, users, restaurants, tables, menu, orders, stats, notifications, reviews, ws, debts, receipts, audit

# Upload papkalarini yaratish (import vaqtida kerak)
os.makedirs(settings.UPLOAD_DIR, exist_ok=True)
os.makedirs(os.path.join(settings.UPLOAD_DIR, "qr_codes"), exist_ok=True)
os.makedirs(os.path.join(settings.UPLOAD_DIR, "menu_items"), exist_ok=True)
os.makedirs(os.path.join(settings.UPLOAD_DIR, "logos"), exist_ok=True)


@asynccontextmanager
async def _lifespan_unlocked(app: FastAPI):
    """Startup va shutdown hodisalari"""
    from app.core.logging import install_token_redaction
    install_token_redaction()
    from app.core.windows_transport import install_windows_socket_cleanup
    install_windows_socket_cleanup()
    from app.core import cluster
    clustered = cluster.enabled()

    async def prepare_database():
        # Jadvallarni yaratish
        await create_tables()
        if settings.AUTO_SEED:
            try:
                from seed import seed
                await seed()
            except Exception as e:
                print(f"[WARN] Auto seed xatosi: {e}")

    if clustered:
        # P5: processes start together; one at a time upgrades the schema.
        async with cluster.schema_lock():
            await prepare_database()
    else:
        await prepare_database()

    from app.core.printer_queue import start_printer_worker, stop_printer_worker
    from app.core.printer_monitor import start_printer_monitor, stop_printer_monitor
    from app.core.maintenance import maintenance_loop
    from app.services.automatic_shifts import automatic_shift_loop
    from app.websockets.manager import manager as ws_manager
    singletons = {}

    async def start_singletons():
        # Printer retry queue, printer holati (har 15 soniyada) va texnik xizmat: bitta jarayonda.
        start_printer_worker()
        start_printer_monitor()
        singletons['maintenance'] = asyncio.create_task(maintenance_loop())
        singletons['automatic_shifts'] = asyncio.create_task(automatic_shift_loop())

    async def stop_singletons():
        shift_task = singletons.pop('automatic_shifts', None)
        if shift_task:
            shift_task.cancel()
            await asyncio.gather(shift_task, return_exceptions=True)
        task = singletons.pop('maintenance', None)
        if task:
            task.cancel()
            await asyncio.gather(task, return_exceptions=True)
        await stop_printer_worker()
        await stop_printer_monitor()

    if clustered:
        ws_manager.start_heartbeat(interval_seconds=25, timeout_seconds=60)
        # The leader (one process) starts the singletons; another takes over if it stops.
        await cluster.start(start_singletons, stop_singletons)
    else:
        start_printer_worker()
        start_printer_monitor()
        # WebSocket heartbeat monitorini ishga tushirish
        ws_manager.start_heartbeat(interval_seconds=25, timeout_seconds=60)
        singletons['maintenance'] = asyncio.create_task(maintenance_loop())
        singletons['automatic_shifts'] = asyncio.create_task(automatic_shift_loop())

    print(f"[OK] {settings.APP_NAME} ishga tushdi!")
    try:
        yield
    finally:
        if clustered:
            await cluster.stop()
            await ws_manager.stop_heartbeat()
        else:
            shift_task = singletons.pop('automatic_shifts')
            shift_task.cancel()
            await asyncio.gather(shift_task, return_exceptions=True)
            task = singletons.pop('maintenance')
            task.cancel()
            await asyncio.gather(task, return_exceptions=True)
            await ws_manager.stop_heartbeat()
            await stop_printer_worker()
            await stop_printer_monitor()
        from app.routers.orders import _bg_tasks
        tasks = [task for task in _bg_tasks if task.get_loop() is asyncio.get_running_loop()]
        if tasks:
            _, pending = await asyncio.wait(tasks, timeout=10)
            for task in pending:
                task.cancel()
            await asyncio.gather(*pending, return_exceptions=True)
        print("[STOP] Server to'xtatildi.")



@asynccontextmanager
async def lifespan(app: FastAPI):
    from app.core import cluster
    if cluster.enabled():
        # P5: several processes on purpose; the leader lock in cluster.py replaces the one-instance guard.
        async with _lifespan_unlocked(app):
            yield
        return
    from app.core.instance_guard import application_instance_lock
    async with application_instance_lock():
        async with _lifespan_unlocked(app):
            yield


docs_enabled = bool(settings.DEBUG or getattr(settings, "ENABLE_DOCS", False))

app = FastAPI(
    title=f"{settings.APP_NAME} API",
    description="""
## 🍽️ RestAron — Restoran Boshqaruv Tizimi

### Panellar:
- **Mijoz**: QR kod → Menyu → Buyurtma → Baho
- **Ofitsiant**: Real-time bildirishnomalar → Buyurtmalar
- **Oshpaz**: Buyurtma qabul → Tayyor belgisi
- **Admin**: Boshqaruv paneli, statistika, QR kodlar
- **Developer**: Server monitoring, komissiya

### Autentifikatsiya:
Bearer JWT token ishlatiladi. `/auth/login` orqali token oling.
    """,
    version="1.0.0",
    docs_url="/docs" if docs_enabled else None,
    redoc_url="/redoc" if docs_enabled else None,
    openapi_url="/openapi.json" if docs_enabled else None,
    lifespan=lifespan,
)


def build_cors_regex() -> str:
    """Xavfsiz CORS regex: Faqat localhost, restoran Wi-Fi (LAN) va ruxsat berilgan domenlar."""
    patterns = [
        r"https?://(localhost|127\.0\.0\.1)(:\d+)?",
        r"https?://192\.168\.\d+\.\d+(:\d+)?",
        r"https?://10\.\d+\.\d+\.\d+(:\d+)?",
        r"https?://172\.(1[6-9]|2\d|3[01])\.\d+\.\d+(:\d+)?",
    ]
    for url_val in [settings.FRONTEND_URL, settings.QR_BASE_URL]:
        if url_val and not any(loc in url_val for loc in ["localhost", "127.0.0.1"]):
            cleaned = url_val.strip().rstrip("/")
            if cleaned:
                patterns.append(re.escape(cleaned) + r"(:\d+)?")
    allowed_extra = getattr(settings, "ALLOWED_ORIGINS", "")
    if allowed_extra:
        for domain in allowed_extra.split(","):
            cleaned = domain.strip().rstrip("/")
            if cleaned:
                patterns.append(re.escape(cleaned) + r"(:\d+)?")

    return rf"^({'|'.join(patterns)})$"


# CORS — Restoran ichki Wi-Fi tarmog'i, mobil telefonlar va xavfsiz domenlar
from app.core.request_limits import RequestSizeLimitMiddleware
app.add_middleware(RequestSizeLimitMiddleware)
app.add_middleware(
    CORSMiddleware,
    allow_origin_regex=build_cors_regex(),
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
    expose_headers=["*"],
)
app.add_middleware(GZipMiddleware, minimum_size=1024)
from app.core.telemetry import RequestTimingMiddleware
app.add_middleware(RequestTimingMiddleware, detailed_headers=settings.PERF_HEADERS)

# ─── Static fayllar (rasmlar, QR kodlar) ──────────────────────────
#
# Rasm fayl nomi UUID — mazmuni hech qachon o'zgarmaydi. Shuning uchun
# brauzerga "bu faylni bir yil saqla" deymiz. Aks holda mijoz har safar
# kategoriyani almashtirganda har bir rasm uchun serverga qayta murojaat
# qilinadi va menyu sekin ochiladi.
# Agar rasm diskdan o'chirilgan bo'lsa (404), brauzer keshidagi eski nusxa
# ko'rinmasligi uchun Cache-Control: no-cache qaytaramiz.
from starlette.exceptions import HTTPException as StarletteHTTPException
from starlette.responses import Response, PlainTextResponse


class CachedStaticFiles(StaticFiles):
    """Rasmlarni brauzer keshida saqlaydigan static fayl xizmati."""

    async def get_response(self, path: str, scope) -> Response:
        try:
            response = await super().get_response(path, scope)
            if response.status_code >= 400:
                response.headers["Cache-Control"] = "no-cache, no-store, must-revalidate"
            return response
        except StarletteHTTPException as exc:
            return PlainTextResponse(
                exc.detail or "Not Found",
                status_code=exc.status_code,
                headers={"Cache-Control": "no-cache, no-store, must-revalidate"},
            )

    def file_response(self, *args, **kwargs):
        resp = super().file_response(*args, **kwargs)
        try:
            resp.headers["Cache-Control"] = "public, max-age=31536000, immutable"
        except Exception:
            pass
        return resp


app.mount("/uploads", CachedStaticFiles(directory=settings.UPLOAD_DIR), name="uploads")

# Routerlarni ulash
app.include_router(auth, prefix="/api/v1")
app.include_router(users, prefix="/api/v1")
app.include_router(restaurants, prefix="/api/v1")
app.include_router(tables, prefix="/api/v1")
app.include_router(menu, prefix="/api/v1")
app.include_router(orders, prefix="/api/v1")
app.include_router(stats, prefix="/api/v1")
app.include_router(notifications, prefix="/api/v1")
app.include_router(reviews, prefix="/api/v1")
app.include_router(ws, prefix="/api/v1")
app.include_router(debts, prefix="/api/v1")
app.include_router(receipts, prefix="/api/v1")
app.include_router(audit, prefix="/api/v1")
from app.routers.pos import router as pos_router
app.include_router(pos_router, prefix="/api/v1")
from app.routers.kitchen import router as kitchen_router
app.include_router(kitchen_router, prefix="/api/v1")
from app.routers.cancel_reasons import router as cancel_reasons_router
app.include_router(cancel_reasons_router, prefix="/api/v1")
from app.routers.dish_comments import router as dish_comments_router
app.include_router(dish_comments_router, prefix="/api/v1")


# ─── Health Check ─────────────────────────────────────────
# MUHIM: Bu endpoint SPA catch-all marshrutidan OLDIN ro'yxatdan o'tishi shart,
# aks holda "/{full_path:path}" uni soyalab qo'yadi va /health 404 qaytaradi.
def read_app_version() -> dict:
    """Ishlab turgan kod versiyasi (git commit) ni aniqlash.

    Git dasturi kerak emas — .git papkasidagi fayllar o'qiladi.
    Shu ma'lumot admin panelda ko'rsatiladi, shunda "yangiladim, lekin
    o'zgarmadi" degan holatda qaysi versiya ishlayotganini bilish mumkin.
    """
    root = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
    git_dir = os.path.join(root, ".git")
    info = {"commit": "nomalum", "date": None}
    try:
        head_path = os.path.join(git_dir, "HEAD")
        if not os.path.exists(head_path):
            return info
        head = open(head_path, encoding="utf-8").read().strip()
        stamp_path = head_path
        if head.startswith("ref:"):
            ref = head.split(" ", 1)[1].strip()
            ref_path = os.path.join(git_dir, *ref.split("/"))
            if os.path.exists(ref_path):
                sha = open(ref_path, encoding="utf-8").read().strip()
                stamp_path = ref_path
            else:
                # packed-refs ichidan qidiramiz
                sha = ""
                packed = os.path.join(git_dir, "packed-refs")
                if os.path.exists(packed):
                    for line in open(packed, encoding="utf-8"):
                        if line.strip().endswith(" " + ref):
                            sha = line.split(" ", 1)[0].strip()
                            break
        else:
            sha = head
        if sha:
            info["commit"] = sha[:7]
        # Oxirgi o'zgarish vaqti — HEAD faylining sanasi
        info["date"] = datetime.fromtimestamp(
            os.path.getmtime(stamp_path)
        ).strftime("%Y-%m-%d %H:%M")
    except Exception:
        pass
    return info


APP_VERSION = read_app_version()


@app.get('/health/live', include_in_schema=False)
async def liveness():
    return {'status': 'alive'}


@app.get("/health", tags=["🏥 Health Check"])
async def health():
    """
    Tizim salomatligi monitoringi:
    - Baza bilan real vaqtda aloqa (SELECT 1)
    - Disk xotirasi holati
    - Kod versiyasi va vaqt
    """
    from starlette.responses import JSONResponse
    from app.core.database import async_session_factory, engine
    from app.core.disk_utils import get_free_disk_mb

    db_status = "connected"
    db_latency_ms = None
    is_db_healthy = True
    printer_counts = {}
    oldest_print_age = 0

    start_time = datetime.now()
    try:
        from sqlalchemy import text, select, func
        from app.models.print_job import PrintJob
        async with async_session_factory() as session:
            await session.execute(text("SELECT 1"))
            rows = (await session.execute(select(PrintJob.status, func.count(PrintJob.id), func.min(PrintJob.created_at)).where(
                PrintJob.status.in_(['pending', 'printing', 'paused', 'uncertain'])).group_by(PrintJob.status))).all()
            printer_counts = {row[0]:row[1] for row in rows}
            oldest_print_age = max([max(0, (datetime.now(timezone.utc)-row[2]).total_seconds()) for row in rows if row[2]] or [0])
        db_latency_ms = round((datetime.now() - start_time).total_seconds() * 1000, 2)
    except Exception as e:
        db_status = f"unhealthy: {str(e)}"
        is_db_healthy = False

    free_mb = get_free_disk_mb()
    disk_healthy = free_mb >= 50.0

    status_str = "healthy"
    status_code = 200
    if not is_db_healthy:
        status_str = "unhealthy"
        status_code = 503
    elif not disk_healthy:
        status_str = "warning_disk_low"
    elif printer_counts.get('paused') or printer_counts.get('uncertain') or oldest_print_age > 60:
        status_str = 'degraded_printer'
    from app.core.maintenance import backup_status
    current_backup = backup_status()
    if status_str == 'healthy' and (current_backup['last_error'] or current_backup['stale']):
        status_str = 'warning_backup'

    content = {
        "status": status_str,
        "ready": is_db_healthy and disk_healthy,
        "printer_queue": printer_counts,
        "oldest_print_age_seconds": round(oldest_print_age, 1),
        "backup": current_backup,
        "database": {
            "engine": engine.url.get_backend_name(),
            "status": db_status,
            "latency_ms": db_latency_ms,
        },
        "disk": {
            "free_mb": round(free_mb, 1),
            "status": "ok" if disk_healthy else "low_space",
        },
        "app": settings.APP_NAME,
        "version": APP_VERSION["commit"],
        "updated_at": APP_VERSION["date"],
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }

    if status_code != 200:
        return JSONResponse(status_code=status_code, content=content)
    return content


# ─── Frontend Statik Fayllarini Taqdim Etish (Standalone Server Rejimi) ───
from fastapi.responses import FileResponse
from fastapi import HTTPException

frontend_dist = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "frontend", "dist"))
if os.path.exists(frontend_dist) and os.path.exists(os.path.join(frontend_dist, "index.html")):
    assets_dir = os.path.join(frontend_dist, "assets")
    if os.path.exists(assets_dir):
        app.mount("/assets", StaticFiles(directory=assets_dir), name="assets")

    @app.get("/", include_in_schema=False)
    async def serve_spa_root():
        return FileResponse(os.path.join(frontend_dist, "index.html"))

    # The page guard (frontend/public/sw.js) and its message page. Never cached by the
    # browser or Cloudflare, so a fix or a removal reaches every phone on its next visit;
    # always JavaScript, because Windows can map .js to text/plain and browsers then refuse it.
    _NO_STORE = {"Cache-Control": "no-store, max-age=0"}

    @app.get("/sw.js", include_in_schema=False)
    async def serve_service_worker():
        target = os.path.join(frontend_dist, "sw.js")
        if not os.path.isfile(target):
            raise HTTPException(status_code=404, detail="Not found")
        return FileResponse(target, media_type="text/javascript", headers=_NO_STORE)

    @app.get("/offline.html", include_in_schema=False)
    async def serve_offline_page():
        target = os.path.join(frontend_dist, "offline.html")
        if not os.path.isfile(target):
            raise HTTPException(status_code=404, detail="Not found")
        return FileResponse(target, media_type="text/html", headers=_NO_STORE)

    @app.get("/{full_path:path}", include_in_schema=False)
    async def serve_spa(full_path: str):
        # Backend marshrutlari bu yerga tushmasligi kerak — ular yuqorida
        # ro'yxatdan o'tgan, shuning uchun bu yerga faqat noma'lum yo'llar keladi.
        BACKEND_PREFIXES = (
            "api/", "uploads/", "assets/", "docs", "redoc", "openapi.json", "health",
        )
        if any(full_path.startswith(p) for p in BACKEND_PREFIXES):
            raise HTTPException(status_code=404, detail="Not found")

        if "\x00" in full_path:
            raise HTTPException(status_code=404, detail="Not found")

        root = os.path.realpath(frontend_dist)
        target = os.path.realpath(os.path.join(root, full_path))
        index_file = os.path.join(root, "index.html")

        try:
            if os.path.commonpath([root, target]) != root:
                return FileResponse(index_file)
        except ValueError:
            return FileResponse(index_file)

        if os.path.isfile(target):
            return FileResponse(target)
        return FileResponse(index_file)
else:
    @app.get("/", tags=["🏠 Asosiy"])
    async def root():
        return {
            "app": settings.APP_NAME,
            "version": "1.0.0",
            "docs": "/docs",
            "status": "running ✅",
        }
