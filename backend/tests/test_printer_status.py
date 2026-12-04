"""ESC/POS printer status (AliPos-style) against a fake network printer on 127.0.0.1.

The fake printer answers DLE EOT like a real receipt printer, keeps every other byte
as "printed", and can be told to be out of paper, have its cover open, run out of paper
during a ticket, never answer status questions, or mix stray bytes into its replies.
"""
import asyncio
import socket
import threading
import time
from unittest.mock import AsyncMock, patch

import pytest

from app.core import printer_monitor
from app.core.printer_service import build_escpos_payload, print_to_network_printer
from app.core.printer_status import BLOCKING, book, decode, is_status_byte, probe, query

OK = {1: 0x16, 2: 0x12, 3: 0x12, 4: 0x12}


class FakePrinter:
    def __init__(self, mode='ok', model='XP-Q80A'):
        self.mode = mode
        self.model = model
        self.printed = bytearray()
        self.queries = []
        self.connections = 0
        self.server = socket.socket()
        self.server.bind(('127.0.0.1', 0))
        self.server.listen(8)
        self.port = self.server.getsockname()[1]
        self.target = f'127.0.0.1:{self.port}'
        self._stop = False
        self.thread = threading.Thread(target=self._serve, daemon=True)
        self.thread.start()

    def _reply(self, n):
        if self.mode == 'silent':
            return None
        replies = dict(OK)
        paper_gone = self.mode == 'paper_out' or (self.mode == 'paper_out_after' and self.printed)
        if paper_gone:
            replies[2] |= 0x20
            replies[4] |= 0x60
        if self.mode == 'cover_open':
            replies[2] |= 0x04
        if self.mode == 'near_end':
            replies[4] |= 0x0C
        value = bytes([replies[n]])
        return (b'\x00\xff\x10' + value) if self.mode == 'noise' else value

    def _serve(self):
        while not self._stop:
            try:
                conn, _ = self.server.accept()
            except OSError:
                return
            self.connections += 1
            threading.Thread(target=self._handle, args=(conn,), daemon=True).start()

    def _handle(self, conn):
        buffer = bytearray()
        with conn:
            while True:
                try:
                    chunk = conn.recv(4096)
                except OSError:
                    return
                if not chunk:
                    return
                buffer += chunk
                while buffer:
                    if buffer[:2] == b'\x10\x04':
                        if len(buffer) < 3:
                            break
                        n = buffer[2]
                        del buffer[:3]
                        self.queries.append(n)
                        answer = self._reply(n)
                        if answer:
                            conn.sendall(answer)
                    elif buffer[:2] == b'\x1d\x49':
                        if len(buffer) < 3:
                            break
                        n = buffer[2]
                        del buffer[:3]
                        if self.mode != 'silent' and n == 0x43:
                            conn.sendall(b'_' + self.model.encode() + b'\x00')
                    elif buffer[0] == 0x10 and len(buffer) < 2:
                        break
                    else:
                        self.printed.append(buffer.pop(0))

    def close(self):
        self._stop = True
        self.server.close()


@pytest.fixture
def printer():
    made = []

    def make(mode='ok', **kwargs):
        made.append(FakePrinter(mode, **kwargs))
        return made[-1]
    yield make
    for fake in made:
        fake.close()


def send(fake, text='SYNTHETIC TICKET'):
    return print_to_network_printer(fake.target, raw_text=text)


def wait_for(condition, seconds=2.0):
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        if condition():
            return True
        time.sleep(0.01)
    return condition()


def test_status_capable_printer_prints_the_exact_ticket_and_is_asked_before_and_after(printer):
    fake = printer('ok')
    started = time.monotonic()
    result = send(fake)
    assert result['success'] is True
    assert time.monotonic() - started < 1.0  # an answering printer needs no close-wait
    expected = build_escpos_payload('SYNTHETIC TICKET')
    assert wait_for(lambda: bytes(fake.printed) == expected)
    assert fake.queries == [2, 4, 3, 2, 4, 3]
    assert book.capable(fake.target) is True
    assert book.get(fake.target)['state'] == 'ok'


@pytest.mark.parametrize('mode,state', [('paper_out', 'paper_out'), ('cover_open', 'cover_open')])
def test_blocked_printer_gets_nothing_and_the_ticket_counts_as_not_delivered(printer, mode, state):
    fake = printer(mode)
    result = send(fake)
    assert result['success'] is False and result['printer_state'] == state
    assert not result.get('delivery_unknown')  # the queue retries it on its own
    time.sleep(0.1)
    assert fake.printed == bytearray()
    assert book.get(fake.target)['state'] == state


def test_paper_running_out_during_the_ticket_is_uncertain(printer):
    fake = printer('paper_out_after')
    result = send(fake)
    assert result['success'] is False and result['delivery_unknown'] is True
    assert result['printer_state'] == 'paper_out'
    assert 'chala' in result['error']


def test_paper_near_end_still_prints(printer):
    fake = printer('near_end')
    assert send(fake)['success'] is True
    assert book.get(fake.target)['state'] == 'paper_near_end'


def test_silent_printer_is_learned_once_and_then_printed_without_questions(printer):
    fake = printer('silent')
    first = send(fake, 'FIRST')
    assert first['success'] is True
    assert fake.queries == [2]  # one unanswered question is enough to stop asking
    assert book.capable(fake.target) is False
    started = time.monotonic()
    second = send(fake, 'SECOND')
    assert second['success'] is True
    assert fake.queries == [2]
    assert time.monotonic() - started < 1.0
    assert wait_for(lambda: bytes(fake.printed) == build_escpos_payload('FIRST') + build_escpos_payload('SECOND'))


def test_stray_bytes_from_the_printer_are_not_taken_for_status(printer):
    fake = printer('noise')
    assert send(fake)['success'] is True
    assert book.get(fake.target)['state'] == 'ok'


def test_unreachable_printer_is_offline_and_not_delivered():
    sock = socket.socket()
    sock.bind(('127.0.0.1', 0))
    port = sock.getsockname()[1]
    sock.close()  # nothing listens on this port
    result = print_to_network_printer(f'127.0.0.1:{port}', raw_text='SYNTHETIC')
    assert result['success'] is False and result['delivery_unknown'] is False
    assert book.get(f'127.0.0.1:{port}')['state'] == 'offline'


def test_probe_reports_state_latency_and_model(printer):
    fake = printer('ok', model='XP-Q80A')
    status = probe(fake.target, with_model=True)
    assert status['state'] == 'ok' and status['supports_status'] is True
    assert status['model'] == 'XP-Q80A'
    assert status['latency_ms'] is not None and status['latency_ms'] < 500
    assert fake.printed == bytearray()  # a check never prints anything


def test_probe_of_a_silent_printer_says_no_data_quickly(printer):
    fake = printer('silent')
    started = time.monotonic()
    status = probe(fake.target, timeout=0.3, with_model=True)
    assert status['state'] == 'no_status' and status['supports_status'] is False
    assert 'model' not in status
    assert time.monotonic() - started < 1.0


def test_check_now_skips_a_printer_that_is_printing(printer):
    fake = printer('ok')
    lock = book.lock(fake.target)
    with lock:
        assert printer_monitor.check_now(fake.target) is None
    status = printer_monitor.check_now(fake.target, with_model=True, wait=1.0)
    assert status['state'] == 'ok' and status['model'] == 'XP-Q80A'


def test_poller_learning_lets_a_ticket_skip_questions(printer):
    fake = printer('silent')
    printer_monitor.check_now(fake.target)
    assert book.capable(fake.target) is False
    assert send(fake)['success'] is True
    assert fake.queries == [1]  # only the poller's one question; the ticket asked nothing


def test_model_survives_later_status_updates(printer):
    fake = printer('ok')
    printer_monitor.check_now(fake.target, with_model=True, wait=1.0)
    send(fake)
    assert book.get(fake.target)['model'] == 'XP-Q80A'


def test_poll_once_tells_admins_only_when_the_state_changes(printer):
    fake = printer('ok')
    broadcast = AsyncMock()
    with patch.object(printer_monitor, '_targets', AsyncMock(return_value={fake.target: [1]})), \
            patch('app.websockets.manager.manager.broadcast_to_roles', broadcast):
        asyncio.run(printer_monitor.poll_once())
        asyncio.run(printer_monitor.poll_once())
        assert broadcast.await_count == 1
        fake.mode = 'cover_open'
        asyncio.run(printer_monitor.poll_once())
    assert broadcast.await_count == 2
    message = broadcast.await_args.args[2]
    assert message['type'] == 'printer_status' and message['status']['state'] == 'cover_open'
    assert broadcast.await_args.args[1] == ['admin', 'cashier', 'developer']


@pytest.mark.parametrize('replies,state', [
    ({}, 'no_status'),
    (OK, 'ok'),
    ({**OK, 4: 0x12 | 0x0C}, 'paper_near_end'),
    ({**OK, 4: 0x12 | 0x60}, 'paper_out'),
    ({**OK, 2: 0x12 | 0x20}, 'paper_out'),
    ({**OK, 2: 0x12 | 0x04}, 'cover_open'),
    ({**OK, 3: 0x12 | 0x08}, 'cutter_error'),
    ({**OK, 3: 0x12 | 0x20}, 'printer_error'),
    ({**OK, 3: 0x12 | 0x40}, 'overheat'),
    ({**OK, 1: 0x16 | 0x08}, 'not_ready'),
])
def test_decode(replies, state):
    assert decode(replies) == state


def test_status_byte_shape():
    assert is_status_byte(0x12) and is_status_byte(0x16) and is_status_byte(0x72)
    assert not is_status_byte(0x00) and not is_status_byte(0xFF) and not is_status_byte(0x10)
    assert {'paper_out', 'cover_open'} <= BLOCKING and 'paper_near_end' not in BLOCKING


def test_query_stops_after_the_first_unanswered_question(printer):
    fake = printer('silent')
    with socket.create_connection(('127.0.0.1', fake.port)) as sock:
        started = time.monotonic()
        assert query(sock, (1, 2, 3, 4), 0.2) == {}
        assert time.monotonic() - started < 0.5
