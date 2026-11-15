param([string]$ProjectRoot, [switch]$CheckOnly)
# Windows PowerShell 5.1. This script runs from the extracted update package.
$ErrorActionPreference = 'Stop'
# A parent PowerShell 7 session can pass its module path to Windows PowerShell.
# Prefer the modules shipped with the shell actually executing this launcher.
$env:PSModulePath = (Join-Path $PSHOME 'Modules') + ';' + $env:PSModulePath
$transcribing = $false
try {
    $allowed = @('RESTARON_YANGILASH.bat', 'tools/windows_update.py', 'tools/windows_update.ps1',
        'tools/windows_autostart.py', 'tools/preupdate_backup.py', 'backend/tools/recovery_bundle.py')
    $manifest = Get-Content -LiteralPath (Join-Path $PSScriptRoot 'manifest.json') -Raw | ConvertFrom-Json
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
    $upstream = & git -C $ProjectRoot rev-parse --abbrev-ref --symbolic-full-name '@{upstream}'
    if ($LASTEXITCODE -ne 0 -or $upstream -ne 'origin/codex/audit-improvements-20261101') {
        throw 'GitHub tarmogi kutilgan tarmoqqa mos emas. Natijani dasturchiga yuboring.'
    }
    $remote = & git -C $ProjectRoot remote get-url origin
    if ($LASTEXITCODE -ne 0 -or $remote -notin @('https://github.com/johodevv/restaron','https://github.com/johodevv/restaron.git','git@github.com:johodevv/restaron.git')) {
        throw 'GitHub loyiha manzili mos emas.'
    }
    Write-Host "Ishchi papka: $ProjectRoot"
    if ($CheckOnly) {
        Write-Host 'PAKET VA PAPKA TEKSHIRILDI. Fayllar ozgarmadi. GitHub kirishi va yangilash hali bajarilmadi.' -ForegroundColor Green
        exit 0
    }
    $identity = [Security.Principal.WindowsIdentity]::GetCurrent()
    $principal = New-Object Security.Principal.WindowsPrincipal($identity)
    if (-not $principal.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)) {
        $arguments = '-NoProfile -ExecutionPolicy Bypass -File "{0}" -ProjectRoot "{1}"' -f $PSCommandPath, $ProjectRoot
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
    # Copy only six named updater helpers; never copy a database, .env or menu assets.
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
    & $shell -NoProfile -ExecutionPolicy Bypass -File $updater -CheckOnly
    if ($LASTEXITCODE -ne 0) { throw 'Dastlabki tekshiruvdan otmadi. Server yangilanmadi.' }
    Write-Host 'Taomlar, kategoriyalar, sozlamalar va cheklar zaxiralanmoqda...'
    & (Join-Path $ProjectRoot 'backend\.venv\Scripts\python.exe') -X utf8 (Join-Path $ProjectRoot 'tools\preupdate_backup.py')
    if ($LASTEXITCODE -ne 0) { throw 'Zaxira tasdiqlanmadi. Yangilash bajarilmadi.' }
    & $shell -NoProfile -ExecutionPolicy Bypass -File $updater
    $result = $LASTEXITCODE
    if ($result -notin @(0, 2)) { throw "Yangilash tasdiqlanmadi. Jurnal: $logFolder" }
    Write-Host 'YANGILASH TUGADI. Lokal server tekshirildi; Windows yoqilganda avtomatik boshlanish sozlandi.' -ForegroundColor Green
    if ($result -eq 2) { Write-Host 'Domen javobi tasdiqlanmadi. Lokal saytni tekshiring.' -ForegroundColor Yellow }
    Write-Host 'Brauzerda http://localhost:8000 ni oching. Eski sahifada Ctrl+F5 bosing.'
    exit $result
} catch {
    Write-Host ('XATO: ' + $_.Exception.Message) -ForegroundColor Red
    exit 1
} finally {
    if ($transcribing) { Stop-Transcript | Out-Null }
}
