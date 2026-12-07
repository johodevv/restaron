"""Bounded request timings. Never retain URLs, SQL text, tokens or payloads."""
from collections import deque
from contextvars import ContextVar
from dataclasses import dataclass, asdict
from time import perf_counter, time
from uuid import uuid4
from sqlalchemy import event
from sqlalchemy.pool import AsyncAdaptedQueuePool
from sqlalchemy.orm import Session


@dataclass
class Timing:
    sql_count: int = 0
    sql_ms: float = 0
    gate_ms: float = 0
    gate_hold_ms: float = 0
    connection_ms: float = 0
    transaction_ms: float = 0
    session_ms: float = 0
    commit_ms: float = 0
    tenant_lock_ms: float = 0
    active: bool = True


current = ContextVar('request_timing', default=None)
samples = deque(maxlen=512)


def add_timing(field, elapsed):
    timing = current.get()
    if timing is not None and timing.active:
        setattr(timing, field, getattr(timing, field) + elapsed * 1000)


class TimedConnectionPool(AsyncAdaptedQueuePool):
    def connect(self):
        start = perf_counter()
        try:
            return super().connect()
        finally:
            # Includes queue wait, opening a connection and optional pre-ping.
            add_timing('connection_ms', perf_counter() - start)


def instrument_engine(engine):
    @event.listens_for(Session, 'before_commit')
    def before_commit(session):
        timing = current.get()
        if session.bind is engine.sync_engine and timing is not None and timing.active:
            session.info['_request_commit_timer'] = (timing, perf_counter())

    @event.listens_for(Session, 'after_commit')
    @event.listens_for(Session, 'after_rollback')
    def finish_commit(session):
        timer = session.info.pop('_request_commit_timer', None)
        if timer is not None and timer[0].active:
            # Session commit includes its flush and the actual driver's commit.
            timer[0].commit_ms += (perf_counter() - timer[1]) * 1000

    @event.listens_for(engine.sync_engine, 'before_cursor_execute')
    def before(conn, cursor, statement, parameters, context, executemany):
        timing = current.get()
        if timing is not None and timing.active:
            context._request_timer = (timing, perf_counter())
            timing.sql_count += 1

    @event.listens_for(engine.sync_engine, 'after_cursor_execute')
    def after(conn, cursor, statement, parameters, context, executemany):
        timer = getattr(context, '_request_timer', None)
        if timer is not None and timer[0].active:
            timer[0].sql_ms += (perf_counter() - timer[1]) * 1000

    @event.listens_for(engine.sync_engine, 'handle_error')
    def failed(exception_context):
        context = exception_context.execution_context
        timer = getattr(context, '_request_timer', None)
        if timer is not None and timer[0].active:
            timer[0].sql_ms += (perf_counter() - timer[1]) * 1000

    @event.listens_for(engine.sync_engine, 'begin')
    def begin(conn):
        timing = current.get()
        conn.info['_request_transaction_timer'] = (timing, perf_counter())

    @event.listens_for(engine.sync_engine, 'commit')
    @event.listens_for(engine.sync_engine, 'rollback')
    def end(conn):
        timer = conn.info.pop('_request_transaction_timer', None)
        if timer is not None and timer[0] is not None and timer[0].active:
            timer[0].transaction_ms += (perf_counter() - timer[1]) * 1000


class RequestTimingMiddleware:
    def __init__(self, app, detailed_headers=False):
        self.app = app
        self.detailed_headers = detailed_headers

    async def __call__(self, scope, receive, send):
        if scope['type'] != 'http' or not scope.get('path', '').startswith('/api/'):
            return await self.app(scope, receive, send)
        timing = Timing()
        token = current.set(timing)
        start = perf_counter()
        request_id = uuid4().hex
        recorded = False

        def record(status):
            nonlocal recorded
            if recorded:
                return None
            recorded = True
            timing.active = False
            row = asdict(timing)
            row.pop('active')
            row.update(method=scope['method'], status=status,
                       route=getattr(scope.get('route'), 'path', '<unmatched>'),
                       elapsed_ms=(perf_counter() - start) * 1000)
            samples.append(row)
            return row

        async def timed_send(message):
            if message['type'] == 'http.response.start':
                row = record(message['status'])
                headers = list(message.get('headers', []))
                headers.append((b'x-request-id', request_id.encode()))
                # Explicit origin time: a proxy's Date header can use a different
                # clock. Staff timers must share the clock that created orders.
                headers.append((b'x-restaron-time', str(round(time() * 1000)).encode()))
                if self.detailed_headers and row:
                    values = ', '.join(f'{key};dur={row[key]:.3f}' for key in
                        ('elapsed_ms', 'sql_ms', 'gate_ms', 'gate_hold_ms', 'connection_ms', 'transaction_ms', 'session_ms', 'commit_ms', 'tenant_lock_ms'))
                    headers.extend([(b'server-timing', values.encode()),
                                    (b'x-sql-count', str(row['sql_count']).encode())])
                message = {**message, 'headers': headers}
            await send(message)
        try:
            await self.app(scope, receive, timed_send)
        except Exception:
            record(500)
            raise
        finally:
            timing.active = False
            current.reset(token)


def timing_snapshot():
    groups = {}
    for row in list(samples):
        key = (row['method'], row['route'], row['status'])
        groups.setdefault(key, []).append(row)
    result = []
    for (method, route, status), rows in sorted(groups.items()):
        entry = {'method': method, 'route': route, 'status': status, 'count': len(rows)}
        for field in ('elapsed_ms', 'sql_count', 'sql_ms', 'gate_ms', 'gate_hold_ms', 'connection_ms', 'transaction_ms', 'session_ms', 'commit_ms', 'tenant_lock_ms'):
            values = sorted(row[field] for row in rows)
            entry[field] = {'mean': round(sum(values) / len(values), 3),
                            'p95': round(values[max(0, int(len(values)*.95+.999)-1)], 3),
                            'max': round(values[-1], 3)}
        result.append(entry)
    return {'capacity': samples.maxlen, 'sample_count': len(samples), 'groups': result}
