import asyncio
from io import BytesIO
import threading
import uuid
import pytest
from fastapi import HTTPException, UploadFile
from starlette.datastructures import Headers
import importlib
menu = importlib.import_module('app.routers.menu')


@pytest.mark.parametrize('url', ['/uploads/../outside.txt', '../outside.txt',
    'C:/outside.txt', '/uploads/menu_items/../../outside.txt',
    '/uploads/menu_items/not-owned.jpg', '/uploads/menu_items/x.html'])
def test_cleanup_refuses_unowned_paths(tmp_path, monkeypatch, url):
    monkeypatch.setattr(menu.settings, 'UPLOAD_DIR', str(tmp_path / 'uploads'))
    outside = tmp_path / 'outside.txt'
    outside.write_text('keep')
    menu._remove_upload_file(url)
    assert outside.read_text() == 'keep'


def test_cleanup_only_removes_owned_uuid_image(tmp_path, monkeypatch):
    monkeypatch.setattr(menu.settings, 'UPLOAD_DIR', str(tmp_path))
    folder = tmp_path / 'menu_items';folder.mkdir()
    path = folder / (str(uuid.uuid4()) + '.jpg');path.write_bytes(b'image')
    menu._remove_upload_file('/uploads/menu_items/' + path.name)
    assert not path.exists()


@pytest.mark.anyio
async def test_oversized_upload_reads_only_limit_plus_one(monkeypatch, tmp_path):
    monkeypatch.setattr(menu.settings, 'UPLOAD_DIR', str(tmp_path))
    source = BytesIO(b'x' * (menu.MAX_IMAGE_BYTES + 1000))
    upload = UploadFile(source, filename='large.jpg')
    with pytest.raises(HTTPException) as error:
        await menu.save_upload_file(upload, 'menu_items', 'jpg')
    assert error.value.status_code == 400
    assert source.tell() == menu.MAX_IMAGE_BYTES + 1
    assert not list(tmp_path.rglob('*.jpg'))


@pytest.mark.anyio
async def test_misleading_filename_never_writes_html_and_compresses_off_loop(monkeypatch, tmp_path):
    monkeypatch.setattr(menu.settings, 'UPLOAD_DIR', str(tmp_path))
    loop_thread = threading.get_ident()
    def compress(content, ext):
        assert threading.get_ident() != loop_thread
        return content, ext
    monkeypatch.setattr(importlib.import_module('app.services.menu_support'), 'compress_image_bytes', compress)
    upload = UploadFile(BytesIO(b'\xff\xd8\xfftest'), filename='receipt.html',
                        headers=Headers({'content-type':'image/jpeg'}))
    ext = menu.check_image_upload(upload)
    assert ext == 'jpg'
    result = await menu.save_upload_file(upload, 'menu_items', ext)
    assert result.endswith('.jpg') and not list(tmp_path.rglob('*.html'))
