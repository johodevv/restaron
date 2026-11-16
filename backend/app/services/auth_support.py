from fastapi import Request
from app.core.rate_limit import get_client_ip
from app.core.usernames import canonical_username

"""
Auth API — Login, token olish
"""


async def login_rate_limit_key(request: Request) -> str:
    ip = get_client_ip(request)
    try:
        body = await request.json()
        username = canonical_username(body.get("username")) if isinstance(body, dict) and isinstance(body.get('username'), str) else ""
    except Exception:
        username = ""
    return f"login:{ip}:{username}"


def login_ip_budget_key(request: Request) -> str:
    return f'login-ip-budget:{get_client_ip(request)}'
