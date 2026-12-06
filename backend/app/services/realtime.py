"""Request-scoped ws operations. HTTP dependencies are resolved by the router."""
import json
import asyncio
from fastapi.responses import StreamingResponse
from fastapi.security import HTTPAuthorizationCredentials
from datetime import datetime, timezone
from typing import Optional
from fastapi import WebSocket, WebSocketDisconnect
from sqlalchemy import select
from app.core.database import async_session_factory
from app.models.user import User
from app.models.table import Table
from app.websockets.manager import manager
from app.services.ws_support import (
    HTTP_EVENT_AUTH_SECONDS,
    HttpEventSocket,
    authenticate_ws_token,
)


class RealtimeService:
    async def http_staff_events(self, restaurant_id: int, credentials: HTTPAuthorizationCredentials=None):
        user = await authenticate_ws_token(credentials.credentials)
        if user is None:
            from fastapi import HTTPException
            raise HTTPException(401, 'Sessiya yaroqsiz. Qaytadan kiring.')
        if user.role.value != 'developer' and user.restaurant_id != restaurant_id:
            from fastapi import HTTPException
            raise HTTPException(403, 'Bu restoran uchun ruxsat yo‘q.')

        async def stream():
            socket = HttpEventSocket()
            try:
                await manager.connect(socket, restaurant_id, user_id=user.id,
                    role=user.role.value, username=user.username)
                # Flush the initial response through buffering intermediaries.
                yield ':' + ' ' * 2048 + '\n\n'
                last_auth = asyncio.get_running_loop().time()
                while not socket.closed:
                    current = asyncio.get_running_loop().time()
                    if current-last_auth >= HTTP_EVENT_AUTH_SECONDS:
                        verified = await authenticate_ws_token(credentials.credentials)
                        if verified is None or (verified.role.value != 'developer' and verified.restaurant_id != restaurant_id):
                            yield 'data: ' + json.dumps({'type':'session_revoked','user_id':user.id}) + '\n\n'
                            return
                        last_auth = current
                    manager.update_heartbeat(socket)
                    try:
                        message = await asyncio.wait_for(socket.events.get(), timeout=15)
                        yield 'data: ' + message + '\n\n'
                    except asyncio.TimeoutError:
                        yield ': keepalive\n\n'
            finally:
                await manager.disconnect(socket)
        return StreamingResponse(stream(), media_type='text/event-stream', headers={
            'Cache-Control':'no-store, no-transform', 'X-Accel-Buffering':'no',
            'Content-Encoding':'identity',
        })

    async def websocket_endpoint(
        self,
        websocket: WebSocket,
        restaurant_id: int,
        token: Optional[str] = None,
        table_id: Optional[int] = None,
        qr_token: Optional[str] = None,
    ):
        """
        Real-time WebSocket ulanish nuqtasi:
        - Xodimlar (Ofitsiant, Oshpaz, Admin): ?token=<JWT_TOKEN>
        - Mijozlar (Stoldagi QR orqali): ?table_id=<TABLE_ID>&qr_token=<QR_TOKEN>
        """
        user: Optional[User] = None
        role = "guest"
        user_id = None
        username = None

        has_token = token is not None and token.strip() != ""

        # A close before accept becomes an opaque HTTP 403/1006 in a browser.
        # Accept rejected handshakes only to send a close code; never register them.
        if has_token:
            user = await authenticate_ws_token(token)
            # 1. Token berilgan, lekin yaroqsiz yoki muddati o'tgan bo'lsa guest sifatida ulama — 4401 kodi bilan yop.
            if not user:
                await websocket.accept()
                await websocket.close(code=4401)
                return

            user_role_str = user.role.value if hasattr(user.role, "value") else str(user.role)
            is_dev = user_role_str == "developer"

            # 2. Xodim tokeni uchun user.restaurant_id yo'ldagi restaurant_id ga teng bo'lishi shart (developer istisno); bo'lmasa 4403 bilan yop.
            if not is_dev and user.restaurant_id != restaurant_id:
                await websocket.accept()
                await websocket.close(code=4403)
                return

            role = user_role_str
            user_id = user.id
            username = user.username
        else:
            # Token umuman yo'q bo'lsa faqat guest (mijoz) rejimi.
            # 3. Guest uchun table_id majburiy va shu restoranga tegishli stol bo'lishi kerak (bazada tekshir); aks holda 4403.
            if not table_id or not qr_token or len(qr_token) > 200:
                await websocket.accept()
                await websocket.close(code=4403)
                return

            async with async_session_factory() as session:
                result = await session.execute(
                    select(Table.id).where(
                        Table.id == table_id,
                        Table.restaurant_id == restaurant_id,
                        Table.qr_token == qr_token,
                        Table.is_active == True,
                    )
                )
                table_row = result.scalar_one_or_none()
                if not table_row:
                    await websocket.accept()
                    await websocket.close(code=4403)
                    return

            role = "guest"
            user_id = None
            username = None

        # Ulanishni qabul qilish
        await manager.connect(
            websocket=websocket,
            restaurant_id=restaurant_id,
            user_id=user_id,
            role=role,
            table_id=table_id,
            username=username,
        )

        try:
            while True:
                # Mijozdan xabar kutish (keepalive ping/pong yoki buyruqlar)
                message_text = await websocket.receive_text()
                if has_token and not await authenticate_ws_token(token):
                    await websocket.close(code=4401)
                    raise WebSocketDisconnect(4401)
                manager.update_heartbeat(websocket)
                try:
                    data = json.loads(message_text)
                    msg_type = data.get("type", "message")

                    if msg_type == "ping":
                        await manager.send_personal_message(
                            {
                                "type": "pong",
                                "timestamp": datetime.now(timezone.utc).isoformat(),
                            },
                            websocket,
                        )
                    elif msg_type == "pong":
                        manager.update_heartbeat(websocket)
                    elif msg_type == "status_check":
                        from app.core import cluster
                        online_info = await cluster.online_counts(restaurant_id)
                        await manager.send_personal_message(
                            {
                                "type": "online_stats",
                                "stats": online_info,
                            },
                            websocket,
                        )
                except json.JSONDecodeError:
                    if message_text == "ping":
                        await websocket.send_text("pong")
                    elif message_text == "pong":
                        manager.update_heartbeat(websocket)
        except WebSocketDisconnect:
            await manager.disconnect(websocket)
        except Exception:
            await manager.disconnect(websocket)

    async def get_online_staff(self, restaurant_id: int):
        """Restorandagi joriy onlayn ulanishlar sonini qaytaradi"""
        from app.core import cluster
        stats = await cluster.online_counts(restaurant_id)
        return {"restaurant_id": restaurant_id, "online": stats}
