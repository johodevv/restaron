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
