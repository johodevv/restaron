"""P5: several server processes joined by Redis. Needs the test PostgreSQL server and
RESTARON_TEST_REDIS (a Redis on this computer; the test empties that Redis database)."""
import asyncio
import json
import os
from urllib.parse import urlsplit

import pytest

from app.core import cluster
from app.core.config import settings
from app.core.database import engine
from app.websockets.manager import manager
from test_audit_regressions import env
from test_stage3_staff_events import TestSocket

pytestmark = [pytest.mark.anyio, pytest.mark.skipif(
    engine.dialect.name != 'postgresql' or not os.environ.get('RESTARON_TEST_REDIS'),
    reason='needs the test PostgreSQL and Redis servers')]

DOWN = 'redis://127.0.0.1:1/0'  # nothing listens here


@pytest.fixture
async def redis_on(monkeypatch):
    url = os.environ['RESTARON_TEST_REDIS']
    # Password-protected loopback Redis is valid too. Check the parsed host,
    # and never include the credential-bearing URL in an assertion failure.
    parsed = urlsplit(url)
    if parsed.scheme != 'redis' or parsed.hostname not in ('127.0.0.1', 'localhost', '::1'):
        raise RuntimeError('Test Redis must use a local loopback server')
    monkeypatch.setattr(settings, 'REDIS_URL', url)
    monkeypatch.setattr(cluster, '_redis', None)
    import app.core.cluster_events  # noqa: F401
    redis = await cluster.client()
    await redis.flushdb()
    yield redis
    await cluster.stop()
    cluster.state.update(leader=False, bus=False)


async def other_process(redis):
    """A second server process, as the Redis channel sees it."""
    pubsub = redis.pubsub()
    await pubsub.subscribe(cluster.CHANNEL)
    await pubsub.get_message(timeout=1)
    return pubsub


async def next_event(pubsub, kind):
    for _ in range(50):
        message = await pubsub.get_message(ignore_subscribe_messages=True, timeout=0.2)
        if message:
            data = json.loads(message['data'])
            if data['kind'] == kind:
                return data
    raise AssertionError(f'no {kind} event on the channel')


async def listening():
    task = cluster._spawn(cluster._listen())
    cluster._running.append(task)
    for _ in range(50):
        if cluster.state['bus']:
            return
        await asyncio.sleep(0.05)
    raise AssertionError('listener did not subscribe')


async def send_as_other_process(redis, kind, payload, origin='other-process'):
    await redis.publish(cluster.CHANNEL, json.dumps({'from': origin, 'kind': kind, 'payload': payload}))


async def test_events_travel_both_ways_between_processes(env, redis_on):
    rid, req, create = env
    cashier = TestSocket()
    await manager.connect(cashier, rid, user_id=rid+2, role='cashier')
    other = await other_process(redis_on)
    await listening()
    try:
        order = await create()
        # The order went to this process's screen and to the other processes.
        sent = await next_event(other, 'ws')
        assert sent['from'] == cluster.WORKER and sent['payload']['args'][0] == rid
        await send_as_other_process(redis_on, 'ws', {'op': 'broadcast_to_restaurant',
                                                    'args': [rid, {'type': 'table_updated', 'table_id': rid}]})
        # An operation outside the list and this process's own echo are both ignored.
        await send_as_other_process(redis_on, 'ws', {'op': 'connect', 'args': [rid]})
        await send_as_other_process(redis_on, 'ws', {'op': 'broadcast_to_restaurant',
                                                    'args': [rid, {'type': 'echo'}]}, origin=cluster.WORKER)
        for _ in range(40):
            await manager.drain()
            if any(event['type'] == 'table_updated' for event in cashier.messages):
                break
            await asyncio.sleep(0.05)
        await asyncio.sleep(0.3)
        await manager.drain()
        types = [event['type'] for event in cashier.messages]
        assert 'new_order' in types and types.count('table_updated') == 1 and 'echo' not in types
        assert order['id']
    finally:
        await manager.disconnect(cashier)
        await other.aclose()


async def test_signing_out_closes_the_user_on_every_process(env, redis_on):
    rid, _, _ = env
    waiter = TestSocket()
    await manager.connect(waiter, rid, user_id=rid+1, role='waiter')
    await listening()
    await send_as_other_process(redis_on, 'ws', {'op': 'disconnect_user', 'args': [rid+1]})
    for _ in range(40):
        if waiter not in manager._connection_meta:
            break
        await asyncio.sleep(0.05)
    assert waiter not in manager._connection_meta


async def test_one_leader_and_another_takes_over_when_it_stops(redis_on, monkeypatch):
    monkeypatch.setattr(cluster, 'LEADER_RETRY_SECONDS', 0.2)
    started, stopped = [], []

    def callbacks(name):
        async def start():
            started.append(name)
        async def stop():
            stopped.append(name)
        return start, stop

    first = asyncio.ensure_future(cluster._lead(*callbacks('a')))
    second = asyncio.ensure_future(cluster._lead(*callbacks('b')))
    try:
        for _ in range(50):
            if started:
                break
            await asyncio.sleep(0.05)
        await asyncio.sleep(0.6)
        assert len(started) == 1, started
        leader, follower = (first, second) if started[0] == 'a' else (second, first)
        leader.cancel()
        await asyncio.gather(leader, return_exceptions=True)
        assert stopped == [started[0]]
        for _ in range(60):
            if len(started) == 2:
                break
            await asyncio.sleep(0.05)
        assert len(started) == 2 and started[1] != started[0]
    finally:
        for task in (first, second):
            task.cancel()
        await asyncio.gather(first, second, return_exceptions=True)


async def test_request_limits_are_shared_and_fall_back_when_redis_is_down(redis_on, monkeypatch):
    replies = [await cluster.rate_limited('login:203.0.113.5', 3, 60) for _ in range(4)]
    assert [limited for limited, _ in replies] == [False, False, False, True]
    assert 1 <= replies[-1][1] <= 60
    # Nothing in Redis names the client.
    keys = [key async for key in redis_on.scan_iter('*')]
    assert keys and all('203.0.113.5' not in key and 'login' not in key for key in keys)
    monkeypatch.setattr(settings, 'REDIS_URL', DOWN)
    monkeypatch.setattr(cluster, '_redis', None)
    assert await cluster.rate_limited('login:203.0.113.5', 3, 60) is None


async def test_without_redis_this_process_still_delivers_its_own_events(env, redis_on, monkeypatch):
    rid, _, _ = env
    monkeypatch.setattr(settings, 'REDIS_URL', DOWN)
    monkeypatch.setattr(cluster, '_redis', None)
    cashier = TestSocket()
    await manager.connect(cashier, rid, user_id=rid+2, role='cashier')
    try:
        await manager.broadcast_to_restaurant(rid, {'type': 'table_updated', 'table_id': rid})
        await manager.drain()
        assert 'table_updated' in [event['type'] for event in cashier.messages]
        assert await cluster.publish('ws', {}) is False
    finally:
        await manager.disconnect(cashier)


async def test_printer_wake_up_and_status_reach_the_leader(redis_on, monkeypatch):
    from app.core import printer_queue
    from app.core.printer_status import book
    from app.core.cluster_events import wake_printer, record_printer_status
    other = await other_process(redis_on)
    try:
        cluster.state['leader'] = False
        printer_queue.get_wake_event().clear()
        printer_queue.wake_printer_worker()
        assert (await next_event(other, 'printer_wake'))['from'] == cluster.WORKER
        assert not printer_queue.get_wake_event().is_set()
        cluster.state['leader'] = True
        await wake_printer(None)
        assert printer_queue.get_wake_event().is_set()
        await record_printer_status({'key': '192.0.2.50:9100', 'status': {'state': 'paper_out'}})
        assert book.get('192.0.2.50:9100')['state'] == 'paper_out'
    finally:
        cluster.state['leader'] = False
        printer_queue.get_wake_event().clear()
        await other.aclose()


async def test_online_counts_add_up_every_process(env, redis_on):
    rid, _, _ = env
    waiter = TestSocket()
    await manager.connect(waiter, rid, user_id=rid+1, role='waiter')
    try:
        await redis_on.set(cluster.ONLINE_PREFIX + 'other-process',
                           json.dumps({str(rid): {'total': 2, 'waiter': 2}}), ex=60)
        counts = await cluster.online_counts(rid)
        assert counts['waiter'] == 3 and counts['total'] == 3
    finally:
        await manager.disconnect(waiter)
