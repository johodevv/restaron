"""Read installed DB kind or verify PostgreSQL/Redis/local server; no writes."""
import argparse
import importlib.util
import json
import os
from pathlib import Path
import sys
from urllib.request import Request, urlopen

sys.dont_write_bytecode = True


def stored_settings(root):
    from dotenv import dotenv_values
    file = Path(root) / 'backend/.env'
    if not file.is_file():
        raise RuntimeError('Ishchi .env topilmadi.')
    return {k: v for k, v in dotenv_values(file).items() if v is not None}


def database_kind(root):
    from sqlalchemy.engine import make_url
    driver = make_url(stored_settings(root).get('DATABASE_URL') or 'sqlite:///./restaron.db').get_backend_name()
    if driver not in ('sqlite', 'postgresql'):
        raise RuntimeError('Baza turi qollanmaydi.')
    return driver


def verify(root):
    if database_kind(root) != 'postgresql':
        raise RuntimeError('Ishchi sozlama hali PostgreSQL emas.')
    # Ignore a developer shell's transient database overrides. The scheduled
    # server is configured from the installed .env.
    for key in ('DATABASE_URL', 'SYNC_DATABASE_URL', 'REDIS_URL', 'PG_BIN_DIR'):
        os.environ.pop(key, None)
    path = Path(root) / 'tools/windows_autostart.py'
    spec = importlib.util.spec_from_file_location('installed_startup', path)
    startup = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(startup)
    startup.check_port(Path(root))
    startup.check_postgres(Path(root))
    import redis
    redis_url = stored_settings(root).get('REDIS_URL')
    if not redis_url:
        raise RuntimeError('Ishchi Redis sozlanmagan.')
    client = redis.Redis.from_url(redis_url, socket_connect_timeout=3, socket_timeout=3)
    try:
        if client.ping() is not True:
            raise RuntimeError('Redis javobi tasdiqlanmadi.')
    finally:
        client.close()
    request = Request('http://127.0.0.1:8000/health', headers={'User-Agent': 'RestAronFullInstallCheck'})
    with urlopen(request, timeout=5) as response:
        data = json.load(response)
        if response.status != 200 or data.get('ready') is not True or data.get('database', {}).get('engine') != 'postgresql':
            raise RuntimeError('Lokal server ishchi PostgreSQL bilan tayyor emas.')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=('kind', 'verify'))
    parser.add_argument('--root', type=Path, required=True)
    args = parser.parse_args()
    try:
        if args.action == 'kind':
            print(database_kind(args.root))
        else:
            verify(args.root)
            print('PostgreSQL + Redis + lokal server: tasdiqlandi.')
        return 0
    except Exception as exc:
        # Driver exceptions can contain URLs/passwords; do not echo them.
        print('XATO: ishchi baza/server tekshiruvi otmadi (' + type(exc).__name__ + '). Sozlamalar ozgartirilmadi.')
        return 1


if __name__ == '__main__':
    raise SystemExit(main())
