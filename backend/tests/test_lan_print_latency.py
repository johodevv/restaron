"""LAN ticket sending: one connection per ticket, no waiting on printers that never answer status."""
from unittest.mock import MagicMock, patch
import pytest
from app.core.config import settings
from app.core.printer_service import print_to_network_printer, check_lan_printer_status
from app.core.printer_status import book

KEY = '127.0.0.1:18131'


def send(sock):
    with patch('socket.socket', return_value=sock), \
            patch('app.core.printer_service.build_escpos_payload', return_value=b'EXACT'):
        return print_to_network_printer(KEY, raw_text='SYNTHETIC')


def test_refused_connection_is_not_delivered_and_marks_the_printer_offline():
    sock = MagicMock(); sock.connect.side_effect = ConnectionRefusedError()
    result = send(sock)
    assert not result['success'] and result['delivery_unknown'] is False
    assert book.get(KEY)['state'] == 'offline'
    sock.sendall.assert_not_called(); sock.close.assert_called_once()


def test_nonresponding_printer_is_asked_once_then_never_again():
    sock = MagicMock(); sock.recv.side_effect = [TimeoutError(), b'', b'']
    assert send(sock)['success']
    assert [c.args[0] for c in sock.sendall.call_args_list] == [b'\x10\x04\x02', b'EXACT']
    assert book.capable(KEY) is False
    sock.close.assert_called_once()

    again = MagicMock(); again.recv.side_effect = [b'', b'']
    assert send(again)['success']
    assert [c.args[0] for c in again.sendall.call_args_list] == [b'EXACT']
    again.shutdown.assert_called_once()


def test_failed_status_question_is_not_delivered_but_failed_ticket_send_is_uncertain():
    sock = MagicMock(); sock.sendall.side_effect = TimeoutError()
    result = send(sock)  # nothing printable was sent yet
    assert not result['success'] and result['delivery_unknown'] is False
    sock.close.assert_called_once()

    book.learn(KEY, False)
    sock = MagicMock(); sock.sendall.side_effect = TimeoutError()
    result = send(sock)
    assert not result['success'] and result['delivery_unknown'] is True
    sock.close.assert_called_once()


@pytest.mark.parametrize('after_send,success', [
    ([b'', b''], True),                 # printer closed its side after the ticket
    ([b'\x14', TimeoutError()], True),  # status byte, then the link stays open
    ([ConnectionResetError()], False),  # printer dropped the ticket mid-way
    ([b'', ConnectionResetError()], False),  # close first, reset for unread bytes just after
])
def test_printer_reset_after_send_is_uncertain_not_printed(after_send, success):
    book.learn(KEY, False)
    sock = MagicMock(); sock.recv.side_effect = after_send
    result = send(sock)
    assert result['success'] is success
    if not success:
        assert result['delivery_unknown'] is True and 'oxirigacha' in result['error']
    sock.shutdown.assert_called_once()
    sock.close.assert_called_once()


def test_status_capable_printer_needs_no_close_wait():
    sock = MagicMock(); sock.recv.side_effect = [b'\x12', b'\x12', b'\x12', b'\x12', b'\x12', b'\x12']
    assert send(sock)['success']
    sock.shutdown.assert_not_called()
    assert book.capable(KEY) is True


@pytest.mark.parametrize('silent_first', [False, True])
def test_real_socket_partial_receipt_is_reported_uncertain(silent_first):
    import socket, struct, threading
    server = socket.socket(); server.bind(('127.0.0.1', 0)); server.listen(1)
    port = server.getsockname()[1]
    if silent_first:
        book.learn(f'127.0.0.1:{port}', False)

    def printer():
        conn, _ = server.accept()
        got = b''
        while len(got.replace(b'\x10\x04\x02', b'')) < 16:  # ignores status questions
            got += conn.recv(16)
        conn.setsockopt(socket.SOL_SOCKET, socket.SO_LINGER, struct.pack('ii', 1, 0))
        conn.close()  # takes only part of the ticket, then resets the connection
    thread = threading.Thread(target=printer); thread.start()
    try:
        result = print_to_network_printer(f'127.0.0.1:{port}', raw_text='SYNTHETIC ' * 200)
    finally:
        thread.join(5); server.close()
    assert not result['success'] and result['delivery_unknown'] is True


def test_status_connect_failure_closes_socket_and_manual_timeout_is_unchanged():
    probe = MagicMock(); probe.connect.side_effect = ConnectionRefusedError()
    with patch('socket.socket', return_value=probe):
        result = check_lan_printer_status('127.0.0.1:18131')
    assert result['state'] == 'offline'
    probe.settimeout.assert_called_with(1.0)
    probe.close.assert_called_once()
