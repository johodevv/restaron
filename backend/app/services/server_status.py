"""Request-scoped stats operations. HTTP dependencies are resolved by the router."""
import os
from app.core.timeutil import uz_now
from app.models.user import User

class ServerStatusService:
    async def get_server_health(self, current_user: User=None):
        import shutil
        from pathlib import Path
        from app.core.config import BACKEND_DIR
        from app.core.database import engine, is_sqlite
        from app.websockets.manager import manager as ws_manager

        cpu_usage = ram_percent = ram_total_gb = ram_used_gb = ram_free_gb = None
        process = None
        try:
            import psutil
            cpu_usage = psutil.cpu_percent(interval=None)
            ram = psutil.virtual_memory()
            ram_percent = round(ram.percent, 1)
            ram_total_gb = round(ram.total / (1024 ** 3), 2)
            ram_used_gb = round(ram.used / (1024 ** 3), 2)
            ram_free_gb = round(ram.available / (1024 ** 3), 2)
            running = psutil.Process(os.getpid())
            cpu = running.cpu_times()
            process = {'pid': running.pid, 'rss_bytes': running.memory_info().rss,
                       'cpu_seconds': cpu.user + cpu.system, 'threads': running.num_threads()}
        except Exception:
            pass
        measurement_available = cpu_usage is not None and ram_percent is not None and process is not None

        target = Path(engine.url.database).parent if is_sqlite else Path(BACKEND_DIR)
        try:
            total_disk, used_disk, free_disk = shutil.disk_usage(target)
            disk_percent = round((used_disk / total_disk) * 100, 1)
            disk_total_gb = round(total_disk / (1024 ** 3), 2)
            disk_free_gb = round(free_disk / (1024 ** 3), 2)
            free_mb = free_disk / (1024 ** 2)
        except OSError:
            disk_percent = disk_total_gb = disk_free_gb = free_mb = None

        # Faol WebSocket ulanishlar
        active_ws_count = len(getattr(ws_manager, "_connection_meta", {}))

        # Oxirgi 20 ta xato logi
        error_logs = []
        log_candidates = [
            "error.log",
            os.path.join(os.path.dirname(__file__), "..", "..", "error.log"),
            "server.log",
            os.path.join(os.path.dirname(__file__), "..", "..", "server.log"),
        ]
        for log_path in log_candidates:
            if os.path.exists(log_path):
                try:
                    from app.core.logging import redact_tokens
                    with open(log_path, 'rb') as log:
                        size = log.seek(0, 2)
                        log.seek(max(0, size - 65536))
                        tail = log.read(65536).decode('utf-8', errors='replace')
                        if size > 65536:
                            tail = tail.partition('\n')[2]
                        error_logs = [redact_tokens(line.strip())[:2048]
                                      for line in tail.splitlines() if line.strip()][-20:]
                        if error_logs:
                            break
                except Exception:
                    pass

        status_level = "healthy" if measurement_available and disk_free_gb is not None else "unknown"
        if (cpu_usage is not None and cpu_usage > 85) or (ram_percent is not None and ram_percent > 90) or (disk_free_gb is not None and disk_free_gb < 1):
            status_level = "critical"
        elif (cpu_usage is not None and cpu_usage > 65) or (ram_percent is not None and ram_percent > 75) or (disk_free_gb is not None and disk_free_gb < 5):
            status_level = "warning"

        from app.core.maintenance import backup_status
        return {
            "backup": backup_status(),
            "status": status_level,
            "measurement_available": measurement_available,
            "process": process,
            "cpu_usage_percent": cpu_usage,
            "ram": {
                "percent": ram_percent,
                "total_gb": ram_total_gb,
                "used_gb": ram_used_gb,
                "free_gb": ram_free_gb,
            },
            "disk": {
                "percent": disk_percent,
                "total_gb": disk_total_gb,
                "free_gb": disk_free_gb,
                "free_mb": round(free_mb, 1) if free_mb is not None else None,
            },
            "active_websockets": active_ws_count,
            "recent_errors": error_logs,
            "timestamp": uz_now().strftime("%Y-%m-%d %H:%M:%S"),
        }

    async def request_timings(self, current_user: User=None):
        from app.core.telemetry import timing_snapshot
        return timing_snapshot()
