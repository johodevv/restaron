import json
import asyncio
from fastapi.responses import StreamingResponse
from fastapi.security import HTTPAuthorizationCredentials
from app.core.security import security
from datetime import datetime, timezone
from typing import Optional
from fastapi import APIRouter, WebSocket, WebSocketDisconnect, Query, Depends
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

from app.core.database import get_db, async_session_factory
from app.core.security import decode_token, session_is_valid
from app.models.user import User
from app.models.table import Table
from app.websockets.manager import manager


from app.services.ws_support import (
    HTTP_EVENT_AUTH_SECONDS,
    HttpEventSocket,
    authenticate_ws_token,
)
from app.services.realtime import RealtimeService

router = APIRouter(prefix="/ws", tags=["⚡ WebSocket"])


@router.get('/events/{restaurant_id}')
async def http_staff_events(restaurant_id: int, credentials: HTTPAuthorizationCredentials = Depends(security)):
    # Authenticate in a short independent DB session, never hold a connection
    # or SQLite transaction open for the lifetime of the HTTP stream.
    return await RealtimeService().http_staff_events(restaurant_id=restaurant_id, credentials=credentials)


@router.websocket("/{restaurant_id}")
async def websocket_endpoint(
    websocket: WebSocket,
    restaurant_id: int,
    token: Optional[str] = Query(None),
    table_id: Optional[int] = Query(None),
    qr_token: Optional[str] = Query(None),
):
    """
    Real-time WebSocket ulanish nuqtasi:
    - Xodimlar (Ofitsiant, Oshpaz, Admin): ?token=<JWT_TOKEN>
    - Mijozlar (Stoldagi QR orqali): ?table_id=<TABLE_ID>&qr_token=<QR_TOKEN>
    """
    return await RealtimeService().websocket_endpoint(
        websocket=websocket,
        restaurant_id=restaurant_id,
        token=token,
        table_id=table_id,
        qr_token=qr_token,
    )


@router.get("/online/{restaurant_id}", summary="Onlayn xodimlar soni")
async def get_online_staff(restaurant_id: int):
    """Restorandagi joriy onlayn ulanishlar sonini qaytaradi"""
    return await RealtimeService().get_online_staff(restaurant_id=restaurant_id)
