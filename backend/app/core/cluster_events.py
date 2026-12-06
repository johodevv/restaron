"""P5: what a process does with an event another process sent over Redis (see cluster.py)."""
from app.core.cluster import on

# Only these WebSocket fan-outs may be replayed from the channel.
WS_OPERATIONS = frozenset({'send_to_user', 'broadcast_to_role', 'broadcast_to_roles', 'broadcast_to_table',
                           'broadcast_menu_updated', 'broadcast_to_restaurant', 'disconnect_user'})


@on('ws')
async def deliver_websocket_event(payload):
    from app.websockets.manager import manager
    operation = payload.get('op')
    if operation not in WS_OPERATIONS:
        return
    await getattr(manager, operation)(*payload.get('args', []), **payload.get('kwargs', {}), _from_bus=True)


@on('printer_wake')
async def wake_printer(_payload):
    from app.core import cluster
    from app.core.printer_queue import wake_printer_worker
    if cluster.is_leader():
        wake_printer_worker()


@on('printer_status')
async def record_printer_status(payload):
    from app.core.printer_status import book
    book.record(payload['key'], payload['status'])
