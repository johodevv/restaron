import importlib.util
import io
import json
from pathlib import Path
import sys
from types import SimpleNamespace

import pytest

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('install_verify', ROOT / 'tools/windows_install_verify.py')
verify = importlib.util.module_from_spec(spec)
spec.loader.exec_module(verify)


@pytest.mark.parametrize('line,expected', [
    ('', 'sqlite'), (' DATABASE_URL = "postgresql+asyncpg://u:password@127.0.0.1/db"\n', 'postgresql'),
    ("DATABASE_URL='sqlite+aiosqlite:///./restaron.db'\n", 'sqlite'),
])
def test_engine_reads_stored_env_including_quotes_and_whitespace(tmp_path, monkeypatch, line, expected):
    (tmp_path / 'backend').mkdir()
    (tmp_path / 'backend/.env').write_text(line)
    monkeypatch.setenv('DATABASE_URL', 'postgresql://unrelated:secret@other/test')
    assert verify.database_kind(tmp_path) == expected


@pytest.mark.parametrize('engine,ready,redis_ready,accepted', [
    ('postgresql', True, True, True), ('sqlite', True, True, False),
    (None, True, True, False), ('postgresql', False, True, False),
    ('postgresql', True, False, False),
])
def test_final_proof_rejects_old_sqlite_server_unready_server_and_failed_redis(
        tmp_path, monkeypatch, engine, ready, redis_ready, accepted):
    (tmp_path / 'backend').mkdir()
    (tmp_path / 'tools').mkdir()
    config = tmp_path / 'backend/.env'
    config.write_text('DATABASE_URL=postgresql://user:PRIVATE@127.0.0.1/db\nREDIS_URL=redis://:PRIVATE@127.0.0.1/0\n')
    original = config.read_bytes()
    # Connection/port ownership are dependencies already covered by their own
    # native tests. This test isolates the final live-server engine proof.
    (tmp_path / 'tools/windows_autostart.py').write_text('def check_port(root): pass\ndef check_postgres(root): pass\n')
    closed = []
    client = SimpleNamespace(ping=lambda: redis_ready, close=lambda: closed.append(True))
    monkeypatch.setitem(sys.modules, 'redis', SimpleNamespace(Redis=SimpleNamespace(from_url=lambda *a, **kw: client)))
    class Response(io.BytesIO):
        status = 200
    monkeypatch.setattr(verify, 'urlopen', lambda *a, **kw: Response(json.dumps({'ready': ready, 'database': {'engine': engine}}).encode()))
    if accepted:
        verify.verify(tmp_path)
    else:
        with pytest.raises(RuntimeError):
            verify.verify(tmp_path)
    assert closed == [True]
    assert config.read_bytes() == original
    assert not (tmp_path / 'tools/__pycache__').exists()


def test_missing_env_is_not_reported_as_sqlite(tmp_path):
    with pytest.raises(RuntimeError):
        verify.database_kind(tmp_path)


def test_failure_output_never_exposes_driver_url(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(sys, 'argv', ['verify', 'verify', '--root', str(tmp_path)])
    def failure(_root):
        raise ValueError('postgresql://user:PRIVATE_PASSWORD@localhost/db')
    monkeypatch.setattr(verify, 'verify', failure)
    assert verify.main() == 1
    assert 'PRIVATE_PASSWORD' not in capsys.readouterr().out
