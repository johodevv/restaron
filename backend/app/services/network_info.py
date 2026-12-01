"""Request-scoped stats operations. HTTP dependencies are resolved by the router."""
import os
import socket
import time
import asyncio

import httpx


class NetworkInfoService:
    _cached_lan_info = None
    _cached_lan_info_time = 0.0
    _internet_result = None
    _internet_checked_at = 0.0

    async def check_internet(self):
        cls = type(self)
        if cls._internet_result and time.monotonic() - cls._internet_checked_at < 15:
            return cls._internet_result

        public_url = (await self.get_lan_info()).get('public_url')
        async with httpx.AsyncClient(timeout=2, follow_redirects=False) as client:
            async def reachable(url):
                try:
                    await asyncio.wait_for(client.head(url), timeout=2.5)
                except (httpx.RequestError, TimeoutError):
                    return False
                return True

            async def site_answers(url):
                # General internet does not prove guests can open the menu: ask our own
                # health page through the public address (Cloudflare tunnel included).
                # An http address redirected to https is still the same working site.
                try:
                    response = await asyncio.wait_for(
                        client.get(url.rstrip('/') + '/health', follow_redirects=True), timeout=4)
                    body = response.json() if response.status_code == 200 else None
                    return isinstance(body, dict) and body.get('ready') is True
                except (httpx.RequestError, TimeoutError, ValueError):
                    return False

            checks = [reachable('https://www.google.com/'), reachable('https://www.microsoft.com/')]
            if public_url:
                checks.append(site_answers(public_url))
            results = await asyncio.gather(*checks)
        site = ('not_configured' if not public_url
                else 'reachable' if results[2] else 'unreachable')
        cls._internet_result = {'internet': 'reachable' if any(results[:2]) else 'unreachable',
                                'public_site': site, 'public_url': public_url}
        cls._internet_checked_at = time.monotonic()
        return cls._internet_result

    async def get_lan_info(self):
        """QR kodlar telefon orqali ochilishi uchun serverning lokal va internet manzillarini aniqlash"""
        now = time.time()
        if NetworkInfoService._cached_lan_info and (now - NetworkInfoService._cached_lan_info_time < 60.0):
            return NetworkInfoService._cached_lan_info

        # 1. Server public (Cloudflare tunnel) manzilini tekshirish
        public_url = None
        possible_paths = [
            os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "..", "SERVER_ONLINE_URL.txt")),
            os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "SERVER_ONLINE_URL.txt")),
            os.path.abspath("SERVER_ONLINE_URL.txt"),
        ]
        for p in possible_paths:
            if os.path.exists(p):
                try:
                    with open(p, "r", encoding="utf-8") as f:
                        val = f.read().strip()
                        if val.startswith("http"):
                            public_url = val
                            break
                except Exception:
                    pass

        if not public_url and os.environ.get("PUBLIC_SERVER_URL"):
            public_url = os.environ["PUBLIC_SERVER_URL"].strip()

        ips = []
        try:
            hostname = socket.gethostname()
            for ip in socket.gethostbyname_ex(hostname)[2]:
                if not ip.startswith("127.") and not ip.startswith("169.254"):
                    ips.append(ip)
        except Exception:
            pass

        try:
            s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            s.connect(("8.8.8.8", 80))
            primary_ip = s.getsockname()[0]
            s.close()
            if primary_ip and primary_ip not in ips:
                ips.insert(0, primary_ip)
        except Exception:
            pass

        primary = ips[0] if ips else "localhost"
        local_url = f"http://{primary}:8000" if primary != "localhost" else "http://localhost:8000"
        suggested = public_url if public_url else local_url

        res = {
            "primary_ip": primary,
            "available_ips": ips,
            "public_url": public_url,
            "local_url": local_url,
            "suggested_frontend_url": suggested,
            "suggested_backend_url": suggested,
            "mode": "internet" if public_url else "local_wifi",
        }
        NetworkInfoService._cached_lan_info = res
        NetworkInfoService._cached_lan_info_time = now
        return res
