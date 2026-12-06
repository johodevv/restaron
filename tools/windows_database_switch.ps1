param([ValidateSet('check', 'switch', 'rollback')][string]$Action = 'check',
      [switch]$AllowLegacy, [switch]$ResetTarget, [switch]$DiscardNewData, [switch]$Elevated)
# Windows PowerShell 5.1 launcher for P7. restaron_baza.env is readable by administrators only, so every action elevates.
$ErrorActionPreference = 'Stop'
$projectRoot = [IO.Path]::GetFullPath((Join-Path $PSScriptRoot '..'))
$env:PYTHONIOENCODING = 'utf-8'
$env:PYTHONDONTWRITEBYTECODE = '1'
$python = Join-Path $projectRoot 'backend\.venv\Scripts\python.exe'
$runner = Join-Path $PSScriptRoot 'windows_database_switch.py'
$logDir = Join-Path $projectRoot 'backups\p7'
$code = 1
try {
    $identity = [Security.Principal.WindowsIdentity]::GetCurrent()
    $principal = New-Object Security.Principal.WindowsPrincipal($identity)
    if (-not $principal.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)) {
        $arguments = '-NoProfile -ExecutionPolicy Bypass -File "{0}" -Action {1} -Elevated' -f $PSCommandPath, $Action
        if ($AllowLegacy) { $arguments += ' -AllowLegacy' }
        if ($ResetTarget) { $arguments += ' -ResetTarget' }
        if ($DiscardNewData) { $arguments += ' -DiscardNewData' }
        $elevated = Start-Process -FilePath (Join-Path $env:SystemRoot 'System32\WindowsPowerShell\v1.0\powershell.exe') `
            -ArgumentList $arguments -Verb RunAs -Wait -PassThru
        exit $elevated.ExitCode
    }
    if (-not (Test-Path -LiteralPath $python -PathType Leaf)) {
        throw 'Python muhiti topilmadi. Avval 1_BIRINCHI_ORNATISH.bat ni bajaring.'
    }
    if (-not (Test-Path -LiteralPath $runner -PathType Leaf)) {
        throw 'tools\windows_database_switch.py topilmadi. Paketni toliq oching.'
    }
    New-Item -ItemType Directory -Force -Path $logDir | Out-Null
    # The tool prints no passwords or connection addresses, so the transcript is safe to send.
    Start-Transcript -LiteralPath (Join-Path $logDir ('jurnal_{0}_{1}.txt' -f $Action, (Get-Date -Format 'yyyyMMdd_HHmmss'))) | Out-Null
    try {
        Set-Location -LiteralPath $projectRoot
        $arguments = @('-X', 'utf8', '-u', $runner, $Action)
        if ($AllowLegacy) { $arguments += '--allow-legacy' }
        if ($ResetTarget) { $arguments += '--reset-target' }
        if ($DiscardNewData) { $arguments += '--discard-new-data' }
        & $python @arguments
        $code = $LASTEXITCODE
    } finally {
        Stop-Transcript | Out-Null
    }
} catch {
    Write-Host ('XATO: ' + $_.Exception.Message) -ForegroundColor Red
    $code = 1
}
if ($Elevated) {
    Write-Host ''
    Write-Host ('Yakuniy kod: {0} (0 - tugadi; 1 - xato yoki rad etildi).' -f $code)
    Write-Host 'Jurnal: backups\p7\'
    Read-Host 'Oynani yopish uchun Enter ni bosing' | Out-Null
}
exit $code
