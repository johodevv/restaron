"""Readers/backup must never observe a partially generated archive PDF."""
import asyncio
from pathlib import Path
from threading import Event, local
from datetime import datetime, timezone

import pytest
from app.core import pdf_generator as pdf

pytestmark = pytest.mark.anyio
DATA = {'order_number': 'ATOMIC-ONLY', 'restaurant_name': 'Synthetic test',
    'created_at': datetime(2026, 11, 2, 7, 8, 9, tzinfo=timezone.utc),
    'items': [], 'subtotal': 10000, 'total': 10000}


@pytest.mark.parametrize('existing', [False, True])
async def test_archive_pdf_is_published_only_when_complete(tmp_path, monkeypatch, existing):
    from reportlab.pdfgen import canvas
    monkeypatch.setattr(pdf, 'PDF_ARCHIVE_BASE', str(tmp_path))
    monkeypatch.setattr(pdf, 'ensure_disk_space', lambda **kwargs: None)
    # The expected filename comes from the existing public generator contract.
    target = tmp_path/'2026-11-02/BILL_ATOMIC-ONLY_120809.pdf'
    target.parent.mkdir()
    previous = b'%PDF-synthetic previous complete receipt\n%%EOF\n'
    if existing:
        target.write_bytes(previous)
    entered, release, thread = Event(), Event(), local()
    save = canvas.Canvas.save
    def delayed_save(self):
        thread.calls = getattr(thread, 'calls', 0)+1
        if thread.calls == 2:
            if isinstance(self._filename, (str, Path)):
                # Emulate pausing halfway through ReportLab's direct file write.
                Path(self._filename).write_bytes(b'%PDF-incomplete')
            entered.set()
            if not release.wait(10):
                raise RuntimeError('Test release timed out')
        return save(self)
    monkeypatch.setattr(canvas.Canvas, 'save', delayed_save)
    task = asyncio.create_task(asyncio.to_thread(pdf.generate_checkout_receipt_pdf_sync, DATA))
    try:
        assert await asyncio.to_thread(entered.wait, 5)
        assert target.read_bytes() == previous if existing else not target.exists()
    finally:
        release.set()
        generated = await task
    assert Path(generated) == target
    assert target.read_bytes().startswith(b'%PDF-') and target.read_bytes().rstrip().endswith(b'%%EOF')
    assert list(target.parent.iterdir()) == [target]


@pytest.mark.parametrize('failure_stage', ['replace', 'fsync'])
async def test_failed_pdf_publish_preserves_previous_archive_and_cleans_staging(tmp_path, monkeypatch, failure_stage):
    monkeypatch.setattr(pdf, 'PDF_ARCHIVE_BASE', str(tmp_path))
    monkeypatch.setattr(pdf, 'ensure_disk_space', lambda **kwargs: None)
    target = tmp_path/'2026-11-02/BILL_ATOMIC-ONLY_120809.pdf'
    target.parent.mkdir()
    previous = b'%PDF-synthetic previous complete receipt\n%%EOF\n'
    target.write_bytes(previous)
    def fail_replace(*args):
        raise OSError('Synthetic publish failure')
    monkeypatch.setattr(pdf.os, failure_stage, fail_replace)
    with pytest.raises(OSError, match='Synthetic publish failure'):
        await asyncio.to_thread(pdf.generate_checkout_receipt_pdf_sync, DATA)
    assert target.read_bytes() == previous
    assert list(target.parent.iterdir()) == [target]
