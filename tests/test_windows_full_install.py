"""The real BAT/PowerShell launcher, frozen bootstrap and failure boundaries."""
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import venv

import pytest

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / 'tools/windows_full_install.ps1'
pytestmark = pytest.mark.skipif(os.name != 'nt' or not shutil.which('powershell.exe'),
                                reason='Windows PowerShell 5.1 integration tests')


def q(path):
    return "'" + str(path).replace("'", "''") + "'"


def run_ps(tmp_path, code):
    script = tmp_path / 'test.ps1'
    script.write_text(code, encoding='utf-8-sig')
    return subprocess.run(['powershell.exe', '-NoProfile', '-ExecutionPolicy', 'Bypass',
                           '-File', str(script)], capture_output=True, text=True,
                          errors='replace', timeout=45)


@pytest.mark.parametrize('engine,setup,switch,verify,events,success', [
    ('sqlite', 1, 0, 0, ['setup'], False),
    ('sqlite', 3, 0, 0, ['setup'], False),
    ('sqlite', 0, 1, 0, ['setup', 'switch'], False),
    ('sqlite', 0, 0, 1, ['setup', 'switch', 'verify'], False),
    ('sqlite', 0, 0, 0, ['setup', 'switch', 'verify'], True),
    ('postgresql', 0, 0, 0, ['setup', 'verify'], True),
    ('postgresql', 1, 0, 0, ['setup'], False),
    ('postgresql', 0, 0, 1, ['setup', 'verify'], False),
])
def test_database_stages_stop_on_failure_and_never_repeat_existing_postgres(
        tmp_path, engine, setup, switch, verify, events, success):
    result = run_ps(tmp_path, f"""
. {q(SCRIPT)} -DefineOnly
$script:events = New-Object 'Collections.Generic.List[string]'
function Get-InstallEngine {{ return '{engine}' }}
function Invoke-InstallChild {{ param($File,$Arguments)
    if (($Arguments -join '|') -match 'windows_database_setup.ps1') {{ $script:events.Add('setup'); return {setup} }}
    if (($Arguments -join '|') -match 'windows_database_switch.ps1') {{ $script:events.Add('switch'); return {switch} }}
    if (($Arguments -join '|') -match 'windows_install_verify.py') {{ $script:events.Add('verify'); return {verify} }}
    throw 'Unexpected child'
}}
$ok = $false
try {{ $code = Complete-DatabaseInstallation {q(tmp_path)}; $ok = $code -eq 0 }}
catch {{ Write-Host $_.Exception.Message }}
if ($ok -ne ${str(success).lower()}) {{ throw 'Wrong final status' }}
if (($script:events -join ',') -ne '{','.join(events)}') {{ throw ('Wrong stages: ' + ($script:events -join ',')) }}
Write-Host 'STAGES_OK'
""")
    assert result.returncode == 0, result.stdout + result.stderr
    assert 'STAGES_OK' in result.stdout
    assert ('TAYYOR: ishchi PostgreSQL' in result.stdout) == success
    assert 'Server SQLite da qoldi' not in result.stdout


@pytest.mark.parametrize('code', [0, 1, 2])
def test_real_bat_preserves_result_even_when_it_is_replaced(tmp_path, code):
    project = tmp_path / 'RestAron with spaces & (brackets)'
    (project / 'tools').mkdir(parents=True)
    bat = project / 'RESTARON_TOLIQ_ORNATISH.bat'
    shutil.copy2(ROOT / bat.name, bat)
    (project / 'tools/windows_full_install.ps1').write_text(f"""
param([string]$ProjectRoot, [switch]$NoPause)
if (-not $NoPause) {{ throw 'Arguments not forwarded' }}
if ((Get-Item -LiteralPath $ProjectRoot).FullName -ne {q(project)}) {{ throw 'Root quoted incorrectly' }}
Set-Content -LiteralPath (Join-Path $ProjectRoot 'RESTARON_TOLIQ_ORNATISH.bat') -Value '@echo MUST_NOT_RUN_CHANGED_BAT'
Write-Host 'CHILD_COMPLETED'
exit {code}
""", encoding='utf-8-sig')
    result = subprocess.run('cmd.exe /d /s /c ""' + str(bat) + '" -NoPause"',
                            capture_output=True, text=True, errors='replace', timeout=30)
    assert result.returncode == code, result.stdout + result.stderr
    assert 'CHILD_COMPLETED' in result.stdout
    assert 'MUST_NOT_RUN_CHANGED_BAT' not in result.stdout


def test_check_only_real_bat_and_real_frozen_package_never_change_venue_data(tmp_path):
    project = tmp_path / 'Read only venue'
    project.mkdir()
    spec = importlib.util.spec_from_file_location('builder', ROOT / 'tools/build_windows_update_package.py')
    builder = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(builder)
    for name in builder.FILES:
        file = project / name
        file.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(ROOT / name, file)
    venv.EnvBuilder(with_pip=False).create(project / 'backend/.venv')
    (project / 'frontend').mkdir()
    (project / 'frontend/package.json').write_text('{}')
    (project / 'server_manager.py').write_text('')
    (project / 'backend/.env').write_text('AUTO_SEED=false\n')
    (project / 'backend/restaron.db').write_bytes(b'venue fixture never touched')
    def git(*args):
        return subprocess.run(['git', '-C', str(project), *args], check=True,
                              capture_output=True, timeout=15)
    git('init', '-q', '-b', 'codex/audit-improvements-20261101')
    git('-c', 'user.name=Fixture', '-c', 'user.email=fixture@example.invalid',
        '-c', 'commit.gpgsign=false', 'commit', '--allow-empty', '-qm', 'Fixture')
    git('remote', 'add', 'origin', 'https://github.com/johodevv/restaron.git')
    git('config', 'branch.codex/audit-improvements-20261101.remote', 'origin')
    git('config', 'branch.codex/audit-improvements-20261101.merge', 'refs/heads/codex/pos-reporting-integration')
    files = [p for p in project.rglob('*') if p.is_file()]
    before = {p: hashlib.sha256(p.read_bytes()).hexdigest() for p in files}
    bat = project / 'RESTARON_TOLIQ_ORNATISH.bat'
    result = subprocess.run('cmd.exe /d /s /c ""' + str(bat) + '" -CheckOnly -NoPause"',
                            capture_output=True, text=True, errors='replace', timeout=60)
    assert result.returncode == 0, result.stdout + result.stderr
    assert 'PAKET VA PAPKA TEKSHIRILDI' in result.stdout
    assert before == {p: hashlib.sha256(p.read_bytes()).hexdigest() for p in files}
    assert not (project / 'backups').exists()


def test_after_update_check_only_is_rejected_before_changes(tmp_path):
    result = subprocess.run(['powershell.exe', '-NoProfile', '-ExecutionPolicy', 'Bypass',
        '-File', str(SCRIPT), '-ProjectRoot', str(tmp_path), '-AfterUpdate', '-CheckOnly', '-NoPause'],
        capture_output=True, text=True, errors='replace', timeout=15)
    assert result.returncode == 1
    assert 'Hech narsa ozgartirilmadi' in result.stdout
    assert not list(tmp_path.iterdir())


@pytest.mark.parametrize('failure,expected', [('setup', ['setup']), ('switch', ['setup', 'switch']),
    ('verify', ['setup', 'switch', 'verify']), ('none', ['setup', 'switch', 'verify'])])
def test_real_child_processes_propagate_failures_before_later_stages(tmp_path, failure, expected):
    project = tmp_path / 'Child process venue'
    (project / 'tools').mkdir(parents=True)
    venv.EnvBuilder(with_pip=False).create(project / 'backend/.venv')
    events = project / 'events.txt'
    for name, stage in [('windows_database_setup.ps1', 'setup'), ('windows_database_switch.ps1', 'switch')]:
        (project / 'tools' / name).write_text(
            f"param([string]$Action)\nAdd-Content -LiteralPath {q(events)} -Value '{stage}'\nexit {1 if failure == stage else 0}\n",
            encoding='utf-8-sig')
    (project / 'tools/windows_install_verify.py').write_text(
        "import sys\nfrom pathlib import Path\n"
        "if sys.argv[1]=='kind': print('sqlite')\n"
        f"else:\n Path({str(events)!r}).open('a').write('verify\\n')\n raise SystemExit({1 if failure == 'verify' else 0})\n")
    result = run_ps(tmp_path, f"""
. {q(SCRIPT)} -DefineOnly
try {{ $code = Complete-DatabaseInstallation {q(project)}; exit $code }}
catch {{ Write-Host $_.Exception.Message; exit 1 }}
""")
    assert result.returncode == (0 if failure == 'none' else 1), result.stdout + result.stderr
    assert events.read_text(encoding='utf-8-sig').splitlines() == expected
    assert ('TAYYOR: ishchi PostgreSQL' in result.stdout) == (failure == 'none')


def test_existing_install_lock_blocks_database_work_and_python_updater(tmp_path):
    probe = tmp_path / 'probe.py'
    probe.write_text(
        'import sys\nfrom pathlib import Path\n' + f'sys.path.insert(0, {str(ROOT)!r})\n'
        'from tools.windows_update import update_lock, UpdateError\n'
        f'try:\n with update_lock(Path({str(tmp_path)!r})):\n  raise RuntimeError("Lock bypassed")\n'
        'except UpdateError:\n print("PYTHON_LOCK_OK")\n')
    result = run_ps(tmp_path, f"""
. {q(SCRIPT)} -DefineOnly
function Get-InstallEngine {{ throw 'MUST_NOT_REACH_DATABASE' }}
$held = [IO.File]::Open((Join-Path {q(tmp_path)} 'update.server.lock'), [IO.FileMode]::OpenOrCreate,
    [IO.FileAccess]::ReadWrite, [IO.FileShare]::None)
try {{
    try {{ Complete-DatabaseInstallation {q(tmp_path)}; throw 'LOCK_BYPASSED' }}
    catch {{ if ($_.Exception.Message -match 'LOCK_BYPASSED|MUST_NOT') {{ throw }}; Write-Host 'INSTALL_LOCK_OK' }}
    & {q(sys.executable)} {q(probe)}
    if ($LASTEXITCODE -ne 0) {{ throw 'Python did not handle the existing install lock' }}
}} finally {{ $held.Dispose() }}
# Disposing the lock leaves subsequent attempts possible.
$again = [IO.File]::Open((Join-Path {q(tmp_path)} 'update.server.lock'), [IO.FileMode]::Open,
    [IO.FileAccess]::ReadWrite, [IO.FileShare]::None)
$again.Dispose()
""")
    assert result.returncode == 0, result.stdout + result.stderr
    assert 'INSTALL_LOCK_OK' in result.stdout and 'PYTHON_LOCK_OK' in result.stdout
