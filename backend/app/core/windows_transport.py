"""Reset-safe socket cleanup for the supported Windows Python 3.12 runtime.

CPython's Proactor callback can stop at shutdown() on WinError 10054, leaving
the socket open and the server attachment unreleased. Keep its notification
and shutdown order, but complete cleanup even if shutdown fails. Only the
expected peer reset during shutdown is consumed; other failures still escape.
This private-API compatibility hook is limited to Python 3.12 socket transports.
"""
import logging
import socket
import sys

logger = logging.getLogger(__name__)


def _close_windows_socket_transport(self, exc):
    if self._called_connection_lost:
        return
    try:
        self._protocol.connection_lost(exc)
    finally:
        try:
            if self._sock is not None and self._sock.fileno() != -1:
                try:
                    self._sock.shutdown(socket.SHUT_RDWR)
                except ConnectionResetError as error:
                    if getattr(error, 'winerror', None) != 10054:
                        raise
                    logger.debug('Peer reset during Windows socket shutdown (10054)')
        finally:
            try:
                if self._sock is not None:
                    self._sock.close()
            finally:
                self._sock = None
                server, self._server = self._server, None
                self._called_connection_lost = True
                if server is not None:
                    server._detach()


def install_windows_socket_cleanup():
    """Install the application socket cleanup compatibility hook, when needed."""
    if sys.platform != 'win32' or sys.version_info[:2] != (3, 12):
        return False
    from asyncio.proactor_events import _ProactorSocketTransport
    if _ProactorSocketTransport._call_connection_lost is _close_windows_socket_transport:
        return False
    _ProactorSocketTransport._call_connection_lost = _close_windows_socket_transport
    return True
