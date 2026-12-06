import os
import re
import secrets
from pydantic_settings import BaseSettings, SettingsConfigDict
from typing import Optional
from pydantic import Field

# backend/ papkasining absolyut yo'li (bu fayl: backend/app/core/config.py)
BACKEND_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))


class Settings(BaseSettings):
    # Database
    DATABASE_URL: str = "sqlite+aiosqlite:///./restaron.db"
    SYNC_DATABASE_URL: str = "sqlite:///./restaron.db"
    SQLITE_DB_PATH: Optional[str] = None  # Legacy tools: must match DATABASE_URL.
    BACKUP_DIR: str = 'zaxira'
    BACKUP_EXTRA_DIR: Optional[str] = None
    PG_BIN_DIR: Optional[str] = None  # PostgreSQL: folder with pg_dump/pg_restore (else PATH, then Program Files)
    AUTO_SEED: bool = False

    # Database Pool (PostgreSQL Production)
    REDIS_URL: Optional[str] = None  # P5: with PostgreSQL, several server processes share events via Redis
    SERVER_WORKERS: int = 1  # P6: server_manager.py starts this many processes (PostgreSQL + Redis only)
    DB_POOL_SIZE: int = 30  # PostgreSQL: kept-open connections; 10 made 50 waiters reconnect (P4)
    DB_MAX_OVERFLOW: int = 20
    DB_POOL_TIMEOUT: int = 30
    DB_POOL_RECYCLE: int = 1800
    SQLITE_POOL_SIZE: int = Field(default=10, ge=1, le=30)
    SQLITE_MAX_OVERFLOW: int = Field(default=10, ge=0, le=30)
    # Per DLE/EOT reply during printing. Manual health checks retain their longer probe.
    LAN_PRINT_STATUS_TIMEOUT: float = Field(default=0.35, ge=0.1, le=2.0)
    # After sending a ticket, wait this long for the printer to close or reset the link.
    LAN_PRINT_CLOSE_TIMEOUT: float = Field(default=0.5, ge=0.1, le=3.0)
    # A status-capable printer answers DLE EOT after taking the whole ticket; a long
    # ticket can fill its buffer, so this is the upper bound for that answer.
    LAN_PRINT_CONFIRM_TIMEOUT: float = Field(default=3.0, ge=0.5, le=10.0)
    # Background printer status check (AliPos: every 15 s). 0 turns it off.
    PRINTER_STATUS_POLL_SECONDS: int = Field(default=15, ge=0, le=300)
    # A ticket that never reached the printer is retried automatically while it is
    # younger than this. Older ones wait for an operator: the kitchen may already
    # have prepared the dish from a verbal order.
    PRINT_AUTO_RETRY_MAX_AGE_MINUTES: int = Field(default=10, ge=1, le=240)

    # JWT
    SECRET_KEY: str = ""
    ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 1440  # 24 soat

    # App
    APP_NAME: str = "RestAron"
    APP_HOST: str = "0.0.0.0"
    APP_PORT: int = 8000
    # Restoranda server 24/7 ishlaydi. DEBUG=True bo'lsa HAR BIR SQL
    # so'rov jurnalga yoziladi va fayl gigabaytlarga o'sib diskni
    # to'ldiradi. Shuning uchun sukut bo'yicha O'CHIRILGAN.
    # Nosozlikni qidirish uchun .env da DEBUG=True qilinadi.
    DEBUG: bool = False
    ENABLE_DOCS: bool = False
    PERF_HEADERS: bool = False

    # CORS
    FRONTEND_URL: str = "http://localhost:5173"
    ALLOWED_ORIGINS: str = ""  # Vergul bilan ajratilgan qo'shimcha domenlar

    # QR Code
    QR_BASE_URL: str = "http://localhost:5173"

    # Upload
    UPLOAD_DIR: str = "uploads"
    PDF_ARCHIVE_DIR: Optional[str] = None

    # Developer commission (%)
    COMMISSION_PERCENT: float = 5.0

    # Kassir uchun ruxsat etilgan maksimal chegirma foizi (%)
    MAX_CASHIER_DISCOUNT_PERCENT: float = 10.0

    # Ishonchli proksi IP manzillari (X-Forwarded-For va CF-Connecting-IP uchun)
    TRUSTED_PROXY_IPS: str = "127.0.0.1,::1"

    @property
    def trusted_proxy_set(self) -> set[str]:
        return {ip.strip() for ip in self.TRUSTED_PROXY_IPS.split(",") if ip.strip()}

    model_config = SettingsConfigDict(
        env_file=os.path.join(BACKEND_DIR, '.env'), env_file_encoding='utf-8')


def _absolutize_sqlite(url: str) -> str:
    """
    SQLite yo'lini ABSOLYUT qiladi.

    MUHIM: sukut bo'yicha yo'l nisbiy edi ("sqlite:///./restaron.db").
    Server Windows'da xizmat (Scheduled Task) sifatida ishga tushganda ish
    papkasi C:\\Windows\\System32 bo'ladi — natijada o'sha yerda BO'SH yangi
    baza yaratilib, restoranning barcha ma'lumotlari yo'qolgandek ko'rinardi.
    Shuning uchun yo'lni doim backend/ papkasiga bog'laymiz.
    """
    m = re.match(r"^(sqlite(?:\+\w+)?:///)(?!/)(.*)$", url)
    if not m:
        return url
    prefix, path = m.group(1), m.group(2)
    if not path or os.path.isabs(path):
        return url
    abs_path = os.path.normpath(os.path.join(BACKEND_DIR, path))
    return prefix + abs_path.replace("\\", "/")


settings = Settings()

DEFAULT_INSECURE_SECRET = "your-super-secret-key-change-in-production-min-32-chars"


def _ensure_secret_key(secret: str) -> str:
    """Xavfsiz JWT SECRET_KEY kafolati. Agar bo'sh yoki default bo'lsa, avtomatik generatsiya qilinadi."""
    if secret and secret not in (DEFAULT_INSECURE_SECRET, 'super-secret-production-key-change-this-value') and len(secret) >= 32:
        return secret

    env_path = os.path.join(BACKEND_DIR, ".env")
    new_secret = secrets.token_hex(32)
    try:
        if os.path.exists(env_path):
            with open(env_path, "r", encoding="utf-8") as f:
                content = f.read()
            if "SECRET_KEY=" in content:
                content = re.sub(r"SECRET_KEY=.*", f"SECRET_KEY={new_secret}", content)
            else:
                content += f"\nSECRET_KEY={new_secret}\n"
            with open(env_path, "w", encoding="utf-8") as f:
                f.write(content)
        else:
            with open(env_path, "w", encoding="utf-8") as f:
                f.write(f"# RestAron xavfsizlik sozlamalari\nSECRET_KEY={new_secret}\nDEBUG=False\n")
    except Exception as e:
        print(f"[WARN] .env fayliga SECRET_KEY yozishda xatolik: {e}")
    return new_secret


def runtime_path(value):
    value = os.path.expanduser(os.path.expandvars(str(value)))
    return os.path.abspath(value if os.path.isabs(value) else os.path.join(BACKEND_DIR, value))


def resolve_runtime_paths(values):
    from sqlalchemy.engine import make_url
    values.DATABASE_URL = _absolutize_sqlite(values.DATABASE_URL)
    values.SYNC_DATABASE_URL = _absolutize_sqlite(values.SYNC_DATABASE_URL)
    for name in ('UPLOAD_DIR', 'PDF_ARCHIVE_DIR', 'BACKUP_DIR', 'BACKUP_EXTRA_DIR', 'SQLITE_DB_PATH'):
        value = getattr(values, name)
        if value:
            setattr(values, name, runtime_path(value))
    if values.SQLITE_DB_PATH:
        url = make_url(values.DATABASE_URL)
        if (url.get_backend_name() != 'sqlite' or
                os.path.normcase(runtime_path(url.database)) != os.path.normcase(values.SQLITE_DB_PATH)):
            raise ValueError('SQLITE_DB_PATH must match DATABASE_URL; refusing to back up another database')
    return values


settings.SECRET_KEY = _ensure_secret_key(settings.SECRET_KEY)
resolve_runtime_paths(settings)

# Yuklanmalar (QR kodlar, rasmlar) ham absolyut papkada saqlanishi kerak
# All file paths above follow backend/, including when started as a Windows service.
