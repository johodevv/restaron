import json
import asyncio
from typing import Optional
from sqlalchemy import select
from app.core.database import async_session_factory
from app.core.security import decode_token, session_is_valid
from app.models.user import User

"""
WebSocket router — Real-time ulanish va kanallar
"""


HTTP_EVENT_AUTH_SECONDS = 20


class HttpEventSocket:
    """Bounded adapter: the same authenticated staff routing as WebSocket."""
    def __init__(self):
        self.events = asyncio.Queue(maxsize=128)
        self.closed = False

    async def accept(self):
        pass

    async def send_text(self, message):
        if self.closed:
            raise ConnectionError('HTTP event stream closed')
        self.events.put_nowait(message)

    async def send_json(self, message):
        await self.send_text(json.dumps(message, ensure_ascii=False, separators=(',', ':')))

    async def close(self, code=1000):
        self.closed = True


async def authenticate_ws_token(token: str) -> Optional[User]:
    """Token orqali foydalanuvchini aniqlash va rol mosligini tekshirish"""
    try:
        payload = decode_token(token)
        user_id = payload.get("sub")
        token_role = payload.get("role")
        if not user_id:
            return None

        async with async_session_factory() as session:
            result = await session.execute(select(User).where(User.id == int(user_id)))
            user = result.scalar_one_or_none()
            if user and user.is_active:
                if not await session_is_valid(session, payload, user):
                    return None
                user_role_str = user.role.value if hasattr(user.role, "value") else str(user.role)
                if token_role and token_role != user_role_str:
                    return None
                if user_role_str in ('waiter', 'chef', 'cashier') and not user.is_approved:
                    return None
                return user
    except Exception:
        return None
    return None
