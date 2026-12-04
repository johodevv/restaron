"""ESC/POS printer status, the way AliPos shows it, for any model that speaks ESC/POS.

Real-time status (DLE EOT n) is answered by almost every receipt printer. Each reply is
one byte whose fixed bits are 0xx1xx10, so stray bytes (automatic status back, echoes)
are told apart from replies. A printer that answers is "status-capable"; one that never
answers keeps today's behaviour and is remembered, so no ticket waits for it again.

The status module never sends printable data: only DLE EOT and, for an explicit
«Проверить связь», GS I (the printer's own model name).
"""
from __future__ import annotations

import socket
import threading
import time
from datetime import datetime, timezone
from typing import Dict, Iterable, Optional, Tuple

DLE_EOT = {n: bytes([0x10, 0x04, n]) for n in (1, 2, 3, 4)}
GS_I_MODEL = bytes([0x1D, 0x49, 0x43])          # model name (Epson-style "_" + text + NUL)
GS_I_MAKER = bytes([0x1D, 0x49, 0x42])          # manufacturer
DEFAULT_PORT = 9100

# State codes (frontend translates them). Order = severity for one printer.
STATES = {
    'ok': ("в порядке", "Hammasi joyida"),
    'paper_near_end': ("бумага заканчивается", "Qog'oz tugayapti"),
    'paper_out': ("нет бумаги", "Qog'oz tugagan"),
    'cover_open': ("открыта крышка", "Qopqoq ochiq"),
    'cutter_error': ("ошибка ножа", "Chek kesgich xatosi"),
    'overheat': ("перегрев, ждём", "Printer qizib ketdi, kuting"),
    'printer_error': ("ошибка принтера, перезапустите его", "Printer xatosi, o'chirib yoqing"),
    'not_ready': ("не на линии", "Printer tayyor emas"),
    'offline': ("нет связи", "Printer bilan aloqa yo'q"),
    'no_status': ("нет данных", "Printer holatini aytmaydi"),
    'unknown': ("нет данных", "Hali tekshirilmagan"),
    'driver': ("Драйвер Windows", "Windows drayveri orqali"),
}
# A ticket must not be sent while one of these holds: it would be lost or cut short.
BLOCKING = {'paper_out', 'cover_open', 'cutter_error', 'overheat', 'printer_error', 'not_ready'}


def split_target(target: str, default_port: int = DEFAULT_PORT) -> Tuple[str, int]:
    host = (target or '').strip()
    port = default_port
    if ':' in host:
        host, _, raw_port = host.partition(':')
        try:
            port = int(raw_port)
        except ValueError:
            port = default_port
    return host, port


def is_status_byte(value: int) -> bool:
    """A DLE EOT reply: bits 0 and 7 clear, bits 1 and 4 set."""
    return (value & 0x93) == 0x12


def read_status(sock: socket.socket, n: int, timeout: float) -> Optional[int]:
    """Send DLE EOT n and return its reply byte, skipping bytes that are not replies."""
    sock.settimeout(timeout)
    sock.sendall(DLE_EOT[n])
    deadline = time.monotonic() + timeout
    while True:
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            return None
        sock.settimeout(remaining)
        try:
            data = sock.recv(16)
        except (socket.timeout, TimeoutError):
            return None
        if not data:
            raise ConnectionResetError('printer closed the connection')
        for value in data:
            if is_status_byte(value):
                return value


def query(sock: socket.socket, numbers: Iterable[int], timeout: float) -> Dict[int, int]:
    """Replies for the given DLE EOT numbers; stops early once the printer is silent."""
    replies: Dict[int, int] = {}
    for n in numbers:
        value = read_status(sock, n, timeout)
        if value is None:
            if not replies:
                break  # a silent printer stays silent: do not wait for every question
            continue
        replies[n] = value
    return replies


def decode(replies: Dict[int, int]) -> str:
    """The single most important state from the reply bytes."""
    if not replies:
        return 'no_status'
    b1, b2, b3, b4 = (replies.get(n) for n in (1, 2, 3, 4))
    if (b4 is not None and b4 & 0x60) or (b2 is not None and b2 & 0x20):
        return 'paper_out'
    if b2 is not None and b2 & 0x04:
        return 'cover_open'
    if b3 is not None and b3 & 0x08:
        return 'cutter_error'
    if b3 is not None and b3 & 0x20:
        return 'printer_error'
    if b3 is not None and b3 & 0x40:
        return 'overheat'
    if b2 is not None and b2 & 0x40:
        return 'printer_error'
    if (b1 is not None and b1 & 0x08) or (b2 is not None and b2 & 0x08):
        return 'not_ready'
    if b4 is not None and b4 & 0x0C:
        return 'paper_near_end'
    return 'ok'


def read_identity(sock: socket.socket, timeout: float) -> Optional[str]:
    """The model name a printer reports about itself (GS I), if it does."""
    for command in (GS_I_MODEL, GS_I_MAKER):
        sock.settimeout(timeout)
        try:
            sock.sendall(command)
        except OSError:
            return None
        data = b''
        deadline = time.monotonic() + timeout
        while b'\x00' not in data and len(data) < 80:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                break
            sock.settimeout(remaining)
            try:
                chunk = sock.recv(80)
            except (socket.timeout, TimeoutError):
                break
            if not chunk:
                return None
            data += chunk
        start = data.find(b'_')
        if start >= 0:
            text = data[start + 1:].split(b'\x00', 1)[0].decode('ascii', 'ignore').strip()
            if text:
                return text[:60]
    return None


def snapshot(state: str, **extra) -> dict:
    ru, uz = STATES.get(state, STATES['unknown'])
    return {'state': state, 'label_ru': ru, 'detail': uz, 'blocking': state in BLOCKING,
            'checked_at': datetime.now(timezone.utc).isoformat(), **extra}


def probe(target: str, timeout: float = 0.5, with_model: bool = False) -> dict:
    """One connection: status (and on request the model name) with the reply time."""
    host, port = split_target(target)
    started = time.monotonic()
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    try:
        sock.settimeout(max(timeout, 1.0))
        try:
            sock.connect((host, port))
        except OSError:
            return snapshot('offline', target=f'{host}:{port}', supports_status=None, latency_ms=None)
        connected = time.monotonic()
        try:
            replies = query(sock, (1, 2, 3, 4), timeout)
            model = read_identity(sock, timeout) if with_model and replies else None
        except OSError:
            return snapshot('offline', target=f'{host}:{port}', supports_status=None, latency_ms=None)
        latency = round((time.monotonic() - (connected if replies else started)) * 1000, 1)
        result = snapshot(decode(replies), target=f'{host}:{port}', supports_status=bool(replies),
                          latency_ms=latency if replies else round((connected - started) * 1000, 1))
        if model:
            result['model'] = model
        return result
    finally:
        sock.close()


class StatusBook:
    """What we last learned about each printer; shared by the sender and the poller.

    `capable(key)` is None until the printer is asked once, then True (it answers) or
    False (it never answers, so tickets go out the tested way without status questions).
    A per-printer lock keeps the poller from opening a second connection mid-ticket.
    """

    def __init__(self):
        self._guard = threading.Lock()
        self._status: Dict[str, dict] = {}
        self._capable: Dict[str, bool] = {}
        self._locks: Dict[str, threading.Lock] = {}

    def lock(self, key: str) -> threading.Lock:
        with self._guard:
            return self._locks.setdefault(key, threading.Lock())

    def capable(self, key: str) -> Optional[bool]:
        with self._guard:
            return self._capable.get(key)

    def learn(self, key: str, answered: bool) -> None:
        with self._guard:
            self._capable[key] = answered

    def record(self, key: str, status: dict) -> Optional[dict]:
        """Store a fresh status; returns the previous one."""
        with self._guard:
            previous = self._status.get(key)
            if status.get('supports_status') is not None:
                self._capable[key] = bool(status['supports_status'])
            if 'model' not in status and previous and previous.get('model'):
                status = {**status, 'model': previous['model']}
            self._status[key] = status
            return previous

    def get(self, key: str) -> Optional[dict]:
        with self._guard:
            return self._status.get(key)

    def clear(self) -> None:
        with self._guard:
            self._status.clear()
            self._capable.clear()


book = StatusBook()
