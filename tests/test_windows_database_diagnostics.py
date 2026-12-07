"""Exercise read-only venue diagnostics in real Windows PowerShell 5.1."""
import hashlib
import os
from pathlib import Path
import shutil
import subprocess

import pytest

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / 'tools/windows_database_diagnostics.ps1'
pytestmark = pytest.mark.skipif(os.name != 'nt' or not shutil.which('powershell.exe'),
                                reason='requires Windows PowerShell 5.1')


def run_ps(script, tmp_path):
    wrapper = tmp_path / 'run.ps1'
    # PS 5.1 requires a BOM when a script contains Cyrillic test fixtures.
    wrapper.write_text(script, encoding='utf-8-sig')
    return subprocess.run(['powershell.exe', '-NoProfile', '-ExecutionPolicy', 'Bypass',
                           '-File', str(wrapper)], capture_output=True, text=True,
                          errors='replace', timeout=30)


def quoted(path):
    return "'" + str(path).replace("'", "''") + "'"


def test_crash_xml_is_language_independent_and_excludes_unrelated_events(tmp_path):
    result = run_ps(fr"""
. {quoted(SCRIPT)} -DefineOnly
$record = [pscustomobject]@{{ TimeCreated = [datetime]'2026-12-07T23:54:00' }}
$record | Add-Member ScriptMethod ToXml {{ '<Event><EventData><Data Name="AppName">postgres.exe</Data><Data Name="ModuleName">C:\Windows\System32\VCRUNTIME140.dll</Data><Data Name="ModuleVersion">14.30.30704.0</Data><Data Name="ExceptionCode">c0000005</Data><Data Name="Secret">MUST_NOT_COPY</Data></EventData></Event>' }}
$summary = Get-PostgresCrashSummary $record
if ($summary.app -ne 'postgres.exe' -or $summary.module -ne 'VCRUNTIME140.dll' -or
    $summary.exception -ne 'c0000005' -or $summary.module_version -ne '14.30.30704.0') {{ throw 'Wrong summary' }}
if (($summary | ConvertTo-Json) -match 'MUST_NOT_COPY|System32') {{ throw 'Private data leaked' }}
$record | Add-Member ScriptMethod ToXml {{ '<Event><EventData><Data Name="AppName">other.exe</Data></EventData></Event>' }} -Force
if ($null -ne (Get-PostgresCrashSummary $record)) {{ throw 'Unrelated event included' }}
Write-Host 'XML_CHECK_OK'
""", tmp_path)
    assert result.returncode == 0, result.stdout + result.stderr
    assert 'XML_CHECK_OK' in result.stdout


def test_report_never_runs_database_programs_or_reads_secrets(tmp_path):
    project = tmp_path / 'venue project'
    install = tmp_path / 'venue database'
    (project / 'backend').mkdir(parents=True)
    (install / 'pgsql/bin').mkdir(parents=True)
    # Deliberately not executable: diagnostic must only inspect file metadata.
    for name in ('postgres.exe', 'initdb.exe'):
        (install / 'pgsql/bin' / name).write_bytes(b'not an executable')
    secret = 'DO_NOT_PRINT_venue_password'
    for file in (project / 'backend/.env', install / 'restaron_baza.env'):
        file.write_text(secret)
    database = project / 'backend/restaron.db'
    database.write_bytes(b'unchanged database')
    if shutil.which('git'):
        def git(*args):
            return subprocess.run(['git', '-C', str(project), *args], check=True,
                                  capture_output=True, timeout=15)
        git('init', '-q', '-b', 'codex/audit-improvements-20261101')
        git('config', 'remote.origin.url', 'https://' + secret + '@github.com/johodevv/restaron.git')
        git('config', 'branch.codex/audit-improvements-20261101.remote', 'origin')
        git('config', 'branch.codex/audit-improvements-20261101.merge', 'refs/heads/codex/pos-reporting-integration')
    files = [p for folder in (project, install) for p in folder.rglob('*') if p.is_file()]
    before = {p: hashlib.sha256(p.read_bytes()).hexdigest() for p in files}
    output = tmp_path / 'diagnostics.txt'
    result = run_ps(f"""
function Get-WinEvent {{ throw 'access denied' }}
& {quoted(SCRIPT)} -ProjectRoot {quoted(project)} -InstallRoot {quoted(install)} -OutputPath {quoted(output)}
exit $LASTEXITCODE
""", tmp_path)
    assert result.returncode == 0, result.stdout + result.stderr
    report = output.read_text(encoding='utf-8-sig')
    assert secret not in report + result.stdout + result.stderr
    assert 'Xatolar jurnali oqilmadi' in report
    assert 'Bu tekshiruv hech narsa ornatmadi' in report
    if shutil.which('git'):
        assert 'merge=refs/heads/codex/pos-reporting-integration' in report
    assert before == {p: hashlib.sha256(p.read_bytes()).hexdigest() for p in files}
    assert set(files) == {p for folder in (project, install) for p in folder.rglob('*') if p.is_file()}


def test_missing_installation_is_reported_without_creating_it(tmp_path):
    output = tmp_path / 'diagnostics.txt'
    result = run_ps(f"""
function Get-WinEvent {{ return @() }}
& {quoted(SCRIPT)} -ProjectRoot {quoted(tmp_path / 'absent project')} -InstallRoot {quoted(tmp_path / 'absent database')} -OutputPath {quoted(output)}
exit $LASTEXITCODE
""", tmp_path)
    assert result.returncode == 0, result.stdout + result.stderr
    report = output.read_text(encoding='utf-8-sig')
    assert 'postgres.exe: topilmadi' in report
    assert 'Mos xato topilmadi' in report
    assert not (tmp_path / 'absent project').exists()
    assert not (tmp_path / 'absent database').exists()


def test_installer_and_diagnostics_parse_in_windows_powershell(tmp_path):
    result = run_ps(f"""
foreach ($path in @({quoted(SCRIPT)}, {quoted(ROOT / 'tools/windows_database_setup.ps1')})) {{
    $tokens = $null; $errors = $null
    [void][Management.Automation.Language.Parser]::ParseFile($path, [ref]$tokens, [ref]$errors)
    if ($errors.Count) {{ throw ($errors | Out-String) }}
}}
Write-Host 'PARSE_OK'
""", tmp_path)
    assert result.returncode == 0, result.stdout + result.stderr
    assert 'PARSE_OK' in result.stdout
