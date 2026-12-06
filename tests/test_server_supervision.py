from io import StringIO
from pathlib import Path
from unittest.mock import Mock, patch
import subprocess
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from server_manager import supervise_backend, drain_backend_log


def test_hung_owned_child_is_terminated_after_consecutive_failed_liveness_checks():
    process=Mock()
    process.wait.side_effect=[subprocess.TimeoutExpired('test',1)]*3+[0]
    with patch('server_manager.log'):
        assert supervise_backend(process,probe=lambda:False,grace=0)==0
    process.terminate.assert_called_once()
    process.kill.assert_not_called()


def test_healthy_probe_resets_failure_count_and_normal_exit_needs_no_kill():
    process=Mock()
    process.wait.side_effect=[subprocess.TimeoutExpired('test',1)]*5+[0]
    probe=Mock(side_effect=[False,False,True,False,False])
    assert supervise_backend(process,probe=probe,grace=0)==0
    process.terminate.assert_not_called()


def test_backend_output_is_rotated_and_still_drained_if_log_cannot_open(tmp_path):
    stream=StringIO(('line '+ 'x'*100+'\n')*100)
    with patch('server_manager.MAX_LOG_BYTES', 512):
        drain_backend_log(stream,tmp_path/'backend.log')
    assert stream.closed
    assert len(list(tmp_path.glob('backend.log*')))<=4
    assert all(p.stat().st_size<1024 for p in tmp_path.iterdir())
    drain_backend_log(StringIO('drain me\n'),tmp_path/'missing'/'unwritable.log')


# P6: several worker processes only with PostgreSQL + Redis; wait for PostgreSQL after a power cut.
from server_manager import read_backend_env, server_layout, uvicorn_command, wait_for_database
import socket as _socket

PG = 'postgresql+asyncpg://restaron:x@127.0.0.1:5434/restaron'


def test_sqlite_always_runs_one_process_even_if_workers_are_requested():
    assert server_layout({'DATABASE_URL': 'sqlite+aiosqlite:///./restaron.db', 'REDIS_URL': 'redis://:x@127.0.0.1:6381/0',
                          'SERVER_WORKERS': '2'}) == (1, None)
    assert server_layout({}) == (1, None)


def test_postgres_needs_redis_for_several_workers_and_the_count_is_bounded():
    assert server_layout({'DATABASE_URL': PG, 'SERVER_WORKERS': '2'}) == (1, ('127.0.0.1', 5434))
    redis = {'DATABASE_URL': PG, 'REDIS_URL': 'redis://:x@127.0.0.1:6381/0'}
    assert server_layout({**redis, 'SERVER_WORKERS': '2'}) == (2, ('127.0.0.1', 5434))
    assert server_layout({**redis, 'SERVER_WORKERS': '9'})[0] == 4
    assert server_layout({**redis, 'SERVER_WORKERS': 'ikki'})[0] == 1
    assert server_layout(redis)[0] == 1


def test_env_file_is_read_like_the_app_and_process_environment_wins(tmp_path, monkeypatch):
    env = tmp_path / '.env'
    env.write_text('\ufeff# izoh\nDATABASE_URL="%s"\nREDIS_URL=redis://:x@127.0.0.1:6381/0\nSERVER_WORKERS=2\n' % PG,
                   encoding='utf-8')
    for key in ('DATABASE_URL', 'REDIS_URL', 'SERVER_WORKERS'):
        monkeypatch.delenv(key, raising=False)
    assert server_layout(read_backend_env(env)) == (2, ('127.0.0.1', 5434))
    monkeypatch.setenv('SERVER_WORKERS', '1')
    assert server_layout(read_backend_env(env))[0] == 1
    monkeypatch.delenv('SERVER_WORKERS')
    assert read_backend_env(tmp_path / 'missing.env') == {}


def test_uvicorn_command_adds_workers_only_when_more_than_one():
    assert '--workers' not in uvicorn_command(1)
    command = uvicorn_command(2)
    assert command[command.index('--workers') + 1] == '2' and command[command.index('--port') + 1] == '8000'
    assert command[1:4] == ['-m', 'uvicorn', 'app.main:app']  # windows_autostart recognises the backend by this


def test_waits_for_postgres_and_gives_up_after_the_limit():
    assert wait_for_database(None) is True
    listener = _socket.socket()
    listener.bind(('127.0.0.1', 0))
    listener.listen()
    try:
        assert wait_for_database(listener.getsockname(), timeout=2) is True
    finally:
        listener.close()
    free = _socket.socket(); free.bind(('127.0.0.1', 0)); port = free.getsockname()[1]; free.close()
    with patch('server_manager.log') as logged:
        assert wait_for_database(('127.0.0.1', port), timeout=0.3, interval=0.1) is False
    assert any('javob bermadi' in str(call) for call in logged.call_args_list)
