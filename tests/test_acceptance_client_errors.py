"""A background callback failure must not leave a successful acceptance verdict."""
import asyncio
import importlib.util
import json
from pathlib import Path
from types import SimpleNamespace

import pytest


@pytest.fixture
def tool():
    path = Path(__file__).resolve().parents[1]/'tools/acceptance_load.py'
    spec = importlib.util.spec_from_file_location('isolated_acceptance_load', path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.mark.parametrize('initial_verdict', [True, False])
def test_clean_shutdown_preserves_workflow_verdict(tool, tmp_path, monkeypatch, initial_verdict):
    async def fake_load(args, process):
        (args.state/'results.json').write_text(json.dumps({'verified': initial_verdict}))

    monkeypatch.setattr(tool, 'load', fake_load)
    tool.run_client(SimpleNamespace(state=tmp_path), None)
    result = json.loads((tmp_path/'results.json').read_text())
    assert result['verified'] is initial_verdict
    assert result['client_event_loop_errors'] == []


@pytest.mark.parametrize('client_loop', ['native', 'selector'])
def test_callback_failure_after_workflow_is_visible_and_fails_acceptance(tool, tmp_path, monkeypatch, caplog, client_loop):
    async def fake_load(args, process):
        def failed_close():
            raise ConnectionResetError('synthetic transport shutdown failure')
        asyncio.get_running_loop().call_soon(failed_close)
        (args.state/'results.json').write_text(json.dumps({'verified': True, 'totals': {'paid': 1}}))

    monkeypatch.setattr(tool, 'load', fake_load)
    with pytest.raises(RuntimeError, match='event-loop errors'):
        tool.run_client(SimpleNamespace(state=tmp_path, client_loop=client_loop), None)
    result = json.loads((tmp_path/'results.json').read_text())
    assert result['verified'] is False
    assert result['totals'] == {'paid': 1}
    assert result['client_event_loop_errors'][0]['exception_type'] == 'ConnectionResetError'
    assert 'synthetic transport shutdown failure' in caplog.text
    assert json.loads((tmp_path/'client_loop_errors.json').read_text()) == result['client_event_loop_errors']


def test_later_workflow_exception_cannot_leave_a_successful_verdict(tool, tmp_path, monkeypatch):
    async def fake_load(args, process):
        (args.state/'results.json').write_text(json.dumps({'verified': True}))
        raise RuntimeError('synthetic failure after storing workflow totals')

    monkeypatch.setattr(tool, 'load', fake_load)
    with pytest.raises(RuntimeError, match='synthetic failure'):
        tool.run_client(SimpleNamespace(state=tmp_path), None)
    assert json.loads((tmp_path/'results.json').read_text())['verified'] is False
