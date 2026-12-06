"""P5: several server processes on PostgreSQL, joined by Redis.

Off unless REDIS_URL is set and the database is PostgreSQL: then nothing here runs and the
server is one process, exactly as before (SQLite keeps its single-writer queue).

When on:
- one process, the leader (PostgreSQL advisory lock 73412), runs the printer queue, the
  printer monitor and maintenance. If it stops, its database session ends, the lock is freed
  and another process takes over within a few seconds;
- WebSocket events, printer wake-ups, printer status and "user signed out" reach every
  process over one Redis channel;
- request limits (login and others) are counted in Redis, so N processes do not allow
  N times as many attempts; online counts add up every process.

If Redis stops, every process keeps serving: its own WebSocket clients still get events,
limits fall back to this process's memory, online counts show this process only, and
screens catch up on their next refresh. A warning is logged at most once a minute.
Nothing written to Redis names a person: limit keys are hashed, events are the same
payloads the WebSocket clients already receive.
"""
import asyncio
import hashlib
import json
import logging
import time
import uuid
from contextlib import asynccontextmanager

from sqlalchemy import text

from app.core.config import settings

logger = logging.getLogger('cluster')

WORKER = uuid.uuid4().hex[:12]
CHANNEL = 'restaron:bus'
ONLINE_PREFIX = 'restaron:online:'
LEADER_LOCK = 73412          # the same key the one-process guard uses
SCHEMA_LOCK = 73414
LEADER_RETRY_SECONDS = 5
ONLINE_TTL_SECONDS = 75

state = {'leader': False, 'bus': False}
_redis = None
_handlers = {}
_tasks = set()
_running = []
_last_warning = [0.0]

_RATE_SCRIPT = """
local key = KEYS[1]
local now = tonumber(ARGV[1])
local window = tonumber(ARGV[2])
local limit = tonumber(ARGV[3])
redis.call('ZREMRANGEBYSCORE', key, 0, now - window)
if redis.call('ZCARD', key) >= limit then
  local oldest = redis.call('ZRANGE', key, 0, 0, 'WITHSCORES')
  return {1, oldest[2]}
end
redis.call('ZADD', key, now, ARGV[4])
redis.call('EXPIRE', key, math.ceil(window) + 1)
return {0, '0'}
"""


def enabled():
    from app.core.database import is_sqlite
    return bool(settings.REDIS_URL) and not is_sqlite


def is_leader():
    """One process: always. Several: only the process holding the leader lock."""
    return state['leader'] or not enabled()


def on(kind):
    def register(handler):
        _handlers[kind] = handler
        return handler
    return register


def _warn(message):
    now = time.monotonic()
    if now - _last_warning[0] >= 60:
        _last_warning[0] = now
        logger.warning(message)


def _spawn(coroutine):
    task = asyncio.get_running_loop().create_task(coroutine)
    _tasks.add(task)
    task.add_done_callback(_tasks.discard)
    return task


async def client():
    global _redis
    if _redis is None:
        import redis.asyncio as redis
        _redis = redis.from_url(settings.REDIS_URL, socket_connect_timeout=1, socket_timeout=2,
                                health_check_interval=15, decode_responses=True)
    return _redis


async def publish(kind, payload):
    """Send to every other process. False when off or Redis is unavailable."""
    if not enabled():
        return False
    try:
        redis = await client()
        await redis.publish(CHANNEL, json.dumps({'from': WORKER, 'kind': kind, 'payload': payload},
                                                ensure_ascii=False, default=str))
        return True
    except Exception:
        _warn('Redis is unavailable: events reach only this process until it is back')
        return False


def publish_soon(kind, payload):
    """publish() from synchronous code running inside the event loop."""
    if not enabled():
        return
    try:
        _spawn(publish(kind, payload))
    except RuntimeError:
        pass  # no running loop (a worker thread): the leader's 2 s poll still picks the job up


async def _listen():
    while True:
        pubsub = None
        try:
            redis = await client()
            pubsub = redis.pubsub()
            await pubsub.subscribe(CHANNEL)
            state['bus'] = True
            while True:
                message = await pubsub.get_message(ignore_subscribe_messages=True, timeout=1.0)
                if not message or message.get('type') != 'message':
                    continue
                try:
                    data = json.loads(message['data'])
                except (TypeError, ValueError):
                    continue
                if data.get('from') == WORKER:
                    continue
                handler = _handlers.get(data.get('kind'))
                if handler is None:
                    continue
                try:
                    await handler(data.get('payload'))
                except Exception:
                    logger.exception('Cluster event %s failed', data.get('kind'))
        except asyncio.CancelledError:
            raise
        except Exception:
            state['bus'] = False
            _warn('Redis channel lost; retrying every 2 s')
            await asyncio.sleep(2)
        finally:
            if pubsub is not None:
                try:
                    await pubsub.aclose()
                except Exception:
                    pass


async def _lead(start, stop):
    """Take the leader lock when it is free; give up everything when the session is lost."""
    from app.core.database import engine
    while True:
        connection = None
        try:
            connection = await engine.connect()
            while True:
                got = await connection.scalar(text('SELECT pg_try_advisory_lock(:key, 0)'), {'key': LEADER_LOCK})
                await connection.commit()
                if got:
                    break
                await asyncio.sleep(LEADER_RETRY_SECONDS)
            state['leader'] = True
            logger.info('Process %s leads: printer queue, printer monitor and maintenance run here', WORKER)
            try:
                await start()
                while True:
                    await asyncio.sleep(LEADER_RETRY_SECONDS)
                    # A lost session has already freed the lock for another process: stop at once.
                    await connection.scalar(text('SELECT 1'))
                    await connection.commit()
            finally:
                state['leader'] = False
                await stop()
        except asyncio.CancelledError:
            raise
        except Exception:
            _warn('Leader session lost; this process stopped leading and will try again')
            await asyncio.sleep(LEADER_RETRY_SECONDS)
        finally:
            if connection is not None:
                # Close the physical connection: a pooled one would keep the session lock.
                try:
                    await connection.invalidate()
                    await connection.close()
                except Exception:
                    pass


@asynccontextmanager
async def schema_lock():
    """Processes start together: one at a time creates or upgrades tables."""
    from app.core.database import engine
    async with engine.connect() as connection:
        await connection.execute(text('SELECT pg_advisory_lock(:key, 0)'), {'key': SCHEMA_LOCK})
        await connection.commit()
        try:
            yield
        finally:
            await connection.execute(text('SELECT pg_advisory_unlock(:key, 0)'), {'key': SCHEMA_LOCK})
            await connection.commit()


# Online counts: each process keeps its own under a key that expires if the process dies.

def _local_counts():
    from app.websockets.manager import manager
    restaurants = list(manager._restaurant_connections)
    return {str(rid): manager.get_online_counts(rid) for rid in restaurants}


async def write_online():
    if not enabled():
        return
    try:
        redis = await client()
        await redis.set(ONLINE_PREFIX + WORKER, json.dumps(_local_counts()), ex=ONLINE_TTL_SECONDS)
    except Exception:
        _warn('Redis is unavailable: online counts show this process only')


def online_changed():
    if enabled():
        try:
            _spawn(write_online())
        except RuntimeError:
            pass


async def _online_loop():
    while True:
        await write_online()
        await asyncio.sleep(25)


async def online_counts(restaurant_id):
    """Every process's WebSocket connections for one restaurant, by role."""
    from app.websockets.manager import manager
    counts = dict(manager.get_online_counts(restaurant_id))
    if not enabled():
        return counts
    try:
        redis = await client()
        keys = [key async for key in redis.scan_iter(ONLINE_PREFIX + '*') if key != ONLINE_PREFIX + WORKER]
        for raw in (await redis.mget(keys) if keys else []):
            other = json.loads(raw).get(str(restaurant_id), {}) if raw else {}
            for role, number in other.items():
                counts[role] = counts.get(role, 0) + int(number)
    except Exception:
        _warn('Redis is unavailable: online counts show this process only')
    return counts


async def rate_limited(key, max_requests, window_seconds):
    """(limited, retry_after) counted across processes; None when Redis cannot answer."""
    if not enabled():
        return None
    try:
        redis = await client()
        now = time.time()
        hashed = 'restaron:rl:' + hashlib.sha256(key.encode('utf-8')).hexdigest()
        limited, oldest = await redis.eval(_RATE_SCRIPT, 1, hashed, repr(now), str(window_seconds),
                                           str(max_requests), f'{now}:{uuid.uuid4().hex[:8]}')
        if int(limited):
            return True, max(1, int(window_seconds - (now - float(oldest))))
        return False, 0
    except Exception:
        _warn('Redis is unavailable: request limits count this process only')
        return None


async def start(start_singletons, stop_singletons):
    import app.core.cluster_events  # noqa: F401  registers the handlers
    _running.extend([_spawn(_listen()), _spawn(_online_loop()),
                     _spawn(_lead(start_singletons, stop_singletons))])


async def stop():
    tasks = list(_running)
    _running.clear()
    for task in tasks:
        task.cancel()
    await asyncio.gather(*tasks, return_exceptions=True)
    global _redis
    if _redis is not None:
        try:
            await _redis.delete(ONLINE_PREFIX + WORKER)
            await _redis.aclose()
        except Exception:
            pass
        _redis = None
