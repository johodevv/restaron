"""Run isolated TCP load with real app lifespan and simulated printer transport.

Example: scratch/stage2_venv/Scripts/python tools/acceptance_load.py
  --state scratch/acceptance_test_stage5 --counts 10,30,50,100 --repeats 3
Never accepts an existing database or a state directory outside project scratch.
"""
import argparse
import asyncio
from hashlib import sha256
from collections import Counter
from collections import deque
from contextlib import AsyncExitStack, asynccontextmanager
import json
import os
from pathlib import Path
import secrets
import sqlite3
import ssl
import subprocess
import sys
import shutil
from time import perf_counter

ROOT = Path(__file__).resolve().parents[1]


def options():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--state', required=True)
    parser.add_argument('--counts', default='10,30,50,100')
    parser.add_argument('--repeats', type=int, default=3)
    parser.add_argument('--keepalive', type=int, choices=[0, 1], default=1)
    parser.add_argument('--port', type=int, default=18085)
    parser.add_argument('--serve', action='store_true')
    parser.add_argument('--printer-mode', choices=['simulated','loopback'], default='simulated')
    parser.add_argument('--profile', action='store_true')
    parser.add_argument('--trace', action='store_true')
    parser.add_argument('--protocol-trace', action='store_true')
    parser.add_argument('--keepalive-expiry', type=float, default=2)
    parser.add_argument('--client-pools', choices=['per-user', 'shared'], default='per-user')
    parser.add_argument('--client-loop', choices=['auto', 'native', 'selector'], default='auto',
        help='Windows socket-only load client uses selector; native retains runtime diagnosis')
    parser.add_argument('--sqlite-pool-size', type=int, choices=range(1,31), default=10)
    parser.add_argument('--sqlite-max-overflow', type=int, choices=range(31), default=10)
    parser.add_argument('--screen-mode', choices=['separate', 'snapshot'], default='separate')
    parser.add_argument('--maintenance-interval', type=int, default=3600)
    parser.add_argument('--post-login-idle', type=float, default=0,
        help='Controlled idle seconds before workload (0..135); never changes timeouts')
    args = parser.parse_args()
    args.state = Path(args.state).resolve()
    if not args.state.is_relative_to(ROOT / 'scratch') or 'test' not in args.state.name:
        parser.error('Use an isolated test directory inside project scratch')
    args.counts = [int(n) for n in args.counts.split(',')]
    if not args.counts or not all(1 <= n <= 100 for n in args.counts) or not 1 <= args.repeats <= 30:
        parser.error('Counts must be 1..100 and repeats 1..30')
    if not 5 <= args.maintenance_interval <= 3600:
        parser.error('Test maintenance interval must be 5..3600 seconds')
    if not 0 <= args.post_login_idle <= 135:
        parser.error('Post-login idle must be 0..135 seconds')
    return args


def environment(state, secret):
    database = (state / 'acceptance_test.db').as_posix()
    os.environ.update(DATABASE_URL='sqlite+aiosqlite:///' + database,
        SYNC_DATABASE_URL='sqlite:///' + database, SQLITE_DB_PATH=database,
        UPLOAD_DIR=str(state / 'uploads'), PDF_ARCHIVE_DIR=str(state / 'receipts/PDFs'),
        BACKUP_DIR=str(state / 'backups'), BACKUP_EXTRA_DIR='', SECRET_KEY=secret,
        AUTO_SEED='false', DEBUG='false', PERF_HEADERS='true')
    sys.path.insert(0, str(ROOT / 'backend'))


async def seed(printer_targets=None):
    from app.core.database import create_tables, AsyncSessionLocal, engine
    from app.core.security import get_password_hash
    from app.models import Restaurant, RestaurantSettings, Category, MenuItem, User, Table
    await create_tables()
    password = get_password_hash('IsolatedLoad2026!')
    async with AsyncSessionLocal() as db:
        db.add(Restaurant(id=1, name='ISOLATED LOAD TEST', slug='isolated-load-test'))
        await db.flush()
        targets=printer_targets or ['SIMULATED-HOT','SIMULATED-COLD','SIMULATED-BAR','SIMULATED-CASH']
        db.add(RestaurantSettings(restaurant_id=1, service_fee_percent=10,
            auto_print_kitchen=True, auto_print_customer_bill=True,
            printer_kitchen1_name=targets[0], printer_kitchen2_name=targets[1],
            printer_bar_name=targets[2], printer_customer_name=targets[3]))
        db.add(Category(id=1, restaurant_id=1, name='SINOV'))
        await db.flush()
        for i, station in enumerate(('hot_kitchen', 'cold_kitchen', 'bar'), 1):
            db.add(MenuItem(id=i, category_id=1, name=f'SINOV {i}', price=5000+5000*i,
                            kitchen_station=station, is_available=True))
        for i in range(1, 101):
            db.add(User(id=i, username=f'load_waiter_{i}', full_name=f'Load waiter {i}',
                role='waiter', hashed_password=password, restaurant_id=1, is_active=True, is_approved=True))
            db.add(Table(id=i, number=i, restaurant_id=1, room='SINOV', qr_token=secrets.token_hex(20)))
        db.add(User(id=1001, username='load_admin', full_name='Load admin', role='admin', hashed_password=password,
                    restaurant_id=1, is_active=True, is_approved=True))
        await db.commit()
    await engine.dispose()


def isolate_maintenance(state):
    """Never copy private host settings/tunnel credentials into a synthetic backup."""
    import app.core.maintenance as maintenance
    test_backend = state/'test_config/backend'
    test_backend.mkdir(parents=True, exist_ok=True)
    (test_backend/'.env').write_text('AUTO_SEED=false\n# SYNTHETIC ACCEPTANCE SETTINGS\n', encoding='utf-8')
    maintenance.BACKEND_DIR = str(test_backend)
    return maintenance


def serve(args):
    marker = json.loads((args.state / 'load_marker.json').read_text(encoding='utf-8'))
    assert marker['kind'] == 'isolated_tcp_load'
    environment(args.state, marker['secret'])
    os.environ['SQLITE_POOL_SIZE'] = str(args.sqlite_pool_size)
    os.environ['SQLITE_MAX_OVERFLOW'] = str(args.sqlite_max_overflow)
    maintenance = isolate_maintenance(args.state)
    normal_maintenance = maintenance.maintenance_loop
    async def test_maintenance():
        await normal_maintenance(interval=args.maintenance_interval)
    maintenance.maintenance_loop = test_maintenance
    from app.main import app
    app.router.routes = [route for route in app.router.routes
                        if getattr(route, 'path', None) not in ('/', '/{full_path:path}')]
    import app.core.printer_service as printer
    import uvicorn
    from uvicorn.protocols.http.auto import AutoHTTPProtocol
    from fastapi import Header, HTTPException
    async def simulated_print(**kwargs):
        await asyncio.sleep(.005)
        return {'success': True}
    network_records=[]
    targets=[f'127.0.0.1:{args.port+i}' for i in range(1,5)] if args.printer_mode=='loopback' else None
    if targets:
        original_lifespan=app.router.lifespan_context
        async def receive_receipt(reader,writer):
            try:
                first=await asyncio.wait_for(reader.readexactly(3),timeout=5)
                if first[:2]==b'\x10\x04':
                    while True:
                        writer.write(b'\x12');await writer.drain()
                        first=await reader.readexactly(3)
                else:
                    payload=first+await asyncio.wait_for(reader.read(),timeout=10)
                    network_records.append({'port':writer.get_extra_info('sockname')[1],
                        'bytes':len(payload),'sha256':sha256(payload).hexdigest()})
            except (asyncio.IncompleteReadError,ConnectionError,asyncio.TimeoutError):
                pass
            finally:
                writer.close()
                try:await writer.wait_closed()
                except ConnectionError:pass
        @asynccontextmanager
        async def loopback_lifespan(app):
            async with AsyncExitStack() as stack:
                for offset in range(1,5):
                    server=await asyncio.start_server(receive_receipt,'127.0.0.1',args.port+offset)
                    await stack.enter_async_context(server)
                async with original_lifespan(app):yield
        app.router.lifespan_context=loopback_lifespan
    else:
        printer.async_print_to_windows_printer = simulated_print
    asyncio.run(seed(targets))
    @app.get('/acceptance/metadata')
    async def metadata():
        return {'pid': os.getpid(), 'isolated': True, 'physical_printing': False,
                'run_id': sha256(marker['secret'].encode()).hexdigest()}
    @app.post('/acceptance/shutdown')
    async def shutdown(x_test_secret: str = Header('')):
        if not secrets.compare_digest(x_test_secret, marker['secret']):
            raise HTTPException(403)
        server.should_exit = True
        return {'stopping': True}
    @app.get('/acceptance/print-metrics')
    async def print_metrics(x_test_secret: str = Header('')):
        if not secrets.compare_digest(x_test_secret, marker['secret']):
            raise HTTPException(403)
        from app.core import print_telemetry
        return {'events':list(print_telemetry.events),
                'discarded':max(0,print_telemetry.total_events-len(print_telemetry.events))}
    @app.get('/acceptance/network-metrics')
    async def network_metrics(x_test_secret: str = Header('')):
        if not secrets.compare_digest(x_test_secret,marker['secret']):raise HTTPException(403)
        return {'mode':args.printer_mode,'receipts':network_records}
    @app.get('/acceptance/background-metrics')
    async def background_metrics(x_test_secret: str = Header('')):
        if not secrets.compare_digest(x_test_secret, marker['secret']):
            raise HTTPException(403)
        from app.routers.orders import _bg_tasks
        return {'pending':sum(not task.done() for task in _bg_tasks)}
    protocol_events = deque(maxlen=10000)
    class TracedProtocol(AutoHTTPProtocol):
        def record(self, event):
            protocol_events.append({'event': event, 'time': perf_counter(),
                'client_port': self.client[1] if self.client else None})
        def timeout_keep_alive_handler(self):
            self.record('keepalive_timeout')
            return super().timeout_keep_alive_handler()
        def connection_lost(self, exc):
            self.record('connection_lost')
            return super().connection_lost(exc)
        def data_received(self, data):
            self.record('request_data')
            return super().data_received(data)
        def on_response_complete(self):
            self.record('response_complete')
            return super().on_response_complete()
    server = uvicorn.Server(uvicorn.Config(app, host='127.0.0.1', port=args.port,
        http=TracedProtocol if args.protocol_trace else 'auto', access_log=False, log_level='warning'))
    if args.profile:
        import cProfile
        profile = cProfile.Profile()
        try:
            profile.enable()
            server.run()
        finally:
            profile.disable()
            profile.dump_stats(str(args.state/'server_profile.pstats'))
    else:
        try:
            server.run()
        finally:
            if args.protocol_trace:
                (args.state/'protocol_events.json').write_text(json.dumps(list(protocol_events)), encoding='utf-8')


def summary(rows):
    result = {'n': len(rows), 'status': dict(Counter(str(row['status']) for row in rows))}
    if not rows:
        return result
    for field in ('ms', 'elapsed_ms', 'sql_count', 'sql_ms', 'gate_ms', 'gate_hold_ms', 'connection_ms', 'transaction_ms', 'session_ms', 'commit_ms'):
        vals = sorted(row[field] for row in rows if field in row)
        if vals:
            index = (len(vals)-1)*.95
            lower = int(index)
            p95 = vals[lower] + (vals[min(lower+1, len(vals)-1)]-vals[lower])*(index-lower)
            result[field] = {'mean': round(sum(vals)/len(vals), 2), 'p95': round(p95, 2), 'max': round(vals[-1], 2)}
    return result


async def load(args, process):
    import httpx
    import psutil
    import websockets
    marker = json.loads((args.state / 'load_marker.json').read_text(encoding='utf-8'))
    tokens = {}
    def headers(uid):
        return {'Authorization': 'Bearer '+tokens[uid]}
    base = f'http://127.0.0.1:{args.port}'
    async with httpx.AsyncClient(trust_env=False, timeout=5) as probe:
        for _ in range(300):
            try:
                response = await probe.get(base+'/acceptance/metadata')
                if response.status_code == 200:
                    metadata = response.json()
                    break
            except httpx.HTTPError:
                pass
            if process.poll() is not None:
                raise RuntimeError('Isolated server failed; inspect server.log')
            await asyncio.sleep(.1)
        else:
            raise RuntimeError('Isolated server startup timed out')
    assert metadata['isolated'] and not metadata['physical_printing']
    if metadata.get('run_id') != sha256(marker['secret'].encode()).hexdigest():
        raise RuntimeError('Another server owns the test port; it was not used for load')
    server = psutil.Process(metadata['pid'])  # Actual PID, never the Windows venv launcher.
    result = {'method': ('TCP; distinct waiter identities; authenticated WebSockets; real lifespan, worker and maintenance enabled; ' + ('real ESC/POS and TCP transport to loopback printer emulator' if args.printer_mode=='loopback' else 'printer transport simulated') + '; loopback, not Wi-Fi'),
              'keepalive': bool(args.keepalive), 'server_pid': server.pid,
              'profiled': args.profile, 'trace_enabled': args.trace,
              'keepalive_expiry': args.keepalive_expiry,
              'client_pools': args.client_pools,
              'client_loop': type(asyncio.get_running_loop()).__name__,
              'sqlite_pool_size': args.sqlite_pool_size,
              'sqlite_max_overflow': args.sqlite_max_overflow,
              'screen_mode': args.screen_mode,
              'printer_mode': args.printer_mode,
              'maintenance_interval_seconds': args.maintenance_interval,
              'post_login_idle_seconds': args.post_login_idle,
              'sniffio_available': __import__('importlib.util', fromlist=['find_spec']).find_spec('sniffio') is not None,
              'rounds': [], 'errors': [], 'measurement_errors': []}
    files = list((ROOT/'backend/app').rglob('*.py')) + [ROOT/'backend/requirements.txt']
    (args.state/'application_sha256.json').write_text(json.dumps({
        path.relative_to(ROOT).as_posix(): sha256(path.read_bytes()).hexdigest() for path in files}, indent=2), encoding='utf-8')
    raw = []
    limits = httpx.Limits(max_connections=450, max_keepalive_connections=200 if args.keepalive else 0,
                         keepalive_expiry=args.keepalive_expiry)
    async with AsyncExitStack() as stack:
        shared_context = ssl.create_default_context()
        clients = {}
        identities = [1001] if args.client_pools == 'shared' else [*range(1, max(args.counts)+1), 1001]
        device_limits = httpx.Limits(max_connections=6,
            max_keepalive_connections=6 if args.keepalive else 0, keepalive_expiry=args.keepalive_expiry)
        for identity in identities:
            clients[identity] = await stack.enter_async_context(httpx.AsyncClient(base_url=base,
                timeout=120, limits=limits if args.client_pools == 'shared' else device_limits,
                trust_env=False, verify=shared_context))
        async def login(identity):
            started = perf_counter()
            username = 'load_admin' if identity == 1001 else f'load_waiter_{identity}'
            client = clients[1001 if args.client_pools == 'shared' else identity]
            response = await client.post('/api/v1/auth/login', json={
                'username': username, 'password': 'IsolatedLoad2026!'},
                # This admin connection is used only for login; payments use the
                # waiter-device pools. Do not retain an unused idle transport.
                headers={'Connection': 'close'} if identity == 1001 else {})
            row = {'status': response.status_code, 'ms': (perf_counter()-started)*1000}
            if response.status_code != 200:
                raise RuntimeError(f'Isolated login failed for {username}: {response.status_code}')
            tokens[identity] = response.json()['access_token']
            return row
        args.client_phase = 'login'
        result['login'] = summary(await asyncio.gather(*(login(identity) for identity in [*range(1, max(args.counts)+1), 1001])))
        result['authentication'] = 'Actual /auth/login sessions, including JTI revocation checks; tokens never written to results'
        result['login_connection_policy'] = 'Close the login-only admin connection; workload pools retain their configured keep-alive behavior'
        if args.post_login_idle:
            args.client_phase = 'idle_after_login'
            print(json.dumps({'phase': args.client_phase, 'seconds':args.post_login_idle}), flush=True)
            await asyncio.sleep(args.post_login_idle)
        async def request(method, path, uid=1001, body=None, key=None, pool_key=None):
            start = perf_counter()
            trace_events = []
            async def trace(name, info):
                trace_events.append({'event': name, 'ms': (perf_counter()-start)*1000})
            head = headers(uid)
            if key:
                head['Idempotency-Key'] = key
            try:
                client = clients[1001 if args.client_pools == 'shared' else (pool_key or uid)]
                response = await client.request(method, '/api/v1'+path, headers=head, json=body,
                                                extensions={'trace': trace} if args.trace else {})
                row = {'status': response.status_code, 'ms': (perf_counter()-start)*1000,
                       'request_id': response.headers.get('x-request-id'),
                       'sql_count': int(response.headers.get('x-sql-count', 0))}
                if args.trace:
                    stream = response.extensions.get('network_stream')
                    row['connection_id'] = id(stream)
                    try:
                        row['client_addr'] = stream.get_extra_info('client_addr')
                    except (OSError, AttributeError):
                        pass
                for part in response.headers.get('server-timing', '').split(', '):
                    if ';dur=' in part:
                        field, value = part.split(';dur=')
                        row[field] = float(value)
                data = response.json()
                if response.status_code >= 400:
                    result['errors'].append({'method': method, 'path': path, 'status': response.status_code, 'detail': data})
            except Exception as error:
                row = {'status': type(error).__name__, 'ms': (perf_counter()-start)*1000}
                data = None
                details = {'method': method, 'path': path, 'error': type(error).__name__,
                           'detail': repr(error), 'cause': repr(error.__cause__), 'time': perf_counter()}
                tb = error.__traceback__
                while tb:
                    instance = tb.tb_frame.f_locals.get('self')
                    if type(instance).__module__ == 'httpcore._async.http11':
                        details['connection_id'] = id(instance._network_stream)
                        details['client_expire_at'] = instance._expire_at
                        try:
                            details['client_addr'] = instance._network_stream.get_extra_info('client_addr')
                        except Exception:
                            pass
                    tb = tb.tb_next
                result['errors'].append(details)
            raw.append({'method': method, 'path': path, 'started_monotonic_seconds': start, **row,
                        **({'trace': trace_events} if args.trace else {})})
            return row, data
        serial = 0
        for count in args.counts:
            for repeat in range(args.repeats):
                serial += 1
                args.client_phase = f'round_{count}_{repeat+1}'
                print(json.dumps({'phase': 'round', 'waiters': count, 'repeat': repeat+1}), flush=True)
                sockets = []
                consumers = []
                async def consume(socket):
                    try:
                        async for _ in socket:
                            pass
                    except websockets.ConnectionClosed:
                        pass
                try:
                    for uid in range(1, count+1):
                        socket = await websockets.connect(base.replace('http:', 'ws:')+'/api/v1/ws/1?token='+headers(uid)['Authorization'][7:])
                        await socket.recv()
                        sockets.append(socket)
                        consumers.append(asyncio.create_task(consume(socket)))
                    before = server.cpu_times()
                    started = perf_counter()
                    peak = {'rss_bytes': 0, 'threads': 0,
                            'host_available_bytes_min':psutil.virtual_memory().available,
                            'disk_free_bytes_min':shutil.disk_usage(args.state).free}
                    async def monitor():
                        def sample_process():
                            return (server.memory_info().rss, server.num_threads(),
                                    psutil.virtual_memory().available, shutil.disk_usage(args.state).free)
                        while True:
                            try:
                                rss, threads, available, free = await asyncio.to_thread(sample_process)
                            except psutil.Error as error:
                                result['measurement_errors'].append(type(error).__name__)
                                return
                            peak['rss_bytes'] = max(peak['rss_bytes'], rss)
                            peak['threads'] = max(peak['threads'], threads)
                            peak['host_available_bytes_min'] = min(peak['host_available_bytes_min'], available)
                            peak['disk_free_bytes_min'] = min(peak['disk_free_bytes_min'], free)
                            await asyncio.sleep(.1)
                    monitoring = asyncio.create_task(monitor())
                    phases = {}
                    created = await asyncio.gather(*(request('POST', '/orders/waiter-create', uid,
                        {'restaurant_id': 1, 'table_id': uid, 'items': [{'menu_item_id': i, 'quantity': 1} for i in (1,2,3)]},
                        f'{serial}-create-{uid}') for uid in range(1, count+1)))
                    phases['create'] = summary([r for r, _ in created])
                    async def flow(uid, order):
                        if order is None or 'id' not in order:
                            return None
                        oid = order['id']
                        added = await request('POST', f'/orders/{oid}/add-items', uid,
                            {'items': [{'menu_item_id': 1, 'quantity': 1}]}, f'{serial}-add-{uid}')
                        send_path = f'/orders/{oid}/send-to-kitchen'
                        if args.screen_mode == 'snapshot':
                            send_path += '?pos=true'
                        sent = await request('POST', send_path, uid, {}, f'{serial}-send-{uid}')
                        return added[0], sent[0]
                    flowed = await asyncio.gather(*(flow(uid, created[uid-1][1]) for uid in range(1, count+1)))
                    phases['add'] = summary([f[0] for f in flowed if f])
                    phases['send'] = summary([f[1] for f in flowed if f])
                    paths = ['/tables/?restaurant_id=1', '/orders/?restaurant_id=1&active_only=true&limit=300&include_items=true',
                             '/orders/?restaurant_id=1&ready_for_delivery=true&limit=300&include_items=true', '/orders/calls?restaurant_id=1']
                    if args.screen_mode == 'snapshot':
                        paths = ['/pos/state?restaurant_id=1']
                    reads = await asyncio.gather(*(request('GET', path, uid) for uid in range(1, count+1) for path in paths))
                    phases['screen_reads'] = summary([r for r, _ in reads])
                    async def pay(order, device):
                        if order is None or 'id' not in order:
                            return None
                        oid = order['id']
                        fresh, data = await request('GET', f'/orders/{oid}', pool_key=device)
                        if fresh['status'] != 200:
                            return None
                        return (await request('POST', f'/orders/{oid}/checkout', body={
                            'payment_method': 'cash', 'cash_amount': data['total'], 'print_receipt': True,
                            'expected_version': data['version']}, key=f'{serial}-pay-{oid}', pool_key=device))[0]
                    paid = await asyncio.gather(*(pay(data, device) for device, (_, data) in enumerate(created, 1)))
                    phases['checkout'] = summary([r for r in paid if r])
                    elapsed = perf_counter()-started
                    after = server.cpu_times()
                    monitoring.cancel()
                    await asyncio.gather(monitoring, return_exceptions=True)
                    row = {'waiters': count, 'repeat': repeat+1, 'phases': phases,
                           'elapsed_seconds': round(elapsed, 2), 'peak': peak,
                           'server_cpu_seconds': round(after.user+after.system-before.user-before.system, 3)}
                    result['rounds'].append(row)
                    (args.state/'results.json').write_text(json.dumps(result, indent=2), encoding='utf-8')
                    print(json.dumps({'finished': count, 'repeat': repeat+1, 'create_p95_ms': phases['create'].get('ms', {}).get('p95'), 'errors': len(result['errors'])}), flush=True)
                    if result['errors'] or result['measurement_errors']:
                        raise RuntimeError('Unexpected load result; preserved all evidence, no silent retry')
                finally:
                    (args.state/'requests.json').write_text(json.dumps(raw, indent=2), encoding='utf-8')
                    for socket in sockets:
                        await socket.close()
                    if consumers:
                        await asyncio.gather(*consumers, return_exceptions=True)
        # Let the real queue drain through the simulated physical transport.
        args.client_phase = 'queue_drain'
        drain_started = perf_counter()
        background_pending = None
        async with httpx.AsyncClient(base_url=base,trust_env=False,timeout=10) as background_probe:
            while perf_counter()-drain_started < 180:
                with sqlite3.connect(args.state/'acceptance_test.db') as db:
                    waiting = db.execute("SELECT COUNT(*) FROM print_jobs WHERE status != 'done'").fetchone()[0]
                if waiting == 0:
                    background=await background_probe.get('/acceptance/background-metrics',
                        headers={'X-Test-Secret':marker['secret']})
                    background.raise_for_status()
                    background_pending=background.json()['pending']
                    if background_pending == 0:
                        break
                await asyncio.sleep(.1)
        result['queue_drain_seconds'] = round(perf_counter()-drain_started, 3)
        result['queue_remaining_after_drain'] = waiting
        result['background_tasks_pending'] = background_pending
        result['pdf_files'] = len(list((args.state/'receipts/PDFs').rglob('*.pdf')))
        with sqlite3.connect(args.state/'acceptance_test.db') as db:
            result['integrity'] = db.execute('PRAGMA integrity_check').fetchall()
            result['foreign_key_errors'] = db.execute('PRAGMA foreign_key_check').fetchall()
            result['totals'] = dict(zip(('orders', 'paid', 'revenue', 'cash'), db.execute('SELECT COUNT(*),SUM(is_paid),SUM(total),SUM(cash_amount) FROM orders').fetchone()))
            result['portions'] = db.execute('SELECT SUM(quantity) FROM order_items').fetchone()[0]
            result['print_jobs'] = dict(db.execute('SELECT status,COUNT(*) FROM print_jobs GROUP BY status').fetchall())
            result['archives'] = db.execute('SELECT COUNT(*) FROM receipt_archives').fetchone()[0]
        expected = sum(args.counts)*args.repeats
        result['expected_orders'] = expected
        result['verified'] = (result['integrity'] == [('ok',)] and not result['foreign_key_errors']
            and result['totals'] == {'orders': expected, 'paid': expected, 'revenue': expected*60500, 'cash': expected*60500}
            and result['portions'] == expected*4 and result['print_jobs'] == {'done': expected*4} and result['archives'] == expected*4
            and result['pdf_files'] == expected and background_pending == 0)
        async with httpx.AsyncClient(base_url=base, trust_env=False, timeout=30) as status_client:
            health = await status_client.get('/health')
            health.raise_for_status()
            result['backup'] = health.json().get('backup')
            metrics=await status_client.get('/acceptance/print-metrics', headers={'X-Test-Secret':marker['secret']})
            metrics.raise_for_status()
            (args.state/'print_lifecycle.json').write_text(json.dumps(metrics.json(),indent=2),encoding='utf-8')
            network=await status_client.get('/acceptance/network-metrics',headers={'X-Test-Secret':marker['secret']})
            network.raise_for_status()
            network_data=network.json()
            (args.state/'network_receipts.json').write_text(json.dumps(network_data,indent=2),encoding='utf-8')
            if args.printer_mode=='loopback':
                result['network_receipts']=len(network_data['receipts'])
                result['verified']=bool(result['verified'] and len(network_data['receipts'])==expected*4
                    and all(row['bytes']>0 for row in network_data['receipts'])
                    and sorted(Counter(row['port'] for row in network_data['receipts']).values())==[expected]*4)
        if args.maintenance_interval < 3600:
            result['verified'] = bool(result['verified'] and result['backup']
                and result['backup']['last_success_at'] and not result['backup']['last_error'])
        (args.state/'results.json').write_text(json.dumps(result, indent=2), encoding='utf-8')
        (args.state/'requests.json').write_text(json.dumps(raw, indent=2), encoding='utf-8')
        if not result['verified']:
            raise RuntimeError('Persisted totals did not match; inspect results.json')


def run_client(args, process):
    """Include asynchronous transport callback failures in the acceptance result."""
    loop_errors = []
    completed = False

    async def execute():
        loop = asyncio.get_running_loop()

        def record_error(loop, context):
            error = context.get('exception')
            loop_errors.append({'message': context.get('message'),
                'exception_type': type(error).__name__ if error else None,
                'detail': str(error) if error else None,
                'phase': getattr(args, 'client_phase', 'client_shutdown'),
                'monotonic_seconds': perf_counter()})
            # Keep the original traceback visible; never suppress transport errors.
            loop.default_exception_handler(context)

        loop.set_exception_handler(record_error)
        await load(args, process)
        args.client_phase = 'client_shutdown'

    try:
        selected = getattr(args, 'client_loop', 'auto')
        # Only the socket-only measurement client changes runtime. The app server
        # keeps its normal loop (including Windows subprocess support). Counts
        # are bounded to 100: <=400 concurrent HTTP +100 WS <512 selector sockets.
        # This avoids Python 3.12 Proactor shutdown callback failures without
        # installing private hooks or swallowing a callback/HTTP exception.
        factory = asyncio.SelectorEventLoop if (selected == 'selector' or
            selected == 'auto' and sys.platform == 'win32') else None
        asyncio.run(execute(), loop_factory=factory)
        completed = True
    finally:
        (args.state/'client_loop_errors.json').write_text(
            json.dumps(loop_errors, indent=2), encoding='utf-8')
        result_path = args.state/'results.json'
        if result_path.exists():
            result = json.loads(result_path.read_text(encoding='utf-8'))
            result['client_event_loop_errors'] = loop_errors
            result['client_run_completed'] = completed
            result['verified'] = bool(result.get('verified') and completed and not loop_errors)
            result_path.write_text(json.dumps(result, indent=2), encoding='utf-8')
    if loop_errors:
        raise RuntimeError('Client event-loop errors occurred; preserved evidence, acceptance failed')


def main():
    args = options()
    if args.serve:
        serve(args)
        return
    args.state.mkdir(parents=True, exist_ok=True)
    if any(args.state.iterdir()):
        raise SystemExit('Refusing an existing/nonempty test state directory; choose a new test directory')
    (args.state/'load_marker.json').write_text(json.dumps({'kind': 'isolated_tcp_load', 'secret': secrets.token_hex(32)}), encoding='utf-8')
    log = (args.state/'server.log').open('w', encoding='utf-8')
    command = [sys.executable, '-B', str(Path(__file__).resolve()), '--serve',
               '--state', str(args.state), '--port', str(args.port),
               '--maintenance-interval', str(args.maintenance_interval),
               '--sqlite-pool-size', str(args.sqlite_pool_size),
               '--sqlite-max-overflow', str(args.sqlite_max_overflow)]
    command += ['--printer-mode',args.printer_mode]
    if args.profile:
        command.append('--profile')
    if args.protocol_trace:
        command.append('--protocol-trace')
    process = subprocess.Popen(command, cwd=str(ROOT), stdout=log, stderr=subprocess.STDOUT,
        creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
    try:
        run_client(args, process)
    finally:
        import httpx
        try:
            marker = json.loads((args.state/'load_marker.json').read_text(encoding='utf-8'))
            httpx.post(f'http://127.0.0.1:{args.port}/acceptance/shutdown',
                       headers={'X-Test-Secret': marker['secret']}, timeout=5, trust_env=False)
        except httpx.HTTPError:
            pass
        try:
            process.wait(timeout=15)
        except subprocess.TimeoutExpired:
            import psutil
            # Only children of the process created above, with this exact test state.
            for child in psutil.Process(process.pid).children(recursive=True):
                command = child.cmdline()
                if '--state' in command and command[command.index('--state')+1] == str(args.state):
                    child.terminate()
            process.kill()
            process.wait(timeout=10)
        log.close()


if __name__ == '__main__':
    main()
