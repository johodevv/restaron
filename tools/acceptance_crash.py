"""Stop an isolated test server immediately before/after a kitchen or checkout commit.

No live database, physical printing, Windows service or production process is used.
"""
import argparse
import asyncio
from contextvars import ContextVar
import json
import os
from pathlib import Path
import secrets
import sqlite3
import subprocess
import sys
import time
from acceptance_load import ROOT, environment, seed, isolate_maintenance


def serve(state, port):
    marker = json.loads((state/'crash-marker.json').read_text())
    assert marker['kind'] == 'isolated_checkout_crash'
    environment(state, marker['secret'])
    isolate_maintenance(state)
    if not (state/'acceptance_test.db').exists():
        asyncio.run(seed())
    from app.main import app
    from app.core.database import engine
    from sqlalchemy import event
    from sqlalchemy.orm import Session
    import app.core.printer_service as printers
    import uvicorn
    from fastapi import Request, Header, HTTPException
    mode = ContextVar('isolated_crash_mode', default='')
    async def simulated_print(**kwargs):
        return {'success':True}
    printers.async_print_to_windows_printer = simulated_print
    @app.middleware('http')
    async def inject(request: Request, call_next):
        flag = request.headers.get('X-Test-Crash', '')
        if flag:
            if (request.headers.get('X-Test-Secret') != marker['secret'] or
                    flag not in ('before','after') or not request.url.path.endswith('/' + marker['operation'])):
                from fastapi.responses import JSONResponse
                return JSONResponse(status_code=403,content={'detail':'Invalid isolated crash request'})
        token = mode.set(flag)
        try:
            return await call_next(request)
        finally:
            mode.reset(token)
    @event.listens_for(Session,'before_commit')
    def before(session):
        if session.bind is engine.sync_engine and mode.get() == 'before':
            os._exit(91)
    @event.listens_for(Session,'after_commit')
    def after(session):
        if session.bind is engine.sync_engine and mode.get() == 'after':
            os._exit(92)
    # Register before the SPA wildcard without changing the actual API/lifespan.
    app.router.routes = [r for r in app.router.routes if getattr(r,'path',None) not in ('/','/{full_path:path}')]
    @app.get('/acceptance/metadata')
    async def metadata():
        return {'isolated':True, 'physical_printing':False,'run_id':marker['run_id']}
    @app.post('/acceptance/shutdown')
    async def shutdown(x_test_secret: str = Header('')):
        if x_test_secret != marker['secret']: raise HTTPException(403)
        server.should_exit = True
        return {'stopping':True}
    server = uvicorn.Server(uvicorn.Config(app,host='127.0.0.1',port=port,log_level='warning',access_log=False))
    server.run()


def inventory(state):
    with sqlite3.connect(state/'acceptance_test.db') as db:
        assert db.execute('PRAGMA integrity_check').fetchone()[0] == 'ok'
        assert not db.execute('PRAGMA foreign_key_check').fetchall()
        return {'orders':db.execute('SELECT COUNT(*),SUM(is_paid),SUM(total),SUM(cash_amount) FROM orders').fetchone(),
                'receipts':db.execute('SELECT COUNT(*) FROM receipt_archives').fetchone()[0],
                'jobs':db.execute('SELECT COUNT(*) FROM print_jobs').fetchone()[0],
                'done':db.execute("SELECT COUNT(*) FROM print_jobs WHERE status='done'").fetchone()[0],
                'responses':db.execute('SELECT COUNT(*) FROM idempotency_keys WHERE status_code=200').fetchone()[0]}


def run_case(state, port, phase, operation):
    import httpx
    state.mkdir(parents=True,exist_ok=False)
    marker={'kind':'isolated_checkout_crash','secret':secrets.token_hex(32),'run_id':secrets.token_hex(16),'operation':operation}
    (state/'crash-marker.json').write_text(json.dumps(marker))
    process = None
    log=(state/'server.log').open('w',encoding='utf-8')
    client=httpx.Client(base_url=f'http://127.0.0.1:{port}',timeout=20,trust_env=False)
    def start():
        nonlocal process
        process=subprocess.Popen([sys.executable,'-B',str(Path(__file__).resolve()),'--serve',
            '--state',str(state),'--port',str(port)],cwd=ROOT,stdout=log,stderr=subprocess.STDOUT,
            creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
        deadline=time.monotonic()+40
        while time.monotonic()<deadline:
            if process.poll() is not None: raise RuntimeError('Test server exited before readiness')
            try:
                response=client.get('/acceptance/metadata')
                if response.status_code==200:
                    assert response.json()=={'isolated':True,'physical_printing':False,'run_id':marker['run_id']}
                    return
            except httpx.HTTPError:
                pass
            time.sleep(.1)
        raise RuntimeError('Isolated crash server did not become ready')
    def auth(username):
        response=client.post('/api/v1/auth/login',json={'username':username,'password':'IsolatedLoad2026!'})
        assert response.status_code==200,response.text
        return {'Authorization':'Bearer '+response.json()['access_token']}
    try:
        start()
        waiter,admin=auth('load_waiter_1'),auth('load_admin')
        created=client.post('/api/v1/orders/waiter-create',headers=waiter,json={'restaurant_id':1,'table_id':1,
            'items':[{'menu_item_id':i,'quantity':1} for i in (1,2,3)]})
        assert created.status_code==201,created.text
        oid=created.json()['id']
        path=f'/api/v1/orders/{oid}/{operation}'
        if operation == 'checkout':
            sent=client.post(f'/api/v1/orders/{oid}/send-to-kitchen',headers=waiter,json={})
            assert sent.status_code==200,sent.text
            deadline=time.monotonic()+30
            while inventory(state)['done'] != 3 and time.monotonic()<deadline: time.sleep(.1)
            initial_jobs, expected_jobs = 3, 4
            expected_order = (1,1,49500,49500)
            payload={'payment_method':'cash','cash_amount':49500,'print_receipt':True}
            headers={**admin,'Idempotency-Key':'crash-replay-checkout'}
        else:
            initial_jobs, expected_jobs = 0, 3
            expected_order = (1,0,49500,0)
            payload={}
            headers={**waiter,'Idempotency-Key':'crash-replay-kitchen'}
        baseline=inventory(state)
        assert baseline['orders']==(1,0,49500,0) and baseline['jobs']==baseline['done']==baseline['receipts']==initial_jobs,baseline
        try:
            response=client.post(path,json=payload,
                headers={**headers,'X-Test-Crash':phase,'X-Test-Secret':marker['secret']})
            raise AssertionError(f'Expected deliberate process death, received {response.status_code}')
        except httpx.TransportError:
            pass
        process.wait(timeout=10)
        assert process.returncode==(91 if phase=='before' else 92),process.returncode
        interrupted=inventory(state)
        if phase=='before':
            assert interrupted==baseline,(interrupted,baseline)
        else:
            assert interrupted['orders']==expected_order and interrupted['jobs']==interrupted['receipts']==expected_jobs,interrupted
        start()
        replay=client.post(path,json=payload,headers=headers)
        assert replay.status_code==200,replay.text
        repeat=client.post(path,json=payload,headers=headers)
        assert repeat.status_code==200 and repeat.json()==replay.json()
        deadline=time.monotonic()+30
        while inventory(state)['done'] != expected_jobs and time.monotonic()<deadline: time.sleep(.1)
        final=inventory(state)
        assert final['orders']==expected_order and final['jobs']==final['done']==final['receipts']==expected_jobs,final
        result={'phase':phase,'operation':operation,'before':baseline,'interrupted':interrupted,'after_replay':final,'verified':True,
                'expected_process_exit':91 if phase=='before' else 92,'physical_printing':False}
        (state/'results.json').write_text(json.dumps(result,indent=2))
        print(json.dumps(result),flush=True)
    finally:
        if process is not None and process.poll() is None:
            try: client.post('/acceptance/shutdown',headers={'X-Test-Secret':marker['secret']})
            except httpx.HTTPError: pass
            try: process.wait(timeout=15)
            except subprocess.TimeoutExpired:
                import psutil
                for child in psutil.Process(process.pid).children(recursive=True):
                    command=child.cmdline()
                    if '--state' in command and command[command.index('--state')+1]==str(state): child.terminate()
                process.kill();process.wait(timeout=10)
        client.close();log.close()


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--state',required=True);parser.add_argument('--port',type=int,default=18088)
    parser.add_argument('--operation', choices=['checkout', 'send-to-kitchen'], default='checkout')
    parser.add_argument('--serve',action='store_true');args=parser.parse_args()
    state=Path(args.state).resolve()
    if not state.is_relative_to(ROOT/'scratch') or 'test' not in state.name:
        parser.error('Use a new isolated test directory under project/scratch')
    if args.serve: serve(state,args.port)
    else:
        if state.exists(): parser.error('Refusing an existing state directory')
        for phase in ('before','after'): run_case(state/('test_'+phase),args.port,phase,args.operation)


if __name__=='__main__': main()
