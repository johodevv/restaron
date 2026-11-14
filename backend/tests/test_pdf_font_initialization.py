"""Concurrent first receipts must not repeatedly load/register the same fonts."""
import asyncio
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
import time
from unittest.mock import Mock

import pytest
from app.core import pdf_generator as pdf

pytestmark = pytest.mark.anyio


@pytest.mark.parametrize('font_error', [False, True])
async def test_parallel_first_receipts_initialize_fonts_once(monkeypatch, font_error):
    from reportlab.pdfbase import pdfmetrics, ttfonts
    monkeypatch.setattr(pdf, '_font_registered', False)
    monkeypatch.setattr(pdf, '_font_regular', 'Helvetica')
    monkeypatch.setattr(pdf, '_font_bold', 'Helvetica-Bold')
    start = Barrier(8)
    def load_font(name, path):
        # Release the GIL while a cold file is being opened/parsed. All first
        # callers start together; the check must be repeated under the lock.
        time.sleep(.025)
        if font_error:
            raise ValueError('Synthetic unreadable font')
        return name
    font = Mock(side_effect=load_font)
    registered = Mock()
    with monkeypatch.context() as patch:
        patch.setattr(pdf.os.path, 'exists', lambda _: True)
        patch.setattr(ttfonts, 'TTFont', font)
        patch.setattr(pdfmetrics, 'registerFont', registered)
        def initialize():
            start.wait(timeout=5)
            pdf._init_fonts()
            return pdf._font_regular, pdf._font_bold
        with ThreadPoolExecutor(max_workers=8) as pool:
            values = await asyncio.gather(*(asyncio.get_running_loop().run_in_executor(pool, initialize) for _ in range(8)))
        pdf._init_fonts()
    assert pdf._font_registered
    expected = ('Helvetica', 'Helvetica-Bold') if font_error else ('ReceiptFont', 'ReceiptFontBold')
    assert values == [expected]*8
    assert font.call_count == (1 if font_error else 2)
    assert registered.call_count == (0 if font_error else 2)
