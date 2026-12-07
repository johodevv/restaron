param([string]$ProjectRoot, [switch]$CheckOnly, [switch]$DatabaseSetup)
# Windows PowerShell 5.1. This script runs from the extracted update package.
$ErrorActionPreference = 'Stop'
# A parent PowerShell 7 session can pass its module path to Windows PowerShell.
# Prefer the modules shipped with the shell actually executing this launcher.
$env:PSModulePath = (Join-Path $PSHOME 'Modules') + ';' + $env:PSModulePath
$transcribing = $false
try {
    $allowed = @('RESTARON_YANGILASH.bat', 'tools/windows_update.py', 'tools/windows_update.ps1', 'tools/windows_release_target.py',
        'tools/windows_autostart.py', 'tools/preupdate_backup.py', 'backend/tools/recovery_bundle.py',
        'RESTARON_TOLIQ_ORNATISH.bat', 'tools/windows_full_install.ps1', 'tools/windows_install_verify.py',
        'tools/build_windows_update_package.py', 'tools/windows_package_start.ps1')
    $manifest = Get-Content -LiteralPath (Join-Path $PSScriptRoot 'manifest.json') -Raw | ConvertFrom-Json
    if ($manifest.minimum_commit -notmatch '^[0-9a-f]{40}$') { throw 'Paket versiyasi tasdiqlanmadi. ZIP ni qayta yuklang.' }
    if (@($manifest.files.PSObject.Properties).Count -ne $allowed.Count) { throw 'Paket tarkibi mos emas.' }
    foreach ($name in $allowed) {
        $source = Join-Path (Join-Path $PSScriptRoot 'payload') $name
        if (-not (Test-Path -LiteralPath $source -PathType Leaf)) { throw "Paket toliq emas: $name" }
        if ((Get-FileHash -LiteralPath $source -Algorithm SHA256).Hash -ne $manifest.files.$name) {
            throw "Paket fayli buzilgan: $name. ZIP ni qayta yuklang."
        }
    }
    if (-not $ProjectRoot) {
        if (Test-Path -LiteralPath 'C:\RestAron\backend\.env') { $ProjectRoot = 'C:\RestAron' }
        else {
            Add-Type -AssemblyName System.Windows.Forms
            $picker = New-Object System.Windows.Forms.FolderBrowserDialog
            $picker.Description = 'Hozir ishlayotgan RestAron papkasini tanlang (backend va frontend joylashgan papka).'
            $picker.ShowNewFolderButton = $false
            if ($picker.ShowDialog() -ne [System.Windows.Forms.DialogResult]::OK) { throw 'Papka tanlanmadi.' }
            $ProjectRoot = $picker.SelectedPath
            $picker.Dispose()
        }
    }
    $ProjectRoot = (Get-Item -LiteralPath $ProjectRoot).FullName
    foreach ($name in @('.git','backend/.env','backend/.venv/Scripts/python.exe','server_manager.py','frontend/package.json')) {
        if (-not (Test-Path -LiteralPath (Join-Path $ProjectRoot $name))) { throw "Ishchi loyiha topilmadi: $name. Tanlangan papka: $ProjectRoot" }
    }
    Get-Command git -ErrorAction Stop | Out-Null
    $python = Join-Path $ProjectRoot 'backend\.venv\Scripts\python.exe'
    $targetHelper = Join-Path $PSScriptRoot 'payload\tools\windows_release_target.py'
    & $python -X utf8 $targetHelper check --root $ProjectRoot
    if ($LASTEXITCODE -ne 0) { throw 'GitHub target tekshiruvi otmadi. Server yangilanmadi.' }
    Write-Host "Ishchi papka: $ProjectRoot"
    if ($CheckOnly) {
        Write-Host 'PAKET VA PAPKA TEKSHIRILDI. Fayllar ozgarmadi. GitHub kirishi va yangilash hali bajarilmadi.' -ForegroundColor Green
        exit 0
    }
    $identity = [Security.Principal.WindowsIdentity]::GetCurrent()
    $principal = New-Object Security.Principal.WindowsPrincipal($identity)
    if (-not $principal.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)) {
        $arguments = '-NoProfile -ExecutionPolicy Bypass -File "{0}" -ProjectRoot "{1}"' -f $PSCommandPath, $ProjectRoot
        if ($DatabaseSetup) { $arguments += ' -DatabaseSetup' }
        $elevated = Start-Process -FilePath (Join-Path $env:SystemRoot 'System32\WindowsPowerShell\v1.0\powershell.exe') -ArgumentList $arguments -Verb RunAs -Wait -PassThru
        exit $elevated.ExitCode
    }
    $env:PYTHONIOENCODING = 'utf-8'
    $env:PYTHONDONTWRITEBYTECODE = '1'
    Set-Location -LiteralPath $ProjectRoot
    $logFolder = Join-Path $ProjectRoot ('backups\paket_' + (Get-Date -Format 'yyyyMMdd_HHmmss_fff'))
    New-Item -ItemType Directory -Path $logFolder | Out-Null
    Start-Transcript -LiteralPath (Join-Path $logFolder 'paket.log') | Out-Null
    $transcribing = $true
    # Copy only named updater helpers; never copy a database, .env or menu assets.
    foreach ($name in $allowed) {
        $target = Join-Path $ProjectRoot $name
        if (Test-Path -LiteralPath $target) {
            $old = Join-Path (Join-Path $logFolder 'old_helpers') $name
            New-Item -ItemType Directory -Path (Split-Path $old) -Force | Out-Null
            Copy-Item -LiteralPath $target -Destination $old
        }
        New-Item -ItemType Directory -Path (Split-Path $target) -Force | Out-Null
        Copy-Item -LiteralPath (Join-Path (Join-Path $PSScriptRoot 'payload') $name) -Destination $target -Force
    }
    $shell = Join-Path $env:SystemRoot 'System32\WindowsPowerShell\v1.0\powershell.exe'
    $updater = Join-Path $ProjectRoot 'tools\windows_update.ps1'
    Write-Host 'Taomlar, kategoriyalar, sozlamalar va cheklar zaxiralanmoqda...'
    & (Join-Path $ProjectRoot 'backend\.venv\Scripts\python.exe') -X utf8 (Join-Path $ProjectRoot 'tools\preupdate_backup.py')
    if ($LASTEXITCODE -ne 0) { throw 'Zaxira tasdiqlanmadi. Yangilash bajarilmadi.' }
    & $python -X utf8 $targetHelper repair --root $ProjectRoot --backup-dir $logFolder --minimum-commit $manifest.minimum_commit
    if ($LASTEXITCODE -ne 0) { throw 'GitHub audit target olinmadi. Server yangilanmadi.' }
    & $shell -NoProfile -ExecutionPolicy Bypass -File $updater -CheckOnly
    if ($LASTEXITCODE -ne 0) { throw 'Dastlabki tekshiruvdan otmadi. Server yangilanmadi.' }
    & $shell -NoProfile -ExecutionPolicy Bypass -File $updater
    $result = $LASTEXITCODE
    if ($result -notin @(0, 2)) { throw "Yangilash tasdiqlanmadi. Jurnal: $logFolder" }
    Write-Host 'YANGILASH TUGADI. Lokal server tekshirildi; Windows yoqilganda avtomatik boshlanish sozlandi.' -ForegroundColor Green
    if ($result -eq 2) { Write-Host 'Domen javobi tasdiqlanmadi. Lokal saytni tekshiring.' -ForegroundColor Yellow }
    if ($DatabaseSetup) {
        & $shell -NoProfile -ExecutionPolicy Bypass -File (Join-Path $ProjectRoot 'tools\windows_full_install.ps1') -ProjectRoot $ProjectRoot -AfterUpdate -NoPause
        if ($LASTEXITCODE -ne 0) { throw 'Toliq ornatish tasdiqlanmadi. Yuqoridagi aniq bosqich xatosi va backups\p7 jurnalini tekshiring.' }
    }
    Write-Host 'Brauzerda http://localhost:8000 ni oching. Eski sahifada Ctrl+F5 bosing.'
    exit $result
} catch {
    Write-Host ('XATO: ' + $_.Exception.Message) -ForegroundColor Red
    exit 1
} finally {
    if ($transcribing) { Stop-Transcript | Out-Null }
}
