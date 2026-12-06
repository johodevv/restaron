"""
RestAron Server Manager
=======================
Bu skript:
  1. FastAPI (uvicorn) ni background da ishga tushiradi
  2. Cloudflare Tunnel ni ishga tushiradi
  3. Tunnel URL ni SERVER_ONLINE_URL.txt ga saqlaydi
  4. Admin panel orqali URL korish mumkin boladi

Ishlatish:
  python server_manager.py start    # Serverni ishga tushirish
  python server_manager.py stop     # Serverni toxtatish
  python server_manager.py status   # Holat korish
  python server_manager.py url      # Internet URL korish
"""

import os
import sys
import re
import time
import json
import signal
import socket
import subprocess
import threading
import argparse
from pathlib import Path
from datetime import datetime
from contextlib import contextmanager
from logging.handlers import RotatingFileHandler
import logging

# Yollar
BASE_DIR = Path(__file__).parent.resolve()
BACKEND_DIR = BASE_DIR / "backend"
VENV_PYTHON = BACKEND_DIR / ".venv" / "Scripts" / "python.exe"
if not VENV_PYTHON.exists():
    VENV_PYTHON = BACKEND_DIR / ".venv" / "bin" / "python"
if not VENV_PYTHON.exists():
    VENV_PYTHON = Path(sys.executable)

CLOUDFLARED_EXE = BASE_DIR / "cloudflared.exe"

# Doimiy (o'zgarmaydigan) internet manzili sozlamasi.
# Bo'sh bo'lsa — bepul trycloudflare ishlatiladi va manzil har safar o'zgaradi.
TUNNEL_CONFIG = BASE_DIR / "tunnel_sozlama.txt"
URL_FILE = BASE_DIR / "SERVER_ONLINE_URL.txt"
PID_FILE = BASE_DIR / "server_pids.json"
LOG_FILE = BASE_DIR / "server.log"
UVICORN_LOG = BASE_DIR / "uvicorn.log"
STATUS_FILE = BASE_DIR / "server_status.json"

PORT = 8000
MAX_WORKERS = 4
DATABASE_WAIT_SECONDS = 180


def read_backend_env(path=None):
    """backend/.env as the app reads it (process environment wins). Values never leave this module."""
    path = Path(path) if path is not None else BACKEND_DIR / ".env"
    values = {}
    try:
        for line in path.read_text(encoding="utf-8-sig").splitlines():
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                key, value = line.split("=", 1)
                values[key.strip()] = value.strip().strip('"').strip("'")
    except OSError:
        pass
    for key in ("DATABASE_URL", "REDIS_URL", "SERVER_WORKERS"):
        if os.environ.get(key):
            values[key] = os.environ[key]
    return values


def server_layout(values=None):
    """(workers, PostgreSQL (host, port) or None). Several workers only with PostgreSQL and Redis (P5);
    SQLite always runs one process."""
    from urllib.parse import urlsplit
    values = read_backend_env() if values is None else values
    url = values.get("DATABASE_URL", "")
    if not url.startswith("postgresql"):
        return 1, None
    try:
        parts = urlsplit(url)
        address = (parts.hostname or "127.0.0.1", parts.port or 5432)
    except ValueError:
        address = None
    workers = 1
    if values.get("REDIS_URL"):
        try:
            workers = max(1, min(MAX_WORKERS, int(values.get("SERVER_WORKERS") or 1)))
        except ValueError:
            workers = 1
    return workers, address


def uvicorn_command(workers=1):
    command = [str(VENV_PYTHON), "-m", "uvicorn", "app.main:app",
               "--host", "0.0.0.0", "--port", str(PORT), "--no-access-log"]
    if workers > 1:
        command += ["--workers", str(workers)]
    return command


def wait_for_database(address, timeout=DATABASE_WAIT_SECONDS, interval=2):
    """After a power cut Windows may start this task before the PostgreSQL service listens."""
    if address is None:
        return True
    deadline = time.monotonic() + timeout
    reported = False
    while True:
        try:
            with socket.create_connection(address, timeout=2):
                if reported:
                    log("  PostgreSQL tayyor.")
                return True
        except OSError:
            pass
        if time.monotonic() >= deadline:
            log(f"  DIQQAT: PostgreSQL {address[1]}-portda {timeout} soniyada javob bermadi. "
                "RESTARON_BAZA_ORNATISH.bat --check bilan tekshiring.")
            return False
        if not reported:
            log(f"  PostgreSQL ({address[1]}-port) ishga tushishi kutilmoqda...")
            reported = True
        time.sleep(interval)


@contextmanager
def supervisor_lock(path=None):
    """One supervisor per checkout, including launches from different sessions."""
    path = Path(path) if path is not None else BASE_DIR / "restaron.server.lock"
    with path.open("a+b") as handle:
        if path.stat().st_size == 0:
            handle.write(b"0")
            handle.flush()
        handle.seek(0)
        acquired = False
        try:
            if os.name == "nt":
                import msvcrt
                msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
            acquired = True
        except OSError:
            pass
        try:
            yield acquired
        finally:
            if acquired:
                handle.seek(0)
                if os.name == "nt":
                    msvcrt.locking(handle.fileno(), msvcrt.LK_UNLCK, 1)
                else:
                    fcntl.flock(handle.fileno(), fcntl.LOCK_UN)


MAX_LOG_BYTES = 2 * 1024 * 1024   # 2 MB


def _trim_log(path, max_bytes=MAX_LOG_BYTES):
    """
    Jurnal fayli juda kattalashib ketmasligi uchun eski qismini kesadi.
    Server restoranda yillab ishlaydi -- cheklovsiz jurnal diskni to'ldiradi.
    """
    try:
        if path.exists() and path.stat().st_size > max_bytes:
            data = path.read_text(encoding="utf-8", errors="replace")
            path.write_text(data[-(max_bytes // 2):], encoding="utf-8")
    except Exception:
        pass


def log(msg: str):
    timestamp = datetime.now().strftime("%H:%M:%S")
    line = f"[{timestamp}] {msg}"
    print(line, flush=True)
    try:
        _trim_log(LOG_FILE)
        with open(LOG_FILE, "a", encoding="utf-8") as f:
            f.write(line + "\n")
    except Exception:
        pass


def get_local_ip() -> str:
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("8.8.8.8", 80))
        ip = s.getsockname()[0]
        s.close()
        return ip
    except Exception:
        return "localhost"


def save_pids(uvicorn_pid: int, cloudflared_pid: int):
    data = {
        "uvicorn_pid": uvicorn_pid,
        "cloudflared_pid": cloudflared_pid,
        "started_at": datetime.now().isoformat(),
        "process_births": {},
        "supervisor_pid": os.getpid() if 'serve' in sys.argv[1:] else -1,
    }
    import psutil
    for role, pid in [('uvicorn', uvicorn_pid), ('cloudflared', cloudflared_pid),
                      ('supervisor', data['supervisor_pid'])]:
        try:
            if pid > 0:
                data['process_births'][role] = psutil.Process(pid).create_time()
        except psutil.Error:
            pass
    pending = PID_FILE.with_suffix('.json.pending')
    with open(pending, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2)
    os.replace(pending, PID_FILE)


def load_pids() -> dict:
    if PID_FILE.exists():
        try:
            with open(PID_FILE, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            pass
    return {}


def save_status(status: str, public_url: str = "", local_ip: str = ""):
    data = {
        "status": status,
        "public_url": public_url,
        "local_url": f"http://{local_ip}:{PORT}" if local_ip else "",
        "local_ip": local_ip,
        "updated_at": datetime.now().isoformat(),
    }
    with open(STATUS_FILE, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)


def is_pid_running(pid: int) -> bool:
    if pid <= 0:
        return False
    try:
        import psutil
        return psutil.pid_exists(pid)
    except (OSError, ValueError):
        return False


def verified_process(pid, role, created_at=None):
    """Identity is checkout + command + birth time, never a PID alone."""
    import psutil
    from tools.windows_autostart import process_role
    try:
        process = psutil.Process(pid)
        if created_at is not None and abs(process.create_time() - created_at) > .001:
            return None
        command, cwd = process.cmdline(), process.cwd()
        if role == 'uvicorn':
            if process_role(command, cwd, BASE_DIR) != 'backend':
                return None
        elif role == 'supervisor':
            if process_role(command, cwd, BASE_DIR) != 'supervisor':
                return None
        elif role == 'cloudflared':
            if (not command or Path(command[0]).resolve() != CLOUDFLARED_EXE.resolve()
                    or Path(cwd).resolve() != BASE_DIR):
                return None
        else:
            return None
        return process
    except (psutil.Error, OSError, ValueError, TypeError):
        return None


def kill_pid(pid: int, name: str = "", created_at=None):
    if pid <= 0:
        return True
    if created_at is None:
        log(f'  ! {name}: eski PID yozuvi; tug‘ilgan vaqti yo‘q, jarayonga tegilmadi')
        return False
    import psutil
    if not psutil.pid_exists(pid):
        return True
    process = verified_process(pid, name, created_at)
    if process is None:
        # Missing or reused IDs are never signals to terminate another process.
        log(f'  ! {name}: loyiha jarayoni tasdiqlanmadi; PID {pid} ga tegilmadi')
        return False
    try:
        import psutil
        # Windows venv python.exe can be a launcher with a uvicorn child.
        children = [child for child in process.children(recursive=True)
            if any(verified_process(child.pid, role, child.create_time()) is not None
                   for role in ('uvicorn', 'cloudflared'))]
        targets = [process, *children]
        for target in targets:
            try:
                target.terminate()  # psutil also guards against PID reuse.
            except psutil.NoSuchProcess:
                pass  # Parent/job exit may already have removed this child.
        _, alive = psutil.wait_procs(targets, timeout=10)
        for target in alive:
            target.kill()
        _, alive = psutil.wait_procs(alive, timeout=5)
        if alive:
            return False
        log(f"  OK {name} (PID {pid}) toxtatildi")
        return True
    except Exception as e:
        log(f"  ! {name} (PID {pid}) toxtatib bolmadi: {e}")
        return False


def backend_is_alive():
    from urllib.request import urlopen
    try:
        with urlopen(f'http://127.0.0.1:{PORT}/health/live', timeout=3) as response:
            return response.status == 200 and json.load(response).get('status') == 'alive'
    except Exception:
        return False


def supervise_backend(proc, probe=backend_is_alive, interval=10, grace=60, failures_required=3):
    """Restart a non-responsive owned child, not a printer with an offline cable."""
    started = time.monotonic()
    failures = 0
    while True:
        try:
            return proc.wait(timeout=interval)
        except subprocess.TimeoutExpired:
            if time.monotonic()-started < grace:
                continue
            failures = 0 if probe() else failures+1
            if failures < failures_required:
                continue
            log('Backend jonli javob bermayapti; boshqariladigan qayta ishga tushirish.')
            proc.terminate()
            try:
                return proc.wait(timeout=10)
            except subprocess.TimeoutExpired:
                proc.kill()
                return proc.wait(timeout=5)


def drain_backend_log(stream, path):
    try:
        handler = RotatingFileHandler(path, maxBytes=MAX_LOG_BYTES, backupCount=3, encoding='utf-8')
        handler.setFormatter(logging.Formatter('%(message)s'))
        handler.handleError = lambda record: None
    except OSError:
        handler = None
    try:
        for line in stream:
            if handler:
                handler.emit(logging.LogRecord('backend', logging.INFO, '', 0, line.rstrip(), (), None))
    finally:
        stream.close()
        if handler:
            handler.close()


def wait_for_backend(timeout=60) -> bool:
    """
    Backend TAYYOR bolishini kutadi.

    Faqat portni tekshirish yetarli emas: uvicorn portni ochadi, lekin
    jadvallar yaratilishi va seed tugaguncha sorovlar xato qaytaradi.
    Shuning uchun /health endpointi javob berishini kutamiz.
    """
    from urllib.request import urlopen

    start = time.time()
    while time.time() - start < timeout:
        try:
            with urlopen(f"http://127.0.0.1:{PORT}/health", timeout=3) as resp:
                if resp.status == 200:
                    return True
        except Exception:
            pass
        time.sleep(1)
    return False


def start_server():
    if not prepare_frontend():
        return
    pids = load_pids()
    if pids.get("uvicorn_pid") and verified_process(pids["uvicorn_pid"], 'uvicorn',
            pids.get('process_births', {}).get('uvicorn')):
        log("Server allaqachon ishlamoqda!")
        if URL_FILE.exists():
            url = URL_FILE.read_text(encoding="utf-8").strip()
            log(f"Internet URL: {url}")
        return

    log("RestAron Server ishga tushmoqda...")
    log(f"  Backend: {BACKEND_DIR}")
    log(f"  Python:  {VENV_PYTHON}")

    local_ip = get_local_ip()
    log(f"  Lokal IP: {local_ip}")

    if URL_FILE.exists():
        URL_FILE.unlink()

    save_status("starting", "", local_ip)

    log("FastAPI serveri ishga tushmoqda (port 8000)...")
    env = os.environ.copy()
    env["PYTHONIOENCODING"] = "utf-8"
    env["PYTHONPATH"] = str(BACKEND_DIR)

    workers, database = server_layout()
    wait_for_database(database)
    uvicorn_cmd = uvicorn_command(workers)

    cf_flags = 0
    if sys.platform == "win32":
        cf_flags = 0x08000000 | 0x00000008  # CREATE_NO_WINDOW | DETACHED_PROCESS

    uvicorn_proc = subprocess.Popen(
        uvicorn_cmd,
        cwd=str(BACKEND_DIR),
        env=env,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        stdin=subprocess.DEVNULL,
        creationflags=cf_flags,
    )

    log(f"  uvicorn PID: {uvicorn_proc.pid}")
    log("  Backend tayyor bolishi kutilmoqda...")

    if not wait_for_backend(timeout=60):
        log("XATO: Backend ishga tushmadi (60 sekund kutildi).")
        uvicorn_proc.terminate()
        save_status("error", "", local_ip)
        return

    log(f"  Backend tayyor: http://localhost:{PORT}")

    public_url = ""

    if CLOUDFLARED_EXE.exists():
        log("Cloudflare Tunnel ishga tushmoqda...")

        cf_token, cf_fixed_url = read_tunnel_config()
        cf_env = os.environ.copy()
        if cf_token:
            log("  Doimiy tunnel rejimi (manzil o'zgarmaydi)")
            cf_cmd = [
                str(CLOUDFLARED_EXE), "tunnel", "--no-autoupdate",
                "run",
            ]
            cf_env["TUNNEL_TOKEN"] = cf_token
        else:
            cf_cmd = [
                str(CLOUDFLARED_EXE),
                "tunnel",
                "--url", f"http://localhost:{PORT}",
                "--no-autoupdate",
            ]

        # cloudflared for URL capture — start with PIPE (not detached) first
        # so we can read its stdout/stderr to find the tunnel URL.
        # cloudflared will keep running independently; it doesn't die when we close PIPE.
        cf_proc = subprocess.Popen(
            cf_cmd,
            env=cf_env,
            cwd=str(BASE_DIR),
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            encoding="utf-8",
            errors="replace",
            stdin=subprocess.DEVNULL,
            # creationflags faqat Windows da qollab-quvvatlanadi — Linux/Mac da
            # nolga teng bolmagan qiymat ValueError beradi.
            creationflags=cf_flags,  # CREATE_NO_WINDOW only (no DETACHED so PIPE works)
        )

        cf_pid = cf_proc.pid
        log(f"  cloudflared PID: {cf_pid}")

        url_found = threading.Event()
        cf_url_result = {"url": ""}

        def read_cf_output(stream):
            # api.trycloudflare.com -- cloudflared'ning o'z API manzili, tunnel manzili EMAS
            url_pattern = re.compile(r"https://(?!api\.)[a-z0-9\-]+\.trycloudflare\.com")
            for line in stream:
                line = line.strip()
                if not line:
                    continue
                m = url_pattern.search(line)
                if m:
                    cf_url_result["url"] = m.group(0)
                    url_found.set()

        t_out = threading.Thread(target=read_cf_output, args=(cf_proc.stdout,), daemon=True)
        t_err = threading.Thread(target=read_cf_output, args=(cf_proc.stderr,), daemon=True)
        t_out.start()
        t_err.start()

        if cf_token:
            # Doimiy rejimda manzil sozlamadan olinadi — cloudflared uni
            # chop etmaydi, chunki u Cloudflare panelida belgilangan.
            public_url = cf_fixed_url
            if public_url:
                log(f"  Doimiy internet manzili: {public_url}")
            else:
                log("  OGOHLANTIRISH: tunnel_sozlama.txt da MANZIL yozilmagan")
        elif url_found.wait(timeout=40):
            public_url = cf_url_result["url"]
            log(f"  Cloudflare URL: {public_url}")
        else:
            log("  OGOHLANTIRISH: Cloudflare URL topilmadi (40 sekund kutildi)")
            log("  Lokal Wi-Fi rejimida davom etiladi")

        save_pids(uvicorn_proc.pid, cf_pid)
    else:
        log("  cloudflared.exe topilmadi - faqat lokal Wi-Fi rejimi")
        save_pids(uvicorn_proc.pid, -1)

    effective_url = public_url if public_url else f"http://{local_ip}:{PORT}"
    URL_FILE.write_text(effective_url, encoding="utf-8")
    save_status("running", public_url, local_ip)

    log("")
    log("=" * 60)
    log("RestAron Server TAYYOR!")
    log("=" * 60)
    if public_url:
        log(f"  Internet (4G/Wi-Fi):  {public_url}")
    log(f"  Lokal Wi-Fi:          http://{local_ip}:{PORT}")
    log(f"  Lokal:                http://localhost:{PORT}")
    log("")
    log("  Ofitsianlarga bering: " + (public_url or f"http://{local_ip}:{PORT}"))
    log("  Admin panel: /login")
    log("=" * 60)
    log("  Serverni toxtatish: python server_manager.py stop")
    log("=" * 60)


def stop_server():
    log("Server toxtatilmoqda...")
    pids = load_pids()

    uv_pid = pids.get("uvicorn_pid", -1)
    cf_pid = pids.get("cloudflared_pid", -1)

    births = pids.get('process_births', {})
    # Stop a recorded supervisor before its backend so it cannot restart it.
    supervisor_pid = pids.get('supervisor_pid', -1)
    if not kill_pid(supervisor_pid, 'supervisor', births.get('supervisor')):
        log('Nazoratchi tasdiqlanmadi; to‘xtatish davom ettirilmadi.')
        return False
    stopped_cf = kill_pid(cf_pid, "cloudflared", births.get('cloudflared'))
    stopped_uv = kill_pid(uv_pid, "uvicorn", births.get('uvicorn'))
    if not stopped_cf or not stopped_uv:
        log('To‘xtatish to‘liq tasdiqlanmadi; PID va status dalillari saqlandi.')
        return False

    for f in [URL_FILE, PID_FILE]:
        if f.exists():
            try:
                f.unlink()
            except Exception:
                pass

    save_status("stopped")
    log("Server toxtatildi.")
    return True


def show_status():
    pids = load_pids()
    uv_pid = pids.get("uvicorn_pid", -1)
    cf_pid = pids.get("cloudflared_pid", -1)
    births = pids.get('process_births', {})
    uv_running = bool(uv_pid > 0 and births.get('uvicorn') is not None
                      and verified_process(uv_pid, 'uvicorn', births['uvicorn']))
    cf_running = bool(cf_pid > 0 and births.get('cloudflared') is not None
                      and verified_process(cf_pid, 'cloudflared', births['cloudflared']))
    healthy = backend_is_alive()

    print(f"\n{'='*50}")
    state = 'RUNNING' if uv_running and healthy else 'UNHEALTHY' if uv_running else 'NOT VERIFIED' if healthy else 'STOPPED'
    print(f"Lokal holat: {state}")
    print(f"FastAPI: {'Tasdiqlandi' if uv_running else 'Tasdiqlanmadi'} (PID: {uv_pid})")
    print(f"Cloudflare: {'Ishlayapti' if cf_running else 'Toxtatilgan'} (PID: {cf_pid})")
    if uv_running and healthy:
        from urllib.request import urlopen
        try:
            with urlopen(f'http://127.0.0.1:{PORT}/health', timeout=2) as response:
                health = json.load(response)
            print(f"Lokal release: {health.get('version', 'nomalum')}")
        except Exception:
            print('Lokal release: tekshirilmadi')
    if URL_FILE.exists():
        url = URL_FILE.read_text(encoding="utf-8").strip()
        print(f"Saqlangan manzil (masofaviy holat tekshirilmadi): {url}")
    print(f"{'='*50}\n")


def show_url():
    if URL_FILE.exists():
        url = URL_FILE.read_text(encoding="utf-8").strip()
        print(url)
    else:
        local_ip = get_local_ip()
        print(f"http://{local_ip}:{PORT}")




def read_tunnel_config():
    """Doimiy tunnel sozlamasini o'qish.

    tunnel_sozlama.txt ikki qatordan iborat:
        TOKEN=eyJhIjoi...
        MANZIL=https://restoran.mening-domenim.uz

    TOKEN — Cloudflare Zero Trust panelida tunnel yaratilganda beriladi.
    MANZIL — o'sha tunnelga biriktirilgan doimiy manzil.

    Qaytaradi: (token, manzil). Sozlama bo'lmasa (None, None) —
    u holda bepul trycloudflare ishlatiladi (manzil har safar o'zgaradi).
    """
    if not TUNNEL_CONFIG.exists():
        return None, None
    token = url = ""
    try:
        for raw in TUNNEL_CONFIG.read_text(encoding="utf-8-sig", errors="replace").splitlines():
            line = raw.strip()
            if not line or line.startswith("#"):
                continue
            if "=" not in line:
                continue
            key, _, val = line.partition("=")
            key = key.strip().upper()
            val = val.strip().strip('"').strip("'")
            if key == "TOKEN":
                token = val
            elif key in ("MANZIL", "URL", "HOSTNAME"):
                url = val
    except Exception as e:
        log(f"  tunnel_sozlama.txt o'qilmadi: {e}")
        return None, None

    if not token:
        return None, None
    if url and not url.startswith("http"):
        url = "https://" + url
    return token, url.rstrip("/")


def _tunnel_supervisor(stop_event):
    """
    Cloudflare Tunnel ni fonda ushlab turadi (alohida oqimda).

    tunnel_sozlama.txt da TOKEN bo'lsa — DOIMIY manzil ishlatiladi
    (har safar bir xil, stollardagi QR kodlar buzilmaydi).
    Bo'lmasa — bepul trycloudflare: manzil har safar o'zgaradi.

    Tunnel ishga tushgach internet manzilini SERVER_ONLINE_URL.txt ga
    yozadi. Tunnel uzilsa qayta ko'taradi.
    """
    if not CLOUDFLARED_EXE.exists():
        log("  cloudflared.exe topilmadi - faqat lokal Wi-Fi rejimi")
        return

    token, fixed_url = read_tunnel_config()
    named = bool(token)
    cf_env = os.environ.copy()

    if named:
        cf_cmd = [str(CLOUDFLARED_EXE), "tunnel", "--no-autoupdate",
                  "run"]
        cf_env["TUNNEL_TOKEN"] = token
        log("  Doimiy tunnel rejimi (manzil o'zgarmaydi)")
        if fixed_url:
            # Doimiy manzil oldindan ma'lum — stollardagi QR kodlar
            # shu manzilga ishora qiladi va hech qachon buzilmaydi.
            try:
                URL_FILE.write_text(fixed_url, encoding="utf-8")
                log(f"  INTERNET MANZILI (doimiy): {fixed_url}")
            except Exception:
                pass
        else:
            log("  OGOHLANTIRISH: tunnel_sozlama.txt da MANZIL yozilmagan — "
                "QR kodlar lokal manzilda qoladi")
    else:
        cf_cmd = [str(CLOUDFLARED_EXE), "tunnel", "--url",
                  f"http://localhost:{PORT}", "--no-autoupdate"]

    # api.trycloudflare.com -- cloudflared API manzili, tunnel manzili EMAS
    url_pattern = re.compile(r"https://(?!api\.)[a-z0-9\-]+\.trycloudflare\.com")
    flags = 0x08000000 if sys.platform == "win32" else 0

    while not stop_event.is_set():
        try:
            cf = subprocess.Popen(
                cf_cmd,
                env=cf_env,
                cwd=str(BASE_DIR),
                stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                stdin=subprocess.DEVNULL, text=True,
                encoding="utf-8", errors="replace",
                creationflags=flags,
            )
        except Exception as e:
            log(f"  Tunnel ishga tushmadi: {e}")
            time.sleep(20)
            continue

        log(f"  cloudflared PID {cf.pid} - internet manzili kutilmoqda...")
        found = False
        try:
            for line in cf.stdout:
                if stop_event.is_set():
                    break
                if named:
                    # Doimiy rejimda manzil sozlamadan olinadi, cloudflared
                    # uni chop etmaydi. Shunchaki jurnal uchun o'qiymiz.
                    continue
                m = url_pattern.search(line or "")
                if m and not found:
                    found = True
                    url = m.group(0)
                    try:
                        URL_FILE.write_text(url, encoding="utf-8")
                    except Exception:
                        pass
                    log(f"  INTERNET MANZILI: {url}")
        except Exception:
            pass

        cf.wait()
        if stop_event.is_set():
            break
        log("  Tunnel uzildi, 10 sekunddan keyin qayta ulanadi...")
        time.sleep(10)


def prepare_frontend():
    from frontend_build import ensure_frontend_build
    try:
        ensure_frontend_build(BASE_DIR, log)
        return True
    except Exception as exc:
        log(f'XATO: {exc}')
        return False


def serve_forever():
    with supervisor_lock() as acquired:
        if not acquired:
            log("RestAron nazoratchisi allaqachon ishlamoqda; ikkinchi nusxa ochilmadi.")
            return
        # Keep the handle alive until process exit. Windows then also closes its
        # backend/tunnel descendants, so a scheduler retry cannot leave orphans.
        child_job = attach_windows_child_job()
        _serve_forever_locked()


def attach_windows_child_job():
    if os.name != "nt":
        return None
    import win32api
    import win32job
    import uuid
    job = win32job.CreateJobObject(None, "RestAron-" + uuid.uuid4().hex)
    info = win32job.QueryInformationJobObject(job, win32job.JobObjectExtendedLimitInformation)
    info["BasicLimitInformation"]["LimitFlags"] |= win32job.JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
    win32job.SetInformationJobObject(job, win32job.JobObjectExtendedLimitInformation, info)
    win32job.AssignProcessToJobObject(job, win32api.GetCurrentProcess())
    return job


def _serve_forever_locked():
    """
    Nazoratchi rejim (Windows Scheduled Task shu rejimda ishga tushiradi).

    Uvicorn ni ishga tushiradi va u qandaydir sababga ko'ra to'xtab qolsa
    avtomatik qayta ko'taradi. Shunday qilib server kompyuter yonib
    turgan paytda doimiy ishlaydi va "qotib qolish" holatidan o'zi chiqadi.

    Jurnal: server.log
    """
    log("=" * 60)
    log("RestAron nazoratchi rejimi ishga tushdi (serve)")
    log(f"  Python: {VENV_PYTHON}")
    log(f"  Papka:  {BACKEND_DIR}")

    if not prepare_frontend():
        raise SystemExit(1)

    env = os.environ.copy()
    env["PYTHONIOENCODING"] = "utf-8"
    env["PYTHONPATH"] = str(BACKEND_DIR)

    # Internet orqali kirish uchun Cloudflare Tunnel ni ham fonda ushlaymiz.
    # Shunday qilib avtomatik ishga tushadigan xizmat ham lokal Wi-Fi'da,
    # ham internetda (4G) ishlaydi.
    stop_event = threading.Event()
    local_ip = get_local_ip()
    try:
        URL_FILE.write_text(f"http://{local_ip}:{PORT}", encoding="utf-8")
    except Exception:
        pass
    threading.Thread(target=_tunnel_supervisor, args=(stop_event,), daemon=True).start()

    flags = 0x08000000 if sys.platform == "win32" else 0  # CREATE_NO_WINDOW
    restarts = 0

    while True:
        # Read every time: switching to PostgreSQL (P7) takes effect at the next restart.
        workers, database = server_layout()
        cmd = uvicorn_command(workers)
        if not wait_for_database(database):
            time.sleep(10)
            continue
        started_at = time.time()

        # Port band bo'lsa -- uvicorn "address already in use" bilan darhol
        # qulaydi. Buni oldindan aniqlab, aniq xabar beramiz (aks holda
        # cheksiz qayta urinish bo'lib ko'rinadi).
        try:
            chk = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            chk.settimeout(1.0)
            busy = chk.connect_ex(("127.0.0.1", PORT)) == 0
            chk.close()
        except Exception:
            busy = False
        if busy:
            log(f"  DIQQAT: {PORT}-port allaqachon band (boshqa RestAron nusxasi ishlayaptimi?).")
            log(f"  Serverni to'xtatish: RESTARON_XIZMATNI_TOXTATISH.bat")
            time.sleep(20)
            continue

        # MUHIM: uvicorn chiqishi ilgari DEVNULL ga yuborilardi, shuning uchun
        # u qulab tushsa SABABINI bilish imkoni yo'q edi. Endi alohida
        # faylga yoziladi va xato bo'lsa jurnalga ko'chiriladi.
        try:
            proc = subprocess.Popen(
                cmd, cwd=str(BACKEND_DIR), env=env,
                stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                text=True, encoding='utf-8', errors='replace',
                stdin=subprocess.DEVNULL, creationflags=flags,
            )
        except Exception as e:
            log(f"XATO: uvicorn ishga tushmadi: {e}")
            time.sleep(15)
            continue

        log(f"  uvicorn PID {proc.pid} — port {PORT}, jarayonlar: {workers}"
            + (" (PostgreSQL + Redis)" if workers > 1 else (" (PostgreSQL)" if database else " (SQLite)")))
        save_pids(proc.pid, 0)
        save_status("running", "", get_local_ip())
        log_thread = threading.Thread(target=drain_backend_log, args=(proc.stdout, UVICORN_LOG), daemon=True)
        log_thread.start()

        code = supervise_backend(proc)
        uptime = time.time() - started_at
        restarts += 1
        log_thread.join(timeout=5)

        log(f"  uvicorn to'xtadi (kod {code}, {uptime:.0f} sek ishladi). Qayta ishga tushirilmoqda...")

        # Tez qulagan bo'lsa -- sababini jurnalga ko'chiramiz
        if code != 0 and uptime < 30:
            try:
                tail = open(UVICORN_LOG, encoding="utf-8", errors="replace").read().strip().split("\n")
                tail = [ln for ln in tail if ln.strip()][-15:]
                if tail:
                    log("  --- uvicorn xato xabari ---")
                    for ln in tail:
                        log("  | " + ln[:200])
                    log("  --- (to'liq matn: uvicorn.log) ---")
            except Exception:
                pass

        # Juda tez-tez qulab tushsa, loglarni to'ldirmaslik uchun kutib turamiz
        delay = 5 if uptime > 60 else min(60, 5 * restarts)
        time.sleep(delay)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="RestAron Server Manager")
    parser.add_argument(
        "action",
        nargs="?",
        default="start",
        choices=["start", "stop", "status", "url", "restart", "serve"],
        help="Amal: start | stop | status | url | restart | serve",
    )
    args = parser.parse_args()

    if args.action == "serve":
        serve_forever()
    elif args.action == "start":
        start_server()
    elif args.action == "stop":
        sys.exit(0 if stop_server() else 1)
    elif args.action == "status":
        show_status()
    elif args.action == "url":
        show_url()
    elif args.action == "restart":
        if not stop_server():
            sys.exit(1)
        time.sleep(3)
        start_server()
