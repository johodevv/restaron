import os
import uuid
import asyncio
from pathlib import Path
from fastapi import HTTPException, UploadFile
from typing import Optional
from app.core.image_utils import compress_image_bytes
from app.core.disk_utils import safe_write_upload
from app.core.config import settings

"""
Menyu API — Kategoriyalar va Taomlar
"""


ALLOWED_IMAGE_TYPES = {
    "image/jpeg", "image/jpg", "image/pjpeg",
    "image/png", "image/webp", "image/gif",
    "image/heic", "image/heif", "image/bmp", "image/avif",
}


ALLOWED_IMAGE_EXTS = {
    "jpg", "jpeg", "png", "webp", "gif", "heic", "heif", "bmp", "avif",
}


MAX_IMAGE_BYTES = 5 * 1024 * 1024   # 5 MB


def validate_image_magic_bytes(header: bytes) -> bool:
    """Faylning haqiqiy rasm ekanini bayt imzosi (magic bytes) orqali tekshirish."""
    if len(header) < 3:
        return False
    # JPEG: \xFF\xD8\xFF
    if header.startswith(b"\xff\xd8\xff"):
        return True
    # PNG: \x89PNG\r\n\x1a\n
    if header.startswith(b"\x89PNG\r\n\x1a\n"):
        return True
    # GIF: GIF87a yoki GIF89a
    if header.startswith(b"GIF87a") or header.startswith(b"GIF89a"):
        return True
    # WebP: RIFF....WEBP
    if header.startswith(b"RIFF") and b"WEBP" in header[:16]:
        return True
    # BMP: BM
    if header.startswith(b"BM"):
        return True
    # HEIC / HEIF / AVIF: ftyp
    if len(header) >= 12 and header[4:8] == b"ftyp":
        return True
    return False


def _image_ext(filename: Optional[str]) -> str:
    """Fayl kengaytmasini xavfsiz aniqlash ("photo.JPG" -> "jpg")"""
    name = (filename or "").strip()
    if "." not in name:
        return ""
    ext = name.rsplit(".", 1)[-1].lower()
    # Faqat harf va raqam qoldiramiz — fayl nomi orqali papkadan
    # chiqib ketishning oldini oladi.
    ext = "".join(ch for ch in ext if ch.isalnum())
    return ext[:8]


def check_image_upload(upload_file: UploadFile) -> str:
    """Yuklangan fayl rasm ekanini tekshirib, kengaytmasini qaytaradi.

    Tur (content_type) ba'zi brauzerlarda bo'sh yoki "application/octet-stream"
    bo'ladi — bunda kengaytmaga qaraymiz. Aks holda telefondan yuklangan
    oddiy surat ham rad etilib, admin sababni bilmay qoladi.
    """
    ext = _image_ext(upload_file.filename)
    ctype = (upload_file.content_type or "").lower().split(";")[0].strip()

    if ctype in ALLOWED_IMAGE_TYPES:
        inferred = ctype.split('/')[-1]
        return ext if ext in ALLOWED_IMAGE_EXTS else ('jpg' if inferred in ('jpeg', 'pjpeg') else inferred)
    if ext in ALLOWED_IMAGE_EXTS:
        return ext

    raise HTTPException(
        status_code=400,
        detail=(
            f"Bu fayl rasm emas (turi: {ctype or 'nomalum'}, "
            f"kengaytmasi: {ext or 'yoq'}). "
            f"Ruxsat etilgan: JPG, PNG, WEBP, GIF, HEIC."
        ),
    )


async def save_upload_file(upload_file: UploadFile, subfolder: str, ext: str = "") -> str:
    """Rasmni tekshirib, SIQIB saqlash.

    1. Magic bytes va xavfsizlik tekshiruvi.
    2. Maksimal 5 MB hajm chegarasi.
    3. Hajmni siqish va xavfsiz UUID nom bilan saqlash.
    """
    upload_dir = os.path.join(settings.UPLOAD_DIR, subfolder)
    os.makedirs(upload_dir, exist_ok=True)

    ext = ext if ext in ALLOWED_IMAGE_EXTS else check_image_upload(upload_file)

    # Read at most the limit plus one byte, even for a spooled multipart file.
    content = await upload_file.read(MAX_IMAGE_BYTES + 1)
    if not content:
        raise HTTPException(status_code=400, detail="Fayl bo'sh — qaytadan tanlang")
    if len(content) > MAX_IMAGE_BYTES:
        mb = len(content) / (1024 * 1024)
        raise HTTPException(
            status_code=400,
            detail=f"Rasm juda katta ({mb:.1f} MB). Eng ko'pi 5 MB. "
                   f"Telefonda rasmni kichraytirib qayta yuklang.",
        )
    if not validate_image_magic_bytes(content[:32]):
        raise HTTPException(
            status_code=400,
            detail="Fayl haqiqiy rasm formatida emas (zararli yoki yaroqsiz fayl imzosi). Faqat JPG, PNG, WEBP, GIF ruxsat etiladi.",
        )

    # Siqish — qo'llab bo'lmasa (masalan HEIC) asl fayl saqlanadi.
    content, ext = await asyncio.to_thread(compress_image_bytes, content, ext)
    if ext not in ALLOWED_IMAGE_EXTS:
        raise HTTPException(400, "Rasm kengaytmasi ruxsat etilmagan")

    file_name = f"{uuid.uuid4()}.{ext}"
    file_path = os.path.join(upload_dir, file_name)

    await safe_write_upload(file_path, content)

    return f"/uploads/{subfolder}/{file_name}"


def _remove_upload_file(url: Optional[str]) -> None:
    """O'chirilgan yoki yangilangan rasm faylini diskdan tozalash."""
    if not url:
        return
    try:
        # Only immutable UUID files created by this application may be removed.
        if not url.startswith('/uploads/') or '\\' in url:
            return
        relative = Path(url[len('/uploads/'):])
        if len(relative.parts) != 2 or relative.parts[0] not in ('menu_items', 'logos'):
            return
        if relative.suffix.lower().lstrip('.') not in ALLOWED_IMAGE_EXTS:
            return
        if str(uuid.UUID(relative.stem)) != relative.stem:
            return
        root = Path(settings.UPLOAD_DIR).resolve()
        candidate = root / relative
        resolved = candidate.resolve()
        if not resolved.is_relative_to(root) or candidate.is_symlink():
            return
        if candidate.is_file():
            candidate.unlink()
    except (ValueError, OSError):
        pass
