"""RestAron: SQLite -> PostgreSQL o'tish va oddiy orqaga qaytish (P7, 1-qism).

    python tools/windows_database_switch.py check      # hech narsa o'zgarmaydi; server ishlayversa ham bo'ladi
    python tools/windows_database_switch.py switch     # serverni to'xtatadi, ko'chiradi, .env ni almashtiradi, yoqadi
    python tools/windows_database_switch.py rollback   # PostgreSQL'da yangi ish bo'lmasa, SQLite'ga qaytaradi

PostgreSQL va Redis manzillari RESTARON_BAZA_ORNATISH.bat yozgan restaron_baza.env dan olinadi (faqat
administrator o'qiydi). Ulardan backend\\.env ga faqat 5 ta kalit o'tadi; POSTGRES_ADMIN_PASSWORD o'tmaydi.
Parol va manzillar ekranga, jurnalga yoki holat fayliga yozilmaydi.

Switch:
 1. Tekshiruv: server SQLite'da; restaron_baza.env to'liq; PostgreSQL bo'sh va javob beradi; Redis javob beradi;
    SQLite fayli PostgreSQL'ga sig'adi (P3 --check-only). Muammo bo'lsa hech narsa o'zgarmaydi.
 2. Avto-server vazifasi o'chiriladi, server to'xtatiladi (chek chiqishi kutiladi, SQLite zaxirasi olinadi).
 3. P3 vositasi bilan ko'chiriladi: bitta tranzaksiya, solishtiruv, farq bo'lsa PostgreSQL bo'sh qoladi.
 4. backend\\.env nusxasi saqlanadi, keyin 5 ta kalit almashtiriladi va SQLITE_DB_PATH olib tashlanadi (ilova
    PostgreSQL bilan uni qabul qilmaydi). Asl SQLite fayli o'zgarmaydi.
 5. Avto-server yana yoqiladi va tayyorligi kutiladi. Ko'chirish o'xshamasa, server SQLite'da qayta yoqiladi.

Rollback: server to'xtatiladi (PostgreSQL'ning tiklab tekshirilgan zaxirasi olinadi).
 - O'tishdan keyin PostgreSQL'da ish (savdo, qarz, smena, menyu o'zgarishi) bo'lmasa: .env eski SQLite fayliga qaytadi.
 - Ish bo'lsa (2-qism): PostgreSQL'dagi hamma ma'lumot YANGI SQLite fayliga (restaron_qaytish_<vaqt>.db) ko'chiriladi
   va solishtiriladi; .env o'sha faylga qaratiladi. Eski SQLite fayli tegilmaydi. Farq bo'lsa server PostgreSQL'da qoladi.
 - --discard-new-data: ish bo'lsa ham o'tish paytidagi SQLite'ga qaytadi (ish faqat PostgreSQL zaxirasida qoladi).
Har ikki yo'nalishda yangi .env ilovaning o'z sozlama tekshiruvidan o'tkaziladi; o'tmasa eski .env qaytariladi.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import sys
from datetime import datetime, timezone

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_BAZA_ENV = Path(r'C:\RestAronDB\restaron_baza.env')
SWITCH_KEYS = ('DATABASE_URL', 'SYNC_DATABASE_URL', 'REDIS_URL', 'PG_BIN_DIR', 'SERVER_WORKERS')
# The app refuses to start when SQLITE_DB_PATH is set but DATABASE_URL is not that SQLite file, so the switch takes
# it out and the rollback puts it back.
RESTORE_KEYS = SWITCH_KEYS + ('SQLITE_DB_PATH',)
STATE_DIR = Path('backups') / 'p7'
STATE_FILE = 'otish.json'
# Rows written here after the switch mean the choyxona has worked on PostgreSQL; a plain rollback would lose them.
WORK_TABLES = {
    'orders': ('created_at', 'updated_at', 'closed_at'), 'order_items': ('created_at',),
    'debts': ('created_at', 'updated_at'), 'debt_payments': ('created_at',), 'deposit_movements': ('created_at',),
    'shift_reports': ('created_at', 'closed_at'), 'receipt_archives': ('created_at',),
    'inventory_documents': ('created_at',), 'commission_logs': ('created_at', 'paid_at'),
    'menu_items': ('created_at', 'updated_at'), 'categories': ('created_at', 'updated_at'),
}


class SwitchError(RuntimeError):
    """A refusal with an owner-readable message; nothing was changed unless the message says so."""


def say(*parts):
    print(*parts, flush=True)


# --- env files ---------------------------------------------------------------

_LINE = re.compile(r'^\s*(?:export\s+)?([A-Za-z_][A-Za-z0-9_]*)\s*=(.*)$')


def parse_env(path):
    values = {}
    for line in Path(path).read_text(encoding='utf-8-sig').splitlines():
        match = _LINE.match(line)
        if match and not line.lstrip().startswith('#'):
            values[match.group(1)] = match.group(2).strip().strip('"').strip("'")
    return values


DISABLED = "# P7 o'chirdi: "


def write_env_keys(path, values, remove=(), disable=()):
    """Set KEY=value lines in place, drop `remove` and turn `disable` into a marked comment.

    A key that was disabled earlier comes back on its own line, so a rollback restores the file as it was.
    Every other line, comment and the newline style stay.
    """
    path = Path(path)
    raw = path.read_bytes()
    newline = '\r\n' if b'\r\n' in raw else '\n'
    lines = raw.decode('utf-8-sig').splitlines()
    pending, out = dict(values), []
    for line in lines:
        restored = line.startswith(DISABLED) and _LINE.match(line[len(DISABLED):])
        if restored and restored.group(1) in pending:
            key = restored.group(1)
            out.append(f'{key}={pending.pop(key)}')
            continue
        match = _LINE.match(line)
        key = match.group(1) if match and not line.lstrip().startswith('#') else None
        if key in remove:
            continue
        if key in disable:
            out.append(DISABLED + line)
        elif key in pending:
            out.append(f'{key}={pending.pop(key)}')
        elif key is None or key not in values:
            out.append(line)
    out += [f'{key}={value}' for key, value in pending.items()]
    temporary = path.with_name(path.name + '.p7tmp')
    temporary.write_bytes((newline.join(out) + newline).encode('utf-8'))
    os.replace(temporary, path)


def fingerprint(url):
    return hashlib.sha256(url.encode()).hexdigest()[:16]


def is_postgres(url):
    return (url or '').startswith('postgresql')


# --- checks ------------------------------------------------------------------

def target_values(baza_env):
    try:
        values = parse_env(baza_env)
    except PermissionError:
        raise SwitchError("restaron_baza.env ni o'qib bo'lmadi. BAT faylni administrator sifatida ishga tushiring.")
    except FileNotFoundError:
        raise SwitchError(f'{baza_env} topilmadi. Avval RESTARON_BAZA_ORNATISH.bat ni bajaring.')
    missing = [key for key in SWITCH_KEYS if not values.get(key)]
    if missing:
        raise SwitchError("restaron_baza.env to'liq emas (" + ', '.join(missing) + "). RESTARON_BAZA_ORNATISH.bat ni qayta bajaring.")
    for key in ('DATABASE_URL', 'SYNC_DATABASE_URL'):
        if not is_postgres(values[key]) or '@127.0.0.1:' not in values[key]:
            raise SwitchError(f"restaron_baza.env dagi {key} shu kompyuterdagi PostgreSQL emas.")
    if not values['REDIS_URL'].startswith('redis://') or '@127.0.0.1:' not in values['REDIS_URL']:
        raise SwitchError("restaron_baza.env dagi REDIS_URL shu kompyuterdagi Redis emas.")
    if not (Path(values['PG_BIN_DIR']) / 'pg_dump.exe').is_file() and not (Path(values['PG_BIN_DIR']) / 'pg_dump').is_file():
        raise SwitchError("PG_BIN_DIR da pg_dump topilmadi. RESTARON_BAZA_ORNATISH.bat ni qayta bajaring.")
    return {key: values[key] for key in SWITCH_KEYS}


def check_redis(url):
    try:
        import redis
        client = redis.Redis.from_url(url, socket_connect_timeout=3, socket_timeout=3)
        try:
            client.ping()
        finally:
            client.close()
    except Exception as exc:  # the library message may quote the URL
        raise SwitchError(f"Redis javob bermadi ({type(exc).__name__}). RESTARON_BAZA_ORNATISH.bat --check bilan tekshiring.")


def pg_engine(url):
    from sqlalchemy import create_engine
    from sqlalchemy.engine import make_url
    return create_engine(make_url(url).set(drivername='postgresql+psycopg2'), connect_args={'options': '-c timezone=UTC'})


def target_record_tables(url):
    """Names of public tables that hold at least one row (empty list = an empty database)."""
    from sqlalchemy import text
    engine = pg_engine(url)
    try:
        with engine.connect() as connection:
            names = connection.execute(text("SELECT tablename FROM pg_tables WHERE schemaname = 'public'")).scalars().all()
            return [name for name in sorted(names)
                    if connection.execute(text(f'SELECT EXISTS (SELECT 1 FROM public."{name}")')).scalar()]
    except Exception as exc:
        raise SwitchError(f"PostgreSQL'ga ulanib bo'lmadi ({type(exc).__name__}). RESTARON_BAZA_ORNATISH.bat --check bilan tekshiring.")
    finally:
        engine.dispose()


def reset_target(url):
    """Empty RestAron's own database by dropping only what its role owns (used after a rollback, with a dump taken)."""
    from sqlalchemy import text
    engine = pg_engine(url)
    try:
        with engine.begin() as connection:
            connection.execute(text('DROP OWNED BY CURRENT_USER'))
    finally:
        engine.dispose()


def work_since(url, since):
    """Rows per table created or changed after `since` (the switch time)."""
    from sqlalchemy import text
    engine = pg_engine(url)
    found = {}
    try:
        with engine.connect() as connection:
            existing = set(connection.execute(text("SELECT tablename FROM pg_tables WHERE schemaname = 'public'")).scalars())
            for table, columns in WORK_TABLES.items():
                if table not in existing:
                    continue
                present = set(connection.execute(text(
                    "SELECT column_name FROM information_schema.columns WHERE table_schema = 'public' AND table_name = :t"),
                    {'t': table}).scalars())
                condition = ' OR '.join(f'"{c}" > :since' for c in columns if c in present)
                if condition:
                    count = connection.execute(text(f'SELECT count(*) FROM public."{table}" WHERE {condition}'),
                                               {'since': since}).scalar()
                    if count:
                        found[table] = count
    finally:
        engine.dispose()
    return found


def app_accepts(env_path):
    """Load the env file the way the server does; refuse with the failing setting names only (values may be secret)."""
    backend = str(ROOT / 'backend')
    if backend not in sys.path:
        sys.path.insert(0, backend)
    from app.core.config import Settings, resolve_runtime_paths
    try:
        resolve_runtime_paths(Settings(_env_file=str(env_path)))
    except Exception as exc:
        errors = getattr(exc, 'errors', None)
        detail = ('; '.join('.'.join(map(str, e.get('loc', ()))) + ': ' + str(e.get('msg', ''))[:120] for e in errors())
                  if callable(errors) else str(exc)[:160])
        raise SwitchError('Ilova yangi backend\\.env ni qabul qilmadi (' + detail + ').')


def sqlite_keys(old, new_name):
    """The SQLite settings of the old .env, pointing at `new_name` in the same folder."""
    def swap(value):
        return re.sub(r'[^/\\]*$', lambda _: new_name, value, count=1)  # one match: the empty one at the end too
    keys = {'DATABASE_URL': swap(old.get('DATABASE_URL') or 'sqlite+aiosqlite:///./restaron.db'),
            'SYNC_DATABASE_URL': swap(old.get('SYNC_DATABASE_URL') or 'sqlite:///./restaron.db')}
    if old.get('SQLITE_DB_PATH'):
        keys['SQLITE_DB_PATH'] = swap(old['SQLITE_DB_PATH'])
    return keys


def reverse_tools():
    path = str(ROOT / 'backend' / 'tools')
    if path not in sys.path:
        sys.path.insert(0, path)
    import postgres_to_sqlite
    return postgres_to_sqlite


def backend_tools():
    path = str(ROOT / 'backend' / 'tools')
    if path not in sys.path:
        sys.path.insert(0, path)
    import sqlite_to_postgres
    return sqlite_to_postgres


# --- the switch ----------------------------------------------------------------

class Switcher:
    def __init__(self, root=ROOT, baza_env=DEFAULT_BAZA_ENV, task=None, stopper=None, waiter=None, migrate=None,
                 copier=None):
        self.root = Path(root).resolve()
        self.env_path = self.root / 'backend' / '.env'
        self.baza_env = Path(baza_env)
        self.state_dir = self.root / STATE_DIR
        self.state_path = self.state_dir / STATE_FILE
        helper = self._autostart()
        self.task = task if task is not None else self._windows_task()
        self.stopper = stopper or helper.stop_project
        self.waiter = waiter or (lambda: helper.wait_ready(timeout=180))
        self.migrate = migrate or (lambda path, url, **kw: backend_tools().migrate(path, url, **kw))
        self.copier = copier or (lambda url, output: reverse_tools().copy_to_sqlite(url, output))

    def _autostart(self):
        sys.path.insert(0, str(self.root / 'tools'))
        import windows_autostart
        return windows_autostart

    def _windows_task(self):
        import windows_update
        python = self.root / 'backend' / '.venv' / 'Scripts' / 'python.exe'
        return windows_update.WindowsTask(self.root, python, self.state_dir / 'vazifa.log')

    # state -----------------------------------------------------------------
    def state(self):
        return json.loads(self.state_path.read_text(encoding='utf-8')) if self.state_path.is_file() else None

    def save_state(self, state):
        self.state_dir.mkdir(parents=True, exist_ok=True)
        self.state_path.write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding='utf-8')

    def current(self):
        return parse_env(self.env_path) if self.env_path.is_file() else {}

    def sqlite_file(self):
        helper = self._autostart()
        try:
            return helper.database_path(self.root).resolve(strict=True)
        except Exception:
            raise SwitchError("backend\\.env dagi SQLite bazasi topilmadi. Server SQLite'da ishlayotganini tekshiring.")

    # steps -----------------------------------------------------------------
    def preflight(self, allow_legacy=False, reset=False):
        """Everything that can be checked without stopping the server. Returns (values, sqlite path, report)."""
        if not self.env_path.is_file():
            raise SwitchError('backend\\.env topilmadi.')
        if is_postgres(self.current().get('DATABASE_URL')):
            raise SwitchError("Server allaqachon PostgreSQL'da ishlayapti. Qaytish uchun RESTARON_SQLITE_GA_QAYTISH.bat.")
        values = target_values(self.baza_env)
        check_redis(values['REDIS_URL'])
        busy = target_record_tables(values['DATABASE_URL'])
        if busy:
            state = self.state()
            reusable = (reset and state and state.get('status') == 'rolled_back'
                        and state.get('target') == fingerprint(values['DATABASE_URL'])
                        and Path(state.get('rollback_dump') or '').is_file())
            if not reusable:
                raise SwitchError("RestAron'ning PostgreSQL bazasida ma'lumot bor (" + ', '.join(busy[:5]) + "). "
                                  "Faqat bo'sh bazaga ko'chiriladi. Avvalgi qaytishdan keyin qayta o'tilsa, --reset-target bilan.")
        sqlite_path = self.sqlite_file()
        report = self.migrate(sqlite_path, values['DATABASE_URL'], check_only=True, allow_legacy=allow_legacy)
        return values, sqlite_path, report

    def check(self, allow_legacy=False):
        values, sqlite_path, report = self.preflight(allow_legacy=allow_legacy, reset=True)
        backend_tools().print_report(report)
        if report['stopped_because']:
            raise SwitchError("Ko'chirish tekshiruvi o'tmadi: " + '; '.join(report['stopped_because']))
        say("TEKSHIRUV O'TDI: PostgreSQL va Redis tayyor, SQLite bazasini ko'chirish mumkin. Hech narsa o'zgartirilmadi.")
        return 0

    def switch(self, allow_legacy=False, reset=False, confirm=None):
        values, sqlite_path, report = self.preflight(allow_legacy=allow_legacy, reset=reset)
        legacy = report['legacy']['tables'] or report['legacy']['columns']
        if legacy and not allow_legacy and confirm and len(report['stopped_because']) == 1:
            # Only old, unused tables/columns hold data: the owner decides; they stay in the SQLite file.
            backend_tools().print_report(report)
            if confirm("Yuqoridagi eski qoldiqlar PostgreSQL'ga ko'chirilmaydi, SQLite faylida qoladi. Davom etasizmi? (ha/yo'q): "):
                allow_legacy = True
                report = self.migrate(sqlite_path, values['DATABASE_URL'], check_only=True, allow_legacy=True)
        if report['stopped_because']:
            backend_tools().print_report(report)
            raise SwitchError("Ko'chirish tekshiruvi o'tmadi; server to'xtatilmadi: " + '; '.join(report['stopped_because']))
        stamp = datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')
        task = self.task.inspect() if self.task else None
        say("1/4 Server to'xtatilmoqda (chek chiqishi kutiladi, SQLite zaxirasi olinadi)...")
        if task:
            self.task.disable()
        try:
            self.stopper(self.root)
            if reset:
                say("   Avvalgi qaytishdan qolgan PostgreSQL ma'lumoti tozalanmoqda (zaxirasi bor)...")
                reset_target(values['DATABASE_URL'])
            say("2/4 SQLite -> PostgreSQL ko'chirilmoqda va solishtirilmoqda...")
            report = self.migrate(sqlite_path, values['DATABASE_URL'], allow_legacy=allow_legacy)
            self.state_dir.mkdir(parents=True, exist_ok=True)
            report_path = self.state_dir / f'kochirish_{stamp}.json'
            report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')
            backend_tools().print_report(report)
            if not report['committed']:
                raise SwitchError("Ko'chirish tasdiqlanmadi; PostgreSQL'ga hech narsa yozilmadi. Server SQLite'da qoladi.")
            say("3/4 backend\\.env PostgreSQL va Redis'ga almashtirilmoqda (eski nusxa saqlanadi)...")
            env_backup = self.state_dir / f'env_sqlite_{stamp}.env'
            env_backup.write_bytes(self.env_path.read_bytes())
            # The record is written before .env, so a switched .env always has a way back.
            previous = self.state()
            self.save_state({'status': 'switched', 'switched_at': datetime.now(timezone.utc).isoformat(),
                             'sqlite_file': str(sqlite_path), 'env_backup': str(env_backup), 'report': str(report_path),
                             'target': fingerprint(values['DATABASE_URL']), 'paid_orders': report['sales']['sqlite']})
            write_env_keys(self.env_path, values, disable=['SQLITE_DB_PATH'])
            try:
                app_accepts(self.env_path)
            except SwitchError:
                self.env_path.write_bytes(env_backup.read_bytes())
                if previous:
                    self.save_state(previous)
                else:
                    self.state_path.unlink()
                raise
        finally:
            if task:
                say("4/4 Server qayta ishga tushirilmoqda...")
                self.task.start()
        result = self.waiter() if task else 0
        if not task:
            say("Avto-server vazifasi yo'q edi: serverni RESTARON_AVTO_SERVER.bat bilan ishga tushiring.")
        say("O'TISH TUGADI: server endi PostgreSQL va Redis'da. Asl SQLite fayli o'zgarmadi: " + str(sqlite_path))
        return 0 if result in (0, 2) else 1

    def rollback(self, discard_new_data=False):
        state = self.state()
        if not state or state.get('status') != 'switched':
            raise SwitchError("O'tish qaydi topilmadi (backups\\p7\\otish.json). Server SQLite'dan PostgreSQL'ga shu vosita bilan o'tmagan.")
        url = self.current().get('DATABASE_URL', '')
        if not is_postgres(url) or fingerprint(url) != state['target']:
            raise SwitchError("backend\\.env dagi baza o'tishdagi PostgreSQL emas. Qo'lda o'zgartirilgan bo'lishi mumkin; hech narsa qilinmadi.")
        if not Path(state['env_backup']).is_file() or not Path(state['sqlite_file']).is_file():
            raise SwitchError("Eski .env nusxasi yoki SQLite fayli topilmadi; qaytish to'xtatildi.")
        since = datetime.fromisoformat(state['switched_at'])
        found = work_since(url, since)
        if found:
            say("O'tishdan keyin PostgreSQL'da ish bo'lgan: " + ', '.join(f'{t}: {n}' for t, n in found.items()) + '.')
            say("--discard-new-data: SQLite o'tish paytidagi holatga qaytadi; bu ish faqat PostgreSQL zaxirasida qoladi."
                if discard_new_data else "Hammasi yangi SQLite fayliga ko'chiriladi va solishtiriladi; savdo yo'qolmaydi.")
        task = self.task.inspect() if self.task else None
        say("1/4 Server to'xtatilmoqda (PostgreSQL zaxirasi olinadi)...")
        if task:
            self.task.disable()
        try:
            stopped = self.stopper(self.root)
            found = work_since(url, since)  # authoritative: the server is stopped now
            copy = None
            if found and not discard_new_data:
                say("2/4 PostgreSQL -> yangi SQLite fayli ko'chirilmoqda va solishtirilmoqda...")
                copy = self.reverse(url, Path(state['sqlite_file']).parent)
            say("3/4 backend\\.env SQLite'ga qaytarilmoqda...")
            old = parse_env(state['env_backup'])
            keys = {k: old[k] for k in RESTORE_KEYS if k in old}
            if copy:
                keys.update(sqlite_keys(old, copy['file'].name))
            switched_env = self.env_path.read_bytes()
            write_env_keys(self.env_path, keys, remove=[k for k in RESTORE_KEYS if k not in keys])
            try:
                app_accepts(self.env_path)
                if copy and self._autostart().database_path(self.root).resolve() != copy['file'].resolve():
                    raise SwitchError("Yangi .env yangi SQLite fayliga ko'rsatmayapti.")
            except SwitchError:
                self.env_path.write_bytes(switched_env)  # stay on PostgreSQL
                raise
            state.update(status='rolled_back', rolled_back_at=datetime.now(timezone.utc).isoformat(),
                         rollback_dump=str(latest_dump(self.root, stopped)),
                         kept_new_data=found if copy else {}, discarded={} if copy else found)
            if copy:
                state.update(sqlite_file=str(copy['file']), reverse_report=str(copy['report']))
            self.save_state(state)
        finally:
            if task:
                say("4/4 Server qayta ishga tushirilmoqda...")
                self.task.start()
        result = self.waiter() if task else 0
        if copy:
            say("QAYTISH TUGADI: server SQLite'da, PostgreSQL'dagi hamma ma'lumot bilan: " + str(copy['file']))
        else:
            say("QAYTISH TUGADI: server yana SQLite'da (o'tish paytidagi holat). PostgreSQL ma'lumoti o'chirilmadi.")
        return 0 if result in (0, 2) else 1

    def reverse(self, url, folder):
        """PostgreSQL -> a new SQLite file beside the old one; the old file is never touched."""
        stamp = datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')
        target = Path(folder) / f'restaron_qaytish_{stamp}.db'
        tools = reverse_tools()
        try:
            report = self.copier(url, target)
        except (tools.ReverseError, backend_tools().MigrationError) as exc:
            raise SwitchError("Teskari ko'chirish tasdiqlanmadi (" + str(exc) + "). backend\\.env o'zgarmadi; server PostgreSQL'da qoladi.")
        self.state_dir.mkdir(parents=True, exist_ok=True)
        report_path = self.state_dir / f'teskari_{stamp}.json'
        report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')
        tools.print_report(report)
        return {'file': target, 'report': report_path}


def latest_dump(root, stopped=None):
    """The verified pg_dump stop_project took before the rollback."""
    if isinstance(stopped, (str, Path)) and Path(stopped).is_file():
        return Path(stopped)
    dumps = sorted((Path(root) / 'backups' / 'autostart').glob('restaron_*.dump'), key=lambda p: p.stat().st_mtime)
    return dumps[-1] if dumps else ''


def main(argv=None):
    parser = argparse.ArgumentParser(description="RestAron: SQLite -> PostgreSQL o'tish va qaytish (P7)")
    parser.add_argument('action', choices=('check', 'switch', 'rollback'))
    parser.add_argument('--baza-env', type=Path, default=DEFAULT_BAZA_ENV)
    parser.add_argument('--allow-legacy', action='store_true', help="ishlatilmaydigan eski jadval/ustunlarni ko'chirmaslikka rozilik")
    parser.add_argument('--reset-target', action='store_true', help="avvalgi qaytishdan qolgan PostgreSQL ma'lumotini tozalash")
    parser.add_argument('--discard-new-data', action='store_true', help="o'tishdan keyingi PostgreSQL ishiga qaramay qaytish")
    args = parser.parse_args(argv)
    try:
        switcher = Switcher(baza_env=args.baza_env)
        if args.action == 'check':
            return switcher.check(allow_legacy=args.allow_legacy)
        if args.action == 'switch':
            def confirm(prompt):
                return sys.stdin.isatty() and input(prompt).strip().lower() in ('ha', 'h', 'xa', 'yes', 'y')
            return switcher.switch(allow_legacy=args.allow_legacy, reset=args.reset_target, confirm=confirm)
        return switcher.rollback(discard_new_data=args.discard_new_data)
    except SwitchError as exc:
        say('XATO: ' + str(exc))
        return 1
    except Exception as exc:
        # Library messages can quote a connection URL: show the type only.
        say("XATO: kutilmagan xato (" + type(exc).__name__ + "). Jurnalni tekshiring; .env faqat yuqorida aytilgan bo'lsa o'zgargan.")
        return 1


if __name__ == '__main__':
    raise SystemExit(main())
