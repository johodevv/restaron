"""Windows installer recovery and prerequisite regressions (PowerShell 5.1)."""
import json
import os
from pathlib import Path
import shutil
import socket
import subprocess
from uuid import uuid4
import zipfile

import pytest

ROOT = Path(__file__).resolve().parents[1]
SETUP = ROOT / 'tools/windows_database_setup.ps1'
pytestmark = pytest.mark.skipif(os.name != 'nt' or not shutil.which('powershell.exe'),
                                reason='requires Windows PowerShell 5.1')


def q(path):
    return "'" + str(path).replace("'", "''") + "'"


def run_ps(tmp_path, code, timeout=30):
    wrapper = tmp_path / 'run.ps1'
    wrapper.write_text(code, encoding='utf-8-sig')
    # Background database processes can inherit stdout handles on Windows.
    # Files allow the launcher to exit without waiting for server pipe EOF.
    stdout, stderr = [tmp_path / (uuid4().hex + suffix) for suffix in ('.out', '.err')]
    with stdout.open('wb') as out, stderr.open('wb') as err:
        result = subprocess.run(['powershell.exe', '-NoProfile', '-ExecutionPolicy', 'Bypass',
                                  '-File', str(wrapper)], stdout=out, stderr=err, timeout=timeout)
    result.stdout = stdout.read_text(encoding='utf-8', errors='replace')
    result.stderr = stderr.read_text(encoding='utf-8', errors='replace')
    return result


def test_partial_legacy_install_is_preserved_and_new_attempt_is_unique(tmp_path):
    install = tmp_path / 'old install'
    (install / 'data').mkdir(parents=True)
    (install / 'pgsql/bin').mkdir(parents=True)
    old = install / 'pgsql/bin/postgres.exe'
    old.write_bytes(b'preserve old binaries')
    result = run_ps(tmp_path, f"""
. {q(SETUP)} -DefineOnly -InstallRoot {q(install)}
$one = Select-InstallWorkspace; $two = Select-InstallWorkspace
if ($one -eq $two -or -not $one.StartsWith((Join-Path $InstallRoot 'attempts'))) {{ throw 'Unsafe workspace' }}
if (Test-Path -LiteralPath $one) {{ throw 'Selection must not write' }}
Write-Host 'RECOVERY_OK'
""")
    assert result.returncode == 0, result.stdout + result.stderr
    assert 'RECOVERY_OK' in result.stdout
    assert old.read_bytes() == b'preserve old binaries'
    assert not list((install / 'data').iterdir())


@pytest.mark.parametrize('existing', ['PG_VERSION', 'hidden', 'credentials'])
def test_unknown_old_data_or_credentials_are_never_overwritten(tmp_path, existing):
    install = tmp_path / 'old install'
    (install / 'data').mkdir(parents=True)
    file = install / ('restaron_baza.env' if existing == 'credentials' else 'data/' + existing)
    file.write_bytes(b'do not change')
    result = run_ps(tmp_path, f"""
. {q(SETUP)} -DefineOnly -InstallRoot {q(install)}
try {{ Select-InstallWorkspace; throw 'MUST_HAVE_REJECTED' }}
catch {{ if ($_.Exception.Message -eq 'MUST_HAVE_REJECTED') {{ throw }}; Write-Host 'REJECTED_OK' }}
""")
    assert result.returncode == 0, result.stdout + result.stderr
    assert 'REJECTED_OK' in result.stdout
    assert file.read_bytes() == b'do not change'
    assert not (install / 'attempts').exists()


@pytest.mark.parametrize('code,ready,success', [(0, True, True), (3010, False, False),
    (1641, False, False), (1638, False, False), (1603, False, False), (0, False, False)])
def test_runtime_install_never_reboots_and_stops_if_not_ready(tmp_path, code, ready, success):
    result = run_ps(tmp_path, f"""
. {q(SETUP)} -DefineOnly -InstallRoot {q(tmp_path / 'database')}
$script:installed = $false
function Test-VcRuntime {{ return $script:installed }}
function Get-Archive {{ param($Name,$Url,$Sha256)
    if ($Url -notlike 'https://download.visualstudio.microsoft.com/*' -or $Sha256.Length -ne 64) {{ throw 'Unpinned source' }}
    return 'fixture.exe'
}}
function Get-AuthenticodeSignature {{ return [pscustomobject]@{{ Status = 'Valid'; SignerCertificate = [pscustomobject]@{{ Subject = 'CN=Microsoft Corporation, O=Microsoft Corporation, C=US' }} }} }}
function Invoke-Native {{ param($File,$Arguments)
    if ($File -ne 'fixture.exe' -or $Arguments -notcontains '/norestart' -or $Arguments -contains '/uninstall') {{ throw 'Unsafe execution' }}
    $script:installed = ${str(ready).lower()}
    return [pscustomobject]@{{ Code = {code}; Output = '' }}
}}
$succeeded = $false
try {{ Ensure-VcRuntime; $succeeded = $true }} catch {{ Write-Host $_.Exception.Message }}
if ($succeeded -ne ${str(success).lower()}) {{ throw 'Wrong prerequisite result' }}
if (Test-Path -LiteralPath $InstallRoot) {{ throw 'Database was touched' }}
Write-Host 'PREREQUISITE_OK'
""")
    assert result.returncode == 0, result.stdout + result.stderr
    assert 'PREREQUISITE_OK' in result.stdout


def test_unsigned_runtime_is_never_executed(tmp_path):
    result = run_ps(tmp_path, f"""
. {q(SETUP)} -DefineOnly
function Test-VcRuntime {{ return $false }}
function Get-Archive {{ return 'fixture.exe' }}
function Get-AuthenticodeSignature {{ return [pscustomobject]@{{ Status = 'NotSigned'; SignerCertificate = $null }} }}
function Invoke-Native {{ throw 'MUST_NOT_EXECUTE' }}
try {{ Ensure-VcRuntime; throw 'MUST_HAVE_REJECTED' }}
catch {{ if ($_.Exception.Message -match 'MUST_') {{ throw }}; Write-Host 'SIGNATURE_OK' }}
""")
    assert result.returncode == 0, result.stdout + result.stderr
    assert 'SIGNATURE_OK' in result.stdout


def test_healthy_runtime_never_downloads_or_installs(tmp_path):
    result = run_ps(tmp_path, f"""
. {q(SETUP)} -DefineOnly
function Test-VcRuntime {{ return $true }}
function Get-Archive {{ throw 'MUST_NOT_DOWNLOAD' }}
function Invoke-Native {{ throw 'MUST_NOT_EXECUTE' }}
Ensure-VcRuntime
Write-Host 'NO_INSTALL_OK'
""")
    assert result.returncode == 0, result.stdout + result.stderr
    assert 'NO_INSTALL_OK' in result.stdout


def test_real_native_setup_and_status_from_partial_install(tmp_path):
    """Real PostgreSQL/Redis binaries; no services, production app or .env used.

    Archive downloads are substituted with developer-provided extracted vendor
    binaries. All initialization, role creation, Cyrillic collation, auth,
    readiness, generated paths and second-run status checks are real.
    """
    pg_source = os.environ.get('RESTARON_TEST_PG_FILES')
    redis_source = os.environ.get('RESTARON_TEST_REDIS_FILES')
    if not pg_source or not redis_source:
        pytest.skip('set RESTARON_TEST_PG_FILES / RESTARON_TEST_REDIS_FILES to vendor binary folders')
    pg_source, redis_source = Path(pg_source), Path(redis_source)
    archive_pg, archive_redis = tmp_path / 'pg.zip', tmp_path / 'redis.zip'
    for source, archive, prefix in ((pg_source, archive_pg, 'pgsql/'), (redis_source, archive_redis, '')):
        with zipfile.ZipFile(archive, 'w', zipfile.ZIP_STORED) as z:
            for file in source.rglob('*'):
                if file.is_file() and file.suffix.lower() not in ('.log', '.pdb'):
                    z.write(file, prefix + file.relative_to(source).as_posix())
    install = tmp_path / 'database with spaces'
    project = tmp_path / 'isolated project'
    project.mkdir()
    (install / 'data').mkdir(parents=True)
    (install / 'pgsql').mkdir()
    marker = install / 'pgsql/old_marker'
    marker.write_text('preserved')
    # Reserve distinct local ports before setup. The fixture alone owns them.
    sockets = [socket.socket(), socket.socket()]
    for sock in sockets:
        sock.bind(('127.0.0.1', 0))
    pg_port, redis_port = [sock.getsockname()[1] for sock in sockets]
    for sock in sockets:
        sock.close()
    redis_pid = None
    try:
        result = run_ps(tmp_path, f"""
. {q(SETUP)} -DefineOnly -InstallRoot {q(install)} -NoService
$projectRoot = {q(project)}
$PgPorts = @({pg_port}); $RedisPorts = @({redis_port})
function Get-OtherServices {{ return @() }}
function Get-Archive {{ param($Name,$Url,$Sha256)
    if ($Name -like 'postgresql-*') {{ return {q(archive_pg)} }}
    if ($Name -like 'Redis-*') {{ return {q(archive_redis)} }}
    throw 'Runtime must already be ready on the native test host'
}}
$tokens=$null; $errors=$null
$ast=[Management.Automation.Language.Parser]::ParseFile({q(SETUP)}, [ref]$tokens, [ref]$errors)
if ($errors.Count) {{ throw 'Parse failure' }}
$body = @($ast.EndBlock.Statements | Where-Object {{ $_ -is [Management.Automation.Language.TryStatementAst] }})[-1]
Invoke-Expression $body.Extent.Text
""", timeout=180)
        assert result.returncode == 0, result.stdout + result.stderr
        info = json.loads((install / 'ornatish.json').read_text(encoding='utf-8-sig'))
        assert Path(info['data_dir']).is_relative_to(install / 'attempts')
        assert Path(info['pg_bin_dir']).is_relative_to(install / 'attempts')
        assert info['mode'] == 'process'
        assert marker.read_text() == 'preserved'
        assert not list((install / 'data').iterdir())
        # Read the PID only from the fixture's chosen port, never process names.
        pid_result = run_ps(tmp_path, f"(Get-NetTCPConnection -State Listen -LocalPort {redis_port}).OwningProcess | Select-Object -Unique")
        redis_pid = int(pid_result.stdout.strip())
        status = subprocess.run(['powershell.exe', '-NoProfile', '-ExecutionPolicy', 'Bypass',
            '-File', str(SETUP), '-InstallRoot', str(install), '-CheckOnly'],
            capture_output=True, text=True, errors='replace', timeout=30)
        assert status.returncode == 0, status.stdout + status.stderr
        assert not (project / 'backend/.env').exists()
    finally:
        for data in (install / 'attempts').glob('*/data'):
            bin_dir = data.parent / 'pgsql/bin'
            subprocess.run([str(bin_dir / 'pg_ctl.exe'), 'stop', '-D', str(data), '-m', 'fast', '-w'],
                           capture_output=True, timeout=30)
        # Only stop the exact PID acquired from the fixture port. If setup
        # failed earlier, acquire it from that same reserved port for cleanup.
        if redis_pid is None:
            found = run_ps(tmp_path, f"(Get-NetTCPConnection -State Listen -LocalPort {redis_port} -ErrorAction SilentlyContinue).OwningProcess | Select-Object -Unique")
            if found.stdout.strip().isdigit():
                redis_pid = int(found.stdout.strip())
        if redis_pid:
            stopped = run_ps(tmp_path, f"""
$process = Get-CimInstance Win32_Process -Filter 'ProcessId={redis_pid}'
if ($null -ne $process -and $process.ExecutablePath -and
    $process.ExecutablePath.StartsWith({q(str(install) + os.sep)}, [StringComparison]::OrdinalIgnoreCase)) {{
    Stop-Process -Id {redis_pid} -Force
}}
""")
            assert stopped.returncode == 0, stopped.stdout + stopped.stderr
