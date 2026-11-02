from unittest.mock import Mock, patch
import json

import server_manager as manager


def test_stale_status_does_not_claim_a_live_local_server(tmp_path, capsys):
    status=tmp_path/'status.json'
    status.write_text(json.dumps({'status':'running','public_url':'https://old.example','updated_at':'old'}))
    with patch.object(manager,'STATUS_FILE',status), patch.object(manager,'load_pids',return_value={}), \
            patch.object(manager,'backend_is_alive',return_value=False):
        manager.show_status()
    output=capsys.readouterr().out
    assert 'RUNNING' not in output


def test_stop_never_uses_global_image_kill(tmp_path):
    with patch.object(manager,'load_pids',return_value={}), patch.object(manager,'log'), \
            patch.object(manager,'URL_FILE',tmp_path/'url'), patch.object(manager,'PID_FILE',tmp_path/'pids'), \
            patch.object(manager,'save_status'), patch.object(manager.subprocess,'run') as run:
        manager.stop_server()
    assert all('/IM' not in call.args[0] for call in run.call_args_list)


def test_process_identity_rejects_reused_pid_and_other_checkout():
    process=Mock(pid=123)
    process.create_time.return_value=20
    process.cmdline.return_value=['python.exe','-m','uvicorn','app.main:app','--port','8000']
    process.cwd.return_value=str(manager.BACKEND_DIR)
    with patch('psutil.Process',return_value=process):
        assert manager.verified_process(123,'uvicorn',20) is process
        assert manager.verified_process(123,'uvicorn',10) is None
        process.cwd.return_value=str(manager.BASE_DIR.parent/'other'/'backend')
        assert manager.verified_process(123,'uvicorn',20) is None


def test_stop_refuses_legacy_pid_without_recorded_birth_time():
    with patch.object(manager,'verified_process') as verify:
        assert manager.kill_pid(123,'uvicorn') is False
    verify.assert_not_called()


def test_verified_stop_includes_venv_child_and_preserves_unrelated_process():
    parent=Mock(pid=100)
    owned=Mock(pid=101)
    foreign=Mock(pid=102)
    parent.children.return_value=[owned,foreign]
    def identify(pid, role, created_at):
        return {100:parent,101:owned}.get(pid) if role=='uvicorn' else None
    with patch.object(manager,'verified_process',side_effect=identify), \
            patch('psutil.pid_exists',return_value=True), \
            patch('psutil.wait_procs',return_value=([],[])), patch.object(manager,'log'):
        assert manager.kill_pid(100,'uvicorn',1)
    parent.terminate.assert_called_once()
    owned.terminate.assert_called_once()
    foreign.terminate.assert_not_called()


def test_save_pids_records_birth_times_without_private_command_lines(tmp_path):
    process=Mock()
    process.create_time.return_value=123.25
    path=tmp_path/'pids.json'
    with patch.object(manager,'PID_FILE',path), patch('psutil.Process',return_value=process):
        manager.save_pids(100,200)
    data=json.loads(path.read_text())
    assert data['process_births']['uvicorn']==123.25
    assert data['process_births']['cloudflared']==123.25
    assert 'command' not in path.read_text()
