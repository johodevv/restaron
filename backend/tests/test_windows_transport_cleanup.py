"""Exercise CPython's real socket callback with controlled shutdown failures."""
import socket
import sys
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

pytestmark = pytest.mark.skipif(sys.platform != 'win32' or sys.version_info[:2] != (3, 12),
    reason='Compatibility hook targets the supported Windows Python 3.12 runtime')


@pytest.fixture
def socket_callback(monkeypatch):
    from asyncio.proactor_events import _ProactorSocketTransport
    from app.core.windows_transport import install_windows_socket_cleanup
    original = _ProactorSocketTransport._call_connection_lost
    monkeypatch.setattr(_ProactorSocketTransport, '_call_connection_lost', original)
    install_windows_socket_cleanup()
    return _ProactorSocketTransport._call_connection_lost


def transport(shutdown_error=None, protocol_error=None):
    sock = Mock()
    sock.fileno.return_value = 123
    sock.shutdown.side_effect = shutdown_error
    protocol = Mock()
    protocol.connection_lost.side_effect = protocol_error
    server = Mock()
    state = SimpleNamespace(_called_connection_lost=False, _sock=sock,
        _protocol=protocol, _server=server)
    return state, sock, protocol, server


def peer_reset(code=10054):
    return ConnectionResetError(0, 'Synthetic socket shutdown failure', None, code)


def test_peer_reset_still_closes_socket_and_detaches_once(socket_callback):
    state, sock, protocol, server = transport(shutdown_error=peer_reset())
    socket_callback(state, None)
    socket_callback(state, None)
    protocol.connection_lost.assert_called_once_with(None)
    sock.shutdown.assert_called_once_with(socket.SHUT_RDWR)
    sock.close.assert_called_once_with()
    server._detach.assert_called_once_with()
    assert state._sock is None and state._server is None and state._called_connection_lost


def test_protocol_failure_is_visible_and_socket_is_released(socket_callback):
    failure = RuntimeError('Synthetic protocol failure')
    state, sock, protocol, server = transport(shutdown_error=peer_reset(), protocol_error=failure)
    with pytest.raises(RuntimeError, match='Synthetic protocol failure'):
        socket_callback(state, None)
    sock.close.assert_called_once_with()
    server._detach.assert_called_once_with()
    assert state._sock is None and state._called_connection_lost


def test_other_shutdown_failure_is_visible_after_cleanup(socket_callback):
    failure = OSError('Synthetic unexpected shutdown failure')
    state, sock, _, server = transport(shutdown_error=failure)
    with pytest.raises(OSError, match='Synthetic unexpected shutdown failure'):
        socket_callback(state, None)
    sock.close.assert_called_once_with()
    server._detach.assert_called_once_with()
    assert state._sock is None and state._called_connection_lost


def test_successful_close_keeps_original_protocol_notification(socket_callback):
    failure = ConnectionError('Original connection failure')
    state, sock, protocol, server = transport()
    socket_callback(state, failure)
    socket_callback(state, failure)
    protocol.connection_lost.assert_called_once_with(failure)
    sock.close.assert_called_once_with()
    server._detach.assert_called_once_with()


def test_install_is_idempotent_and_does_not_change_pipe_transports(monkeypatch):
    from asyncio.proactor_events import _ProactorBasePipeTransport, _ProactorSocketTransport
    from app.core.windows_transport import install_windows_socket_cleanup
    pipe_callback = _ProactorBasePipeTransport._call_connection_lost
    monkeypatch.setattr(_ProactorSocketTransport, '_call_connection_lost',
        _ProactorSocketTransport._call_connection_lost)
    install_windows_socket_cleanup()
    installed = _ProactorSocketTransport._call_connection_lost
    install_windows_socket_cleanup()
    assert _ProactorSocketTransport._call_connection_lost is installed
    assert _ProactorBasePipeTransport._call_connection_lost is pipe_callback


def test_other_reset_code_is_not_silenced(socket_callback):
    failure = peer_reset(code=10053)
    state, sock, _, server = transport(shutdown_error=failure)
    with pytest.raises(ConnectionResetError):
        socket_callback(state, None)
    sock.close.assert_called_once_with()
    server._detach.assert_called_once_with()


def test_unclassified_reset_is_not_silenced(socket_callback):
    state, sock, _, server = transport(shutdown_error=ConnectionResetError('Unclassified reset'))
    with pytest.raises(ConnectionResetError, match='Unclassified reset'):
        socket_callback(state, None)
    sock.close.assert_called_once_with()
    server._detach.assert_called_once_with()


def test_socket_close_failure_is_not_silenced(socket_callback):
    state, sock, _, server = transport()
    sock.close.side_effect = OSError('Synthetic socket close failure')
    with pytest.raises(OSError, match='Synthetic socket close failure'):
        socket_callback(state, None)
    server._detach.assert_called_once_with()
    assert state._called_connection_lost and state._sock is None


def test_hook_skips_unsupported_platform(monkeypatch):
    from asyncio.proactor_events import _ProactorSocketTransport
    from app.core import windows_transport
    original = _ProactorSocketTransport._call_connection_lost
    monkeypatch.setattr(windows_transport.sys, 'platform', 'linux')
    assert windows_transport.install_windows_socket_cleanup() is False
    assert _ProactorSocketTransport._call_connection_lost is original
