import asyncio
from unittest.mock import AsyncMock

import pytest
from sqlalchemy import select, func
from test_audit_regressions import env
from app.core.database import AsyncSessionLocal, engine
from app.models.debt import Debt
from app.models.audit_log import AuditLog

pytestmark = pytest.mark.anyio


async def test_manual_debt_replay_is_durable_and_distinct_operations_stay_distinct(env):
    rid, req, _ = env
    body = dict(restaurant_id=rid, customer_name='Isolated customer',
                customer_phone='+998900000001', amount=10000)
    responses = await asyncio.gather(*(req('POST','/debts/',body,key='same-debt') for _ in range(20)))
    assert all(r.status_code == 201 for r in responses), [r.text for r in responses]
    assert len({r.json()['id'] for r in responses}) == 1
    await engine.dispose()  # cached response must survive a fresh connection pool
    assert (await req('POST','/debts/',body,key='same-debt')).json() == responses[0].json()
    assert (await req('POST','/debts/',{**body,'amount':20000},key='same-debt')).status_code==409
    distinct = await asyncio.gather(*(req('POST','/debts/',body,key=f'debt-{i}') for i in range(20)))
    assert len({r.json()['id'] for r in distinct}) == 20
    async with AsyncSessionLocal() as db:
        assert await db.scalar(select(func.count(Debt.id))) == 21
        assert await db.scalar(select(func.sum(Debt.amount))) == 210000
        assert await db.scalar(select(func.count(AuditLog.id)).where(AuditLog.action=='debt_created')) == 21


async def test_debt_and_idempotency_reservation_roll_back_if_audit_fails(env, monkeypatch):
    from app.core import audit
    rid, req, _ = env
    body=dict(restaurant_id=rid, customer_name='Audit rollback',customer_phone='+998900000001',amount=10000)
    original = audit.log_audit_event
    monkeypatch.setattr(audit,'log_audit_event',AsyncMock(return_value=None))
    assert (await req('POST','/debts/',body,key='failed-debt')).status_code==503
    async with AsyncSessionLocal() as db:
        assert await db.scalar(select(func.count(Debt.id))) == 0
    monkeypatch.setattr(audit,'log_audit_event',original)
    assert (await req('POST','/debts/',body,key='failed-debt')).status_code==201


async def test_stale_absolute_quantity_cannot_overwrite_newer_additions(env):
    _, req, create = env
    old=await create()
    path=f"/orders/{old['id']}/items/{old['items'][0]['id']}"
    changed=await req('PATCH',path+'/delta',{'delta':5},key='add-five')
    assert changed.status_code==200 and changed.json()['items'][0]['quantity']==6
    stale=await req('PATCH',path+'/quantity',{'quantity':1,'expected_version':old['version']})
    assert stale.status_code==409
    assert (await req('GET',f"/orders/{old['id']}")).json()['items'][0]['quantity']==6
    for body in ({'quantity':1}, {'quantity':1,'expected_version':changed.json()['version'],'typo':True}):
        assert (await req('PATCH',path+'/quantity',body)).status_code==422
    current=await req('PATCH',path+'/quantity',{'quantity':2,'expected_version':changed.json()['version']})
    assert current.status_code==200 and current.json()['items'][0]['quantity']==2


async def test_parallel_absolute_replacements_accept_only_one_snapshot(env):
    _, req, create = env
    order=await create()
    path=f"/orders/{order['id']}/items/{order['items'][0]['id']}/quantity"
    responses=await asyncio.gather(*(req('PATCH',path,{'quantity':i+2,
        'expected_version':order['version']}) for i in range(20)))
    assert sum(r.status_code==200 for r in responses)==1
    assert sum(r.status_code==409 for r in responses)==19
    accepted=next(r.json() for r in responses if r.status_code==200)
    assert (await req('GET',f"/orders/{order['id']}")).json()['items']==accepted['items']
