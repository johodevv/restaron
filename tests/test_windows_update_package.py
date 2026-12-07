import hashlib
import importlib.util
import json
import os
from pathlib import Path
import shutil
import sqlite3
import subprocess
import venv
import zipfile

import pytest

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('package_builder', ROOT / 'tools/build_windows_update_package.py')
builder = importlib.util.module_from_spec(spec)
spec.loader.exec_module(builder)


@pytest.fixture
def package(tmp_path):
    archive = tmp_path / 'package.zip'
    builder.build(archive)
    target = tmp_path / 'ZIP ochilgan papka'
    with zipfile.ZipFile(archive) as z:
        z.extractall(target)
    return target


def test_exact_payload_no_venue_database_or_secrets(package):
    manifest = json.loads((package / 'manifest.json').read_text())
    assert set(manifest['files']) == set(builder.FILES)
    for name, digest in manifest['files'].items():
        assert hashlib.sha256((package / 'payload' / name).read_bytes()).hexdigest() == digest
    assert not list(package.rglob('*.db'))
    assert not list(package.rglob('.env'))


def check(package, project):
    if os.name != 'nt' or not shutil.which('powershell.exe'):
        pytest.skip('Windows PowerShell 5.1 integration test')
    return subprocess.run(['powershell.exe', '-NoProfile', '-ExecutionPolicy', 'Bypass',
        '-File', str(package / 'boshlash.ps1'), '-ProjectRoot', str(project), '-CheckOnly'],
        capture_output=True, text=True, errors='replace', timeout=30)


def test_installed_project_check_does_not_change_local_data(package, tmp_path):
    if os.name != 'nt' or not shutil.which('git') or not shutil.which('powershell.exe'):
        pytest.skip('Requires Git and Windows PowerShell 5.1')
    project = tmp_path / 'Installed RestAron fixture'
    project.mkdir()
    branch = 'codex/audit-improvements-20261101'

    def git(*args):
        subprocess.run(['git', *args], cwd=project, check=True, capture_output=True, timeout=15)

    git('init', '-q', '-b', branch)
    git('-c', 'user.name=Test', '-c', 'user.email=test@example.invalid',
        '-c', 'commit.gpgsign=false', 'commit', '--allow-empty', '-qm', 'Fixture')
    git('remote', 'add', 'origin', 'https://github.com/johodevv/restaron.git')
    git('update-ref', f'refs/remotes/origin/{branch}', 'HEAD')
    git('branch', '--set-upstream-to', f'origin/{branch}')
    venv.EnvBuilder(with_pip=False).create(project / 'backend/.venv')
    for name in ('server_manager.py', 'frontend/package.json'):
        file = project / name
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_bytes(b'')
    config = project / 'backend/.env'
    config.write_text('AUTO_SEED=false\n', encoding='utf-8')
    database = project / 'backend/restaron.db'
    connection = sqlite3.connect(database)
    try:
        connection.execute('CREATE TABLE example_sale (amount INTEGER)')
        connection.execute('INSERT INTO example_sale VALUES (22000)')
        connection.commit()
    finally:
        connection.close()
    paths = [config, database]
    before = [hashlib.sha256(path.read_bytes()).hexdigest() for path in paths]
    result = check(package, project)
    assert result.returncode == 0, result.stdout + result.stderr
    assert 'PAKET VA PAPKA TEKSHIRILDI' in result.stdout
    assert before == [hashlib.sha256(path.read_bytes()).hexdigest() for path in paths]
    assert not (project / 'backups').exists()


def test_tampered_helper_stops_before_any_installation(package):
    helper = package / 'payload/tools/windows_update.py'
    helper.write_bytes(helper.read_bytes() + b'\n# changed\n')
    result = check(package, ROOT)
    assert result.returncode == 1
    assert 'Paket fayli buzilgan' in result.stdout


def test_incomplete_zip_stops_before_any_installation(package):
    (package / 'payload/tools/preupdate_backup.py').unlink()
    result = check(package, ROOT)
    assert result.returncode == 1
    assert 'Paket toliq emas' in result.stdout


def test_wrong_project_folder_does_not_write(package, tmp_path):
    project = tmp_path / 'wrong project'
    project.mkdir()
    result = check(package, project)
    assert result.returncode == 1
    assert 'Ishchi loyiha topilmadi' in result.stdout
    assert not list(project.iterdir())
