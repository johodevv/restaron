"""Rebuild an unusable copied virtual environment without touching restaurant data."""
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import subprocess
import sys


def environment_works(directory):
    python = directory / ('Scripts/python.exe' if sys.platform == 'win32' else 'bin/python')
    if not python.is_file():return False
    try:
        result = subprocess.run([str(python), '-I', '-c',
            'import os,sys; sys.exit(0 if sys.version_info[:2]==(3,12) and sys.maxsize>2**32 and '
            'os.path.normcase(os.path.realpath(sys.prefix))==os.path.normcase(os.path.realpath(sys.argv[1])) else 1)',
            str(directory)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=15)
        return result.returncode == 0
    except (OSError, subprocess.TimeoutExpired):return False


def prepare_environment(root, check_only=False):
    root = Path(root).resolve(strict=True)
    directory = root / 'backend/.venv'
    if directory.is_symlink() or getattr(directory, 'is_junction', lambda: False)():
        raise RuntimeError('Linked Python environments cannot be replaced automatically')
    if directory.resolve().parent != root / 'backend':
        raise RuntimeError('Python environment is outside this project')
    if environment_works(directory):return {'environment':'ready'}
    if check_only:
        if directory.exists():raise RuntimeError('Copied Python environment needs rebuilding; run installer normally')
        return {'environment':'ready_to_create'}
    archived = None
    if directory.exists():
        parent = root / 'backups/environments'
        parent.mkdir(parents=True, exist_ok=True)
        if not parent.resolve().is_relative_to(root):
            raise RuntimeError('Environment backup directory is outside this project')
        archived = parent / ('venv_' + datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ'))
        directory.rename(archived)
    subprocess.run([sys.executable, '-m', 'venv', str(directory)], check=True)
    if not environment_works(directory):raise RuntimeError('New Python environment failed its verification')
    return {'environment':'created', 'previous_environment':str(archived) if archived else None}


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--check',action='store_true')
    args=parser.parse_args()
    if sys.version_info[:2]!=(3,12) or sys.maxsize<=2**32:
        raise RuntimeError('Python 3.12 64-bit is required')
    print(json.dumps(prepare_environment(Path(__file__).resolve().parents[1],args.check)))


if __name__=='__main__':main()
