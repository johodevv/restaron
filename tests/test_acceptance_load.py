import importlib.util
from pathlib import Path
import sys
import pytest

MODULE = Path(__file__).resolve().parents[1] / 'tools/acceptance_load.py'
spec = importlib.util.spec_from_file_location('isolated_acceptance_load', MODULE)
load = importlib.util.module_from_spec(spec)
spec.loader.exec_module(load)


def test_load_tool_rejects_state_outside_scratch_before_starting_a_process(monkeypatch, tmp_path):
    monkeypatch.setattr(load, 'ROOT', tmp_path)
    monkeypatch.setattr(sys, 'argv', ['load', '--state', str(tmp_path/'real_data_test')])
    monkeypatch.setattr(load.subprocess, 'Popen', lambda *a, **k: pytest.fail('Must not start a server'))
    with pytest.raises(SystemExit):
        load.main()
    assert not (tmp_path/'real_data_test').exists()


def test_load_tool_refuses_existing_data_without_changing_it(monkeypatch, tmp_path):
    state = tmp_path/'scratch/acceptance_test'
    state.mkdir(parents=True)
    database = state/'acceptance_test.db'
    database.write_bytes(b'important fixture')
    monkeypatch.setattr(load, 'ROOT', tmp_path)
    monkeypatch.setattr(sys, 'argv', ['load', '--state', str(state)])
    monkeypatch.setattr(load.subprocess, 'Popen', lambda *a, **k: pytest.fail('Must not start a server'))
    with pytest.raises(SystemExit, match='existing/nonempty'):
        load.main()
    assert database.read_bytes() == b'important fixture'
