"""
WebSocket Connection Manager — Real-time xabarlar va bildirishnomalar boshqaruvi
"""
import asyncio
import functools
import time
import json
from datetime import datetime, timezone
from typing import Dict, Set, Optional, List, Any
from fastapi import WebSocket
from fastapi.encoders import jsonable_encoder


def _fanout(method):
    """P5: deliver here, then hand the same call to every other server process over Redis."""
    @functools.wraps(method)
    async def wrapper(self, *args, _from_bus=False, **kwargs):
        result = await method(self, *args, **kwargs)
        if not _from_bus:
            from app.core import cluster
            if cluster.enabled():
                await cluster.publish('ws', {'op': method.__name__, 'args': jsonable_encoder(list(args)),
                                             'kwargs': jsonable_encoder(kwargs)})
        return result
    return wrapper


class ConnectionManager:
    def __init__(self):
        # restaurant_id -> Set[WebSocket]
        self._restaurant_connections: Dict[int, Set[WebSocket]] = {}
        # websocket -> metadata dict
        self._connection_meta: Dict[WebSocket, Dict[str, Any]] = {}
        self._lock = asyncio.Lock()
        self._heartbeat_task: Optional[asyncio.Task] = None
        self._running = False
        self._outgoing = {}
        self._senders = {}
        self._socket_loops = {}
        self._closing = set()
        self._close_tasks = set()

    def update_heartbeat(self, websocket: WebSocket):
        """Mijozdan faollik (ping/pong) kelganda oxirgi ko'ringan vaqtni yangilash"""
        if websocket in self._connection_meta:
            self._connection_meta[websocket]["last_seen"] = time.time()

    async def connect(
        self,
        websocket: WebSocket,
        restaurant_id: int,
        user_id: Optional[int] = None,
        role: Optional[str] = None,
        table_id: Optional[int] = None,
        username: Optional[str] = None,
    ):
        """Yangi ulanishni qabul qilish va saqlash"""
        await websocket.accept()

        async with self._lock:
            if restaurant_id not in self._restaurant_connections:
                self._restaurant_connections[restaurant_id] = set()
            self._restaurant_connections[restaurant_id].add(websocket)

            self._connection_meta[websocket] = {
                "restaurant_id": restaurant_id,
                "user_id": user_id,
                "role": role.lower() if role else "guest",
                "table_id": table_id,
                "username": username,
                "connected_at": datetime.now(timezone.utc).isoformat(),
                "last_seen": time.time(),
            }

        # Welcome xabari yuborish
        await self.send_personal_message(
            {
                "type": "connection_established",
                "status": "connected",
                "restaurant_id": restaurant_id,
                "role": role or "guest",
                "user_id": user_id,
                "table_id": table_id,
                "timestamp": datetime.now(timezone.utc).isoformat(),
            },
            websocket,
        )
        if websocket in self._connection_meta:
            queue = asyncio.Queue(maxsize=256)
            self._outgoing[websocket] = queue
            self._socket_loops[websocket] = asyncio.get_running_loop()
            self._senders[websocket] = asyncio.create_task(self._sender(websocket, queue))
        from app.core import cluster
        cluster.online_changed()

    async def _sender(self, websocket, queue):
        try:
            while True:
                message = await queue.get()
                try:
                    await asyncio.wait_for(websocket.send_text(message), timeout=2.0)
                except Exception:
                    await self.disconnect(websocket)
                    try:
                        await asyncio.wait_for(websocket.close(code=1013), timeout=1)
                    except Exception:
                        pass
                    return
                finally:
                    queue.task_done()
        except asyncio.CancelledError:
            pass

    async def drain(self):
        """Wait for queued events during verification or graceful shutdown."""
        await asyncio.wait_for(asyncio.gather(*(q.join() for q in list(self._outgoing.values()))), 3)

    def _enqueue(self, websocket, message):
        queue = self._outgoing.get(websocket)
        if queue is None or websocket in self._closing:
            return
        try:
            queue.put_nowait(message)
        except asyncio.QueueFull:
            self._closing.add(websocket)
            task = asyncio.create_task(self._close_lagging(websocket))
            self._close_tasks.add(task)
            task.add_done_callback(self._close_tasks.discard)

    async def _close_lagging(self, websocket):
        try:
            await self.disconnect(websocket)
            await asyncio.wait_for(websocket.close(code=1013), timeout=1)
        except Exception:
            pass
        finally:
            self._closing.discard(websocket)

    async def disconnect(self, websocket: WebSocket):
        """Ulanish uzilganda tozalash"""
        queue = self._outgoing.pop(websocket, None)
        task = self._senders.pop(websocket, None)
        owner = self._socket_loops.pop(websocket, None)
        if task and task is not asyncio.current_task():
            if owner and owner is not asyncio.get_running_loop():
                owner.call_soon_threadsafe(task.cancel)
            else:
                task.cancel()
        if queue:
            while not queue.empty():
                queue.get_nowait()
                queue.task_done()
        async with self._lock:
            meta = self._connection_meta.pop(websocket, None)
            if meta:
                restaurant_id = meta.get("restaurant_id")
                if restaurant_id and restaurant_id in self._restaurant_connections:
                    self._restaurant_connections[restaurant_id].discard(websocket)
                    if not self._restaurant_connections[restaurant_id]:
                        del self._restaurant_connections[restaurant_id]
        if meta:
            from app.core import cluster
            cluster.online_changed()

    async def _send_with_timeout(self, websocket: WebSocket, message: dict, timeout: float = 2.0, encoded: bool = False) -> bool:
        """Bitta mijozga timeout (2.0s) bilan xabar yuborish.
        Timeout yoki xatolik bo'lsa ulanishni uzib, ro'yxatdan olib tashlaydi.
        """
        try:
            await asyncio.wait_for(websocket.send_json(message if encoded else jsonable_encoder(message)), timeout=timeout)
            return True
        except Exception:
            try:
                await websocket.close(code=1000)
            except Exception:
                pass
            await self.disconnect(websocket)
            return False

    async def send_personal_message(self, message: dict, websocket: WebSocket) -> bool:
        """Bitta mijozga xabar yuborish"""
        if websocket in self._outgoing:
            await self._broadcast_to_sockets([websocket], message)
            return True
        return await self._send_with_timeout(websocket, message, timeout=2.0)

    async def _broadcast_to_sockets(self, target_sockets: List[WebSocket], message: dict, *, table_payload=False):
        """Enqueue one serialized event in each socket's bounded FIFO."""
        if not target_sockets:
            return
        if message.get('type') in ('order_updated', 'new_order') and isinstance(message.get('order'), dict):
            message = dict(message)
            message.setdefault('table_id', message['order'].get('table_id'))
            message.setdefault('order_id', message['order'].get('id'))
        audience = None if table_payload else await self._order_audience(message)
        encoded = jsonable_encoder(message)
        serialized = json.dumps(encoded, ensure_ascii=False, separators=(',', ':'))
        # Hall/KDS refresh signals contain no customer, item, payment or receipt payload.
        minimal = {key: encoded[key] for key in ('type', 'order_id', 'table_id',
            'table_number', 'status', 'new_status', 'old_status', 'version') if key in encoded}
        minimal_serialized = json.dumps(minimal, ensure_ascii=False, separators=(',', ':'))
        fallback = []
        for ws in target_sockets:
            meta = self._connection_meta.get(ws, {})
            private = audience is not None
            full = not private or (meta.get('restaurant_id') == audience[0] and (
                meta.get('role') in ('admin', 'cashier', 'developer') or (
                    meta.get('role') == 'waiter' and audience[2]
                    and audience[1] in (None, meta.get('user_id')))))
            payload, wire = (encoded, serialized) if full else (minimal, minimal_serialized)
            queue = self._outgoing.get(ws)
            if queue is None:
                fallback.append(self._send_with_timeout(ws, payload, timeout=2.0, encoded=True))
                continue
            owner = self._socket_loops.get(ws)
            if owner and owner is not asyncio.get_running_loop():
                owner.call_soon_threadsafe(self._enqueue, ws, wire)
            else:
                self._enqueue(ws, wire)
        if fallback:
            await asyncio.gather(*fallback, return_exceptions=True)

    async def _order_audience(self, message):
        """One ownership lookup per partial event, never one query per recipient.

        Full snapshots come from the committed handler response. Missing/deleted
        orders fail closed. This policy applies to WS and the HTTP adapter alike.
        Chefs refresh their authorized KDS rather than receiving financial data.
        """
        kind = message.get('type', '')
        if not (kind.startswith('order_') or kind in ('new_order', 'kitchen_ticket')):
            return None
        snapshot = message.get('order')
        if isinstance(snapshot, dict) and 'restaurant_id' in snapshot and 'waiter_id' in snapshot:
            return snapshot['restaurant_id'], snapshot['waiter_id'], True
        identity = message.get('order_id')
        if identity is None:
            return None
        from sqlalchemy import select
        from app.core.database import async_session_factory
        from app.models.order import Order
        async with async_session_factory() as db:
            row = (await db.execute(select(Order.restaurant_id, Order.waiter_id)
                .where(Order.id == identity))).one_or_none()
        return (row[0], row[1], True) if row else (None, None, False)

    @_fanout
    async def disconnect_user(self, user_id):
        """Drop queued private events immediately after a role/logout revocation commits."""
        sockets = [ws for ws, meta in list(self._connection_meta.items())
                   if meta.get('user_id') == user_id]
        for ws in sockets:
            await self.disconnect(ws)
            try:
                await asyncio.wait_for(ws.close(code=4401), 1)
            except Exception:
                pass

    @_fanout
    async def send_to_user(self, restaurant_id: int, user_id: int, message: dict):
        """Muayyan foydalanuvchiga (ofitsiant, oshpaz, admin) yuborish"""
        target_sockets: List[WebSocket] = []
        async with self._lock:
            connections = list(self._restaurant_connections.get(restaurant_id, set()))
            for ws in connections:
                meta = self._connection_meta.get(ws, {})
                if meta.get("user_id") == user_id:
                    target_sockets.append(ws)

        await self._broadcast_to_sockets(target_sockets, message)

    # Mijozga yuborilmaydigan xavfli kalitlar
    SENSITIVE_TABLE_KEYS = {
        "phone", "customer_phone", "waiter_phone", "staff_phone", "user_phone", "client_phone",
        "commission", "commission_percent", "commission_amount", "waiter_share", "service_share", "tip",
        "current_pin", "pin", "password", "hashed_password",
        "token", "qr_token",
        "customer_name", "customer_address", "address",
    }

    def _sanitize_table_payload(self, data: Any) -> Any:
        """Stoldagi mijozga ketadigan xabardan maxfiy kalitlarni tozalash"""
        if isinstance(data, dict):
            return {
                k: self._sanitize_table_payload(v)
                for k, v in data.items()
                if str(k).lower() not in self.SENSITIVE_TABLE_KEYS
            }
        elif isinstance(data, list):
            return [self._sanitize_table_payload(v) for v in data]
        return data

    def get_online_counts(self, restaurant_id: int) -> Dict[str, int]:
        """Restorandagi onlayn ulanishlar statistikasi"""
        counts: Dict[str, int] = {
            "total": 0,
            "waiter": 0,
            "admin": 0,
            "chef": 0,
            "cashier": 0,
            "developer": 0,
            "guest": 0,
        }
        connections = self._restaurant_connections.get(restaurant_id, set())
        for ws in connections:
            meta = self._connection_meta.get(ws, {})
            role = meta.get("role", "guest")
            counts["total"] += 1
            counts[role] = counts.get(role, 0) + 1
        return counts

    @_fanout
    async def broadcast_to_role(self, restaurant_id: int, role: str, message: dict):
        """Muayyan roldagi barcha xodimlarga yuborish (guest larga HECH QACHON yuborilmaydi)"""
        role_lower = role.lower()
        if role_lower == "guest":
            return
        target_sockets: List[WebSocket] = []
        async with self._lock:
            connections = list(self._restaurant_connections.get(restaurant_id, set()))
            for ws in connections:
                meta = self._connection_meta.get(ws, {})
                ws_role = meta.get("role")
                if ws_role and ws_role != "guest" and (ws_role == role_lower or ws_role in ["admin", "developer"]):
                    target_sockets.append(ws)

        await self._broadcast_to_sockets(target_sockets, message)

    @_fanout
    async def broadcast_to_roles(self, restaurant_id: int, roles: List[str], message: dict):
        """Bir nechta rollarga yuborish (guest larga HECH QACHON yuborilmaydi)"""
        roles_set = {r.lower() for r in roles} | {"admin", "developer"}
        roles_set.discard("guest")
        target_sockets: List[WebSocket] = []
        async with self._lock:
            connections = list(self._restaurant_connections.get(restaurant_id, set()))
            for ws in connections:
                meta = self._connection_meta.get(ws, {})
                ws_role = meta.get("role")
                if ws_role and ws_role != "guest" and ws_role in roles_set:
                    target_sockets.append(ws)

        await self._broadcast_to_sockets(target_sockets, message)

    @_fanout
    async def broadcast_to_table(self, restaurant_id: int, table_id: int, message: dict):
        """Stolda o'tirgan mijoz(lar)ga yuborish (maxfiy ma'lumotlar filtrlanadi)"""
        safe_message = self._sanitize_table_payload(message)
        target_sockets: List[WebSocket] = []
        async with self._lock:
            connections = list(self._restaurant_connections.get(restaurant_id, set()))
            for ws in connections:
                meta = self._connection_meta.get(ws, {})
                if meta.get("table_id") == table_id and meta.get('role') == 'guest':
                    target_sockets.append(ws)

        # QR-authenticated guests receive this explicitly sanitized customer
        # message. A staff token with an arbitrary table_id cannot join it or
        # bypass staff ownership rules. Guest text/title is not a staff payload.
        await self._broadcast_to_sockets(target_sockets, safe_message, table_payload=True)

    @_fanout
    async def broadcast_menu_updated(self, restaurant_id: int):
        """Refresh public menus without sending staff, order or price payloads."""
        async with self._lock:
            sockets = list(self._restaurant_connections.get(restaurant_id, set()))
        await self._broadcast_to_sockets(sockets, {"type": "menu_updated"})

    @_fanout
    async def broadcast_to_restaurant(self, restaurant_id: int, message: dict):
        """Restorandagi barcha xodimlarga tarqatish (guest larga HECH QACHON yuborilmaydi)"""
        target_sockets: List[WebSocket] = []
        async with self._lock:
            connections = list(self._restaurant_connections.get(restaurant_id, set()))
            for ws in connections:
                meta = self._connection_meta.get(ws, {})
                ws_role = meta.get("role")
                if ws_role and ws_role != "guest":
                    target_sockets.append(ws)

        await self._broadcast_to_sockets(target_sockets, message)

    def start_heartbeat(self, interval_seconds: int = 25, timeout_seconds: int = 60):
        """Orqa fonda WebSocket ping/heartbeat tekshiruvini boshlash"""
        if self._running and self._heartbeat_task and not self._heartbeat_task.done():
            return
        self._running = True
        self._heartbeat_task = asyncio.create_task(self._heartbeat_loop(interval_seconds, timeout_seconds))

    async def _heartbeat_loop(self, interval_seconds: int, timeout_seconds: int):
        while self._running:
            try:
                await asyncio.sleep(interval_seconds)
                now = time.time()

                # 1. Timeout bo'lgan (javob bermagan) o'lik ulanishlarni tozalash
                stale_sockets: List[WebSocket] = []
                async with self._lock:
                    for ws, meta in list(self._connection_meta.items()):
                        last_seen = meta.get("last_seen", now)
                        if now - last_seen > timeout_seconds:
                            stale_sockets.append(ws)

                for ws in stale_sockets:
                    try:
                        await ws.close(code=1000)
                    except Exception:
                        pass
                    await self.disconnect(ws)

                # 2. Barcha faol ulanishlarga ping yuborish
                all_sockets: List[WebSocket] = []
                async with self._lock:
                    all_sockets = list(self._connection_meta.keys())

                await self._broadcast_to_sockets(all_sockets, {
                    "type": "ping", "timestamp": datetime.now(timezone.utc).isoformat()})

            except asyncio.CancelledError:
                break
            except Exception:
                await asyncio.sleep(5)

    async def stop_heartbeat(self):
        """Heartbeat siklini xavfsiz to'xtatish"""
        self._running = False
        if self._heartbeat_task:
            self._heartbeat_task.cancel()
            try:
                await self._heartbeat_task
            except asyncio.CancelledError:
                pass
            self._heartbeat_task = None
        for websocket in list(self._connection_meta):
            await self.disconnect(websocket)


# Global singleton nusxa
manager = ConnectionManager()
