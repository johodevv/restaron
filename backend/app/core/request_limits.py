"""Bound request bytes before parsing/auth, including bodies without Content-Length."""
from starlette.exceptions import HTTPException
from starlette.responses import JSONResponse

MAX_REQUEST_BYTES = 8 * 1024 * 1024  # Includes the existing 5 MiB image allowance.


class RequestSizeLimitMiddleware:
    def __init__(self, app, max_bytes=MAX_REQUEST_BYTES):
        self.app = app
        self.max_bytes = max_bytes

    async def __call__(self, scope, receive, send):
        if scope['type'] != 'http':
            await self.app(scope, receive, send)
            return
        lengths = [value for key, value in scope.get('headers', ()) if key.lower() == b'content-length']
        try:
            if lengths and (len(set(lengths)) != 1 or int(lengths[0]) < 0):
                raise ValueError
            declared = int(lengths[0]) if lengths else 0
        except ValueError:
            await JSONResponse({'detail': 'Content-Length noto‘g‘ri'}, status_code=400)(scope, receive, send)
            return
        if declared > self.max_bytes:
            await JSONResponse({'detail': 'So‘rov hajmi 8 MiB chegarasidan oshdi'}, status_code=413)(scope, receive, send)
            return
        received = 0

        async def limited_receive():
            nonlocal received
            message = await receive()
            if message['type'] == 'http.request':
                received += len(message.get('body', b''))
                if received > self.max_bytes:
                    raise HTTPException(413, 'So‘rov hajmi 8 MiB chegarasidan oshdi')
            return message

        await self.app(scope, limited_receive, send)
