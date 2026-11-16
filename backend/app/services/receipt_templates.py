"""Request-scoped receipts operations. HTTP dependencies are resolved by the router."""
import asyncio
import base64
from fastapi import HTTPException
from app.models.user import User
from app.core.receipt_styles import ReceiptAppearance, ReceiptDocument, font_status, png_bytes, appearance_defaults
from app.services.receipts_support import (
    sample_ticket,
)
from app.schemas.receipt import (
    TemplatePreviewRequest,
)


class ReceiptTemplateService:
    async def receipt_fonts(self, user: User=None):
        return await asyncio.to_thread(font_status, True)

    async def preview_template(self, payload: TemplatePreviewRequest, user: User=None):
        layout = None
        if payload.style == 'aliposter':
            layout = (payload.appearance or ReceiptAppearance(**appearance_defaults(payload.kind))).model_dump()
        try:
            def prepare():
                text = sample_ticket(payload.kind, layout, payload.paper_width, payload.header, payload.footer)
                doc = getattr(text, 'print_document', None)
                return {'raw_text': str(text), 'print_document': doc,
                        'image': 'data:image/png;base64,' + base64.b64encode(png_bytes(doc)).decode() if doc else None}
            return await asyncio.to_thread(prepare)
        except ValueError as exc:
            raise HTTPException(422, str(exc))

    async def render_template(self, document: ReceiptDocument, user: User=None):
        try:
            data = await asyncio.to_thread(png_bytes, document.model_dump())
            return {'image': 'data:image/png;base64,' + base64.b64encode(data).decode()}
        except ValueError as exc:
            raise HTTPException(422, str(exc))
