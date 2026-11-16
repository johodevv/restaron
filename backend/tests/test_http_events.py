import asyncio,json
from types import SimpleNamespace
from unittest.mock import AsyncMock
import pytest
from fastapi import HTTPException
from fastapi.security import HTTPAuthorizationCredentials
import importlib
ws=importlib.import_module('app.routers.ws')
realtime=importlib.import_module('app.services.realtime')
from app.models.user import UserRole

pytestmark=pytest.mark.anyio

@pytest.mark.parametrize('role',[UserRole.WAITER,UserRole.ADMIN])
async def test_http_stream_uses_same_staff_routing_and_cleans_up(monkeypatch,role):
    user=SimpleNamespace(id=801,restaurant_id=991,role=role,username='event-test')
    monkeypatch.setattr(realtime,'authenticate_ws_token',AsyncMock(return_value=user))
    response=await ws.http_staff_events(991,HTTPAuthorizationCredentials(scheme='Bearer',credentials='test'))
    assert response.headers['content-encoding']=='identity'
    iterator=response.body_iterator
    try:
        assert (await anext(iterator)).startswith(':')
        welcome=await asyncio.wait_for(anext(iterator),2)
        assert json.loads(welcome.removeprefix('data: '))['type']=='connection_established'
        await ws.manager.broadcast_to_restaurant(992,{'type':'wrong_tenant'})
        if role == UserRole.WAITER:
            await ws.manager.broadcast_to_roles(991,['chef'],{'type':'wrong_role'})
        await ws.manager.send_to_user(991,802,{'type':'wrong_user'})
        await ws.manager.broadcast_to_restaurant(991,{'type':'order_updated','order_id':123})
        message=await asyncio.wait_for(anext(iterator),2)
        assert json.loads(message.removeprefix('data: '))=={'type':'order_updated','order_id':123}
    finally:await iterator.aclose()
    assert not any(meta['restaurant_id']==991 for meta in ws.manager._connection_meta.values())


async def test_http_stream_rejects_invalid_token_and_foreign_tenant(monkeypatch):
    credentials=HTTPAuthorizationCredentials(scheme='Bearer',credentials='test')
    monkeypatch.setattr(realtime,'authenticate_ws_token',AsyncMock(return_value=None))
    with pytest.raises(HTTPException) as error:await ws.http_staff_events(991,credentials)
    assert error.value.status_code==401
    monkeypatch.setattr(realtime,'authenticate_ws_token',AsyncMock(return_value=SimpleNamespace(role=UserRole.WAITER,restaurant_id=992)))
    with pytest.raises(HTTPException) as error:await ws.http_staff_events(991,credentials)
    assert error.value.status_code==403


async def test_http_stream_revokes_an_existing_session_and_cleans_up(monkeypatch):
    user=SimpleNamespace(id=801,restaurant_id=991,role=UserRole.WAITER,username='event-test')
    authenticate=AsyncMock(return_value=user)
    monkeypatch.setattr(realtime,'authenticate_ws_token',authenticate)
    response=await ws.http_staff_events(991,HTTPAuthorizationCredentials(scheme='Bearer',credentials='test'))
    iterator=response.body_iterator
    try:
        await anext(iterator)  # initial padding
        await anext(iterator)  # authenticated welcome
        authenticate.return_value=None
        monkeypatch.setattr(realtime,'HTTP_EVENT_AUTH_SECONDS',0)
        event=json.loads((await anext(iterator)).removeprefix('data: '))
        assert event=={'type':'session_revoked','user_id':801}
        with pytest.raises(StopAsyncIteration):await anext(iterator)
    finally:await iterator.aclose()
    assert not any(meta['restaurant_id']==991 for meta in ws.manager._connection_meta.values())


async def test_http_adapter_bounds_slow_consumer_memory():
    socket=ws.HttpEventSocket()
    for index in range(128):await socket.send_json({'index':index})
    with pytest.raises(asyncio.QueueFull):await socket.send_text('overflow')
    await socket.close()
    with pytest.raises(ConnectionError):await socket.send_text('after close')
