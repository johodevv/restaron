"""Validate and publish the frontend without replacing a working build on failure."""
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
from datetime import datetime, timezone, timedelta
import logging

MANIFEST = 'restaron-build.json'
logger = logging.getLogger(__name__)


def _build_file(directory, name):
    relative = Path(name)
    if relative.is_absolute() or '..' in relative.parts:
        raise ValueError('Unsafe build manifest path')
    target = directory/relative
    if (target.is_symlink() or not target.resolve().is_relative_to(directory.resolve())
            or not target.is_file()):
        raise ValueError('Build file missing or linked')
    return target


def _hash(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _verified_manifest(directory):
    metadata = json.loads((directory/MANIFEST).read_text(encoding='utf-8'))
    if not isinstance(metadata, dict):
        raise ValueError('Invalid build manifest')
    if metadata['index_sha256'] != validate_build(directory) or not isinstance(metadata.get('files'), dict) or not metadata['files']:
        raise ValueError('Build manifest does not verify its assets')
    for name, digest in metadata['files'].items():
        if _hash(_build_file(directory, name)) != digest:
            raise ValueError('Build asset checksum mismatch')
    return metadata


def prune_build_history(root, metadata, now):
    """Expire only registered, unchanged chunks and verified build snapshots."""
    dist = root/'frontend/dist'
    retired = metadata['retired_assets']
    for name, record in list(retired.items()):
        try:
            if not name.startswith('assets/') or name in metadata['files']:
                continue
            if now-datetime.fromisoformat(record['retired_at']) < timedelta(days=7):
                continue
            path = _build_file(dist, name)
            if _hash(path) != record['sha256']:
                continue  # Preserve modified files as evidence.
            path.unlink()
            retired.pop(name)
        except (OSError, ValueError, KeyError, TypeError):
            continue
    parent = root/'backups'
    if (parent.is_symlink() or getattr(parent, 'is_junction',lambda:False)()
            or not parent.resolve().is_relative_to(root)):
        raise ValueError('Build backup directory is linked or outside this project')
    snapshots = sorted(parent.glob('frontend_before_update_*'), reverse=True)
    for snapshot in snapshots[3:]:
        if not re.fullmatch(r'frontend_before_update_\d{8}T\d{12}Z', snapshot.name):
            continue
        if (snapshot.is_symlink() or getattr(snapshot, 'is_junction', lambda:False)()
                or snapshot.resolve().parent != parent.resolve()):
            continue
        try:
            old = _verified_manifest(snapshot)
            if now-datetime.fromisoformat(old['published_at']) < timedelta(days=7):
                continue
            # Unregistered files or directories make this a manual-review snapshot.
            expected = set(old['files']) | {'index.html', MANIFEST}
            actual = {p.relative_to(snapshot).as_posix() for p in snapshot.rglob('*') if p.is_file()}
            if actual == expected and not any(p.is_symlink() or getattr(p,'is_junction',lambda:False)() for p in snapshot.rglob('*')):
                shutil.rmtree(snapshot)
        except (OSError, ValueError, KeyError, TypeError):
            continue


def source_fingerprint(frontend):
    frontend = Path(frontend)
    files = []
    for folder in ('src', 'public'):
        files.extend(path for path in (frontend / folder).rglob('*') if path.is_file())
    for name in ('index.html', 'package.json', 'package-lock.json', 'vite.config.js',
                 'tailwind.config.js', 'postcss.config.js', '.env', '.env.local',
                 '.env.production', '.env.production.local'):
        path = frontend / name
        if path.is_file():
            files.append(path)
    digest = hashlib.sha256()
    for path in sorted(files):
        digest.update(path.relative_to(frontend).as_posix().encode())
        digest.update(b'\0')
        digest.update(hashlib.sha256(path.read_bytes()).digest())
    return digest.hexdigest()


def validate_build(directory):
    directory = Path(directory).resolve()
    index = directory / 'index.html'
    html = index.read_text(encoding='utf-8')
    assets = re.findall(r'(?:src|href)=["\'](/assets/[^"\']+)["\']', html)
    if not any(path.endswith('.js') for path in assets):
        raise ValueError('Build ichida JavaScript kirish fayli topilmadi')
    for asset in assets:
        target = (directory / asset.lstrip('/')).resolve()
        target.relative_to(directory)
        if not target.is_file():
            raise ValueError(f'Build fayli yetishmayapti: {asset}')
    return hashlib.sha256(index.read_bytes()).hexdigest()


def build_is_current(frontend):
    frontend = Path(frontend)
    try:
        metadata = _verified_manifest(frontend/'dist')
        return (metadata['source_sha256'] == source_fingerprint(frontend)
                and metadata['index_sha256'] == validate_build(frontend / 'dist'))
    except (OSError, ValueError, KeyError, TypeError):
        return False


def publish_build(root, staging, fingerprint, *, now=None):
    root, staging = Path(root).resolve(), Path(staging).resolve()
    now = now or datetime.now(timezone.utc)
    if any(p.is_symlink() or getattr(p,'is_junction',lambda:False)() for p in staging.rglob('*')):
        raise ValueError('Linked staged build files are not supported')
    index_hash = validate_build(staging)
    if fingerprint != source_fingerprint(root / 'frontend'):
        raise ValueError('Build paytida manba o‘zgardi; qayta yig‘ish kerak')
    dist = root / 'frontend' / 'dist'
    if staging == dist.resolve() or staging.is_relative_to(dist.resolve()) or dist.resolve().is_relative_to(staging):
        raise ValueError('Staged and published build directories overlap')
    if dist.is_symlink() or getattr(dist, 'is_junction', lambda:False)() or not dist.resolve().is_relative_to(root):
        raise ValueError('Build directory is linked or outside this project')
    files = {p.relative_to(staging).as_posix():_hash(p) for p in staging.rglob('*')
             if p.is_file() and p.name not in ('index.html', MANIFEST)}
    old = {}
    try:
        old = json.loads((dist/MANIFEST).read_text(encoding='utf-8'))
    except (OSError, ValueError):
        pass
    if not isinstance(old, dict):
        old = {}
    previous = old.get('files', {})
    if not isinstance(previous, dict):
        previous = {}
    if not previous and (dist/'assets').is_dir():
        previous = {p.relative_to(dist).as_posix():_hash(p) for p in (dist/'assets').rglob('*') if p.is_file()}
    retired = old.get('retired_assets', {})
    if not isinstance(retired, dict):
        retired = {}
    for name, digest in previous.items():
        if name.startswith('assets/') and name not in files:
            retired.setdefault(name, {'sha256':digest, 'retired_at':now.isoformat()})
    for name in files:
        retired.pop(name, None)
    backup = None
    if dist.exists():
        if any(p.is_symlink() or getattr(p,'is_junction',lambda:False)() for p in dist.rglob('*')):
            raise ValueError('Linked existing build files are not supported')
        backup = root / 'backups' / ('frontend_before_update_' + now.strftime('%Y%m%dT%H%M%S%fZ'))
        if (backup.parent.is_symlink() or getattr(backup.parent,'is_junction',lambda:False)()
                or not backup.parent.resolve().is_relative_to(root)):
            raise ValueError('Build backup directory is outside this project')
        backup.parent.mkdir(parents=True, exist_ok=True)
        try:
            verified = _verified_manifest(dist)
        except (OSError, ValueError, KeyError, TypeError):
            shutil.copytree(dist, backup)  # Preserve an unverified legacy build once.
        else:
            backup.mkdir()
            for name in set(verified['files']) | {'index.html', MANIFEST}:
                target = backup/name
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(_build_file(dist, name), target)
    dist.mkdir(parents=True, exist_ok=True)
    # Keep old hashed assets so already-open tabs can finish loading their chunks.
    shutil.copytree(staging, dist, dirs_exist_ok=True,
                    ignore=shutil.ignore_patterns('index.html', MANIFEST))
    index_pending = dist / 'index.html.pending'
    shutil.copyfile(staging / 'index.html', index_pending)
    os.replace(index_pending, dist / 'index.html')
    metadata_pending = dist / (MANIFEST + '.pending')
    metadata = {'source_sha256':fingerprint, 'index_sha256':index_hash,
                'published_at':now.isoformat(), 'files':files, 'retired_assets':retired}
    try:
        prune_build_history(root, metadata, now)
    except OSError:
        logger.exception('Build retention failed; current build retained')
    metadata_pending.write_text(json.dumps(metadata, indent=2), encoding='utf-8')
    os.replace(metadata_pending, dist / MANIFEST)
    return backup


def ensure_frontend_build(root, log=print):
    root = Path(root)
    frontend = root / 'frontend'
    if build_is_current(frontend):
        log('Frontend build tekshirildi: joriy kodga mos.')
        return
    npm = shutil.which('npm.cmd' if os.name == 'nt' else 'npm')
    if not npm and os.name == 'nt':
        candidate = Path(os.environ.get('ProgramFiles', 'C:/Program Files')) / 'nodejs/npm.cmd'
        npm = str(candidate) if candidate.is_file() else None
    if not npm or not (frontend / 'node_modules').is_dir():
        raise RuntimeError('Frontend build eskirgan. Node.js/npm va frontend kutubxonalarini o‘rnating; server eski sayt bilan ochilmadi.')
    log('Frontend build eskirgan yoki tekshirilmagan; yangi build tayyorlanmoqda...')
    fingerprint = source_fingerprint(frontend)
    scratch = root / 'scratch'
    scratch.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='frontend-build-', dir=scratch) as folder:
        command = [npm, 'run', 'build', '--', '--outDir', folder]
        result = subprocess.run(command, cwd=frontend, capture_output=True, text=True,
            encoding='utf-8', errors='replace', timeout=300,
            creationflags=subprocess.CREATE_NO_WINDOW if os.name == 'nt' else 0)
        if result.returncode:
            raise RuntimeError('Frontend build xatosi; oldingi build saqlandi.\n' + (result.stdout + result.stderr)[-3000:])
        backup = publish_build(root, folder, fingerprint)
    log(f'Yangi frontend build joylandi. Zaxira: {backup or "birinchi build"}')


if __name__ == '__main__':
    ensure_frontend_build(Path(__file__).resolve().parent)
