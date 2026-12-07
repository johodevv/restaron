# Windows PowerShell 5.1. Reuses the hash-checked, frozen update package.
param(
    [string]$ProjectRoot = [IO.Path]::GetFullPath((Join-Path $PSScriptRoot '..')),
    [switch]$CheckOnly,
    [switch]$AfterUpdate,
    [switch]$Confirmed,
    [switch]$NoPause,
    [switch]$DefineOnly
)
$ErrorActionPreference = 'Stop'
$env:PSModulePath = (Join-Path $PSHOME 'Modules') + ';' + $env:PSModulePath

function Invoke-InstallChild([string]$File, [string[]]$Arguments) {
    & $File @Arguments | ForEach-Object { Write-Host $_ }
    return $LASTEXITCODE
}

function Get-InstallEngine([string]$Root) {
    $python = Join-Path $Root 'backend\.venv\Scripts\python.exe'
    $value = @(& $python -X utf8 (Join-Path $Root 'tools\windows_install_verify.py') kind --root $Root)
    if ($LASTEXITCODE -ne 0) { throw 'Joriy baza turi oqilmadi. Kochirish boshlanmadi.' }
    $engine = ($value -join '').Trim()
    if ($engine -notin @('sqlite', 'postgresql')) { throw 'Joriy baza turi tasdiqlanmadi. Kochirish boshlanmadi.' }
    return $engine
}

function Complete-DatabaseInstallation([string]$Root) {
    # Share the updater's lock: a second update must not replace code while
    # database setup/migration is running, and two installers must not race.
    try {
        $lock = [IO.File]::Open((Join-Path $Root 'update.server.lock'),
            [IO.FileMode]::OpenOrCreate, [IO.FileAccess]::ReadWrite, [IO.FileShare]::None)
    } catch [IO.IOException] {
        throw 'Boshqa yangilash yoki toliq ornatish ishlamoqda, yoki lock fayliga ruxsat yoq. Ikkinchi ornatish boshlanmadi.'
    }
    try {
    $shell = Join-Path $env:SystemRoot 'System32\WindowsPowerShell\v1.0\powershell.exe'
    $python = Join-Path $Root 'backend\.venv\Scripts\python.exe'
    $engine = Get-InstallEngine $Root
    Write-Host ('Joriy baza sozlamasi: ' + $engine)
    Write-Host '[2/3] PostgreSQL va Redis ornatish / tekshirish...'
    $code = Invoke-InstallChild $shell @('-NoProfile', '-ExecutionPolicy', 'Bypass', '-File',
        (Join-Path $Root 'tools\windows_database_setup.ps1'))
    if ($code -ne 0) {
        throw 'XATO [2/3]: baza ornatish tugamadi. Kochirish boshlanmadi. RESTARON_BAZA_ORNATISH.txt jurnalini tekshiring.'
    }
    if ($engine -eq 'sqlite') {
        Write-Host '[3/3] SQLite PostgreSQL ga kochirilmoqda va solishtirilmoqda...'
        $code = Invoke-InstallChild $shell @('-NoProfile', '-ExecutionPolicy', 'Bypass', '-File',
            (Join-Path $Root 'tools\windows_database_switch.ps1'), '-Action', 'switch')
        if ($code -ne 0) {
            throw 'XATO [3/3]: otish tasdiqlanmadi. Haqiqiy holatni backups\p7 jurnalidan tekshiring; avtomatik takroriy kochirish bajarilmadi.'
        }
    } else { Write-Host '[3/3] PostgreSQL allaqachon tanlangan; qayta kochirilmaydi.' }
    # A successful migration exit code or .env edit alone does not prove that
    # the restarted server actually uses PostgreSQL.
    $code = Invoke-InstallChild $python @('-X', 'utf8', (Join-Path $Root 'tools\windows_install_verify.py'), 'verify', '--root', $Root)
    if ($code -ne 0) {
        throw 'Yakuniy PostgreSQL/Redis/server tekshiruvi otmadi. TAYYOR deb tasdiqlanmadi; baza allaqachon almashtirilgan bolishi mumkin. backups\p7 jurnalini tekshiring.'
    }
    Write-Host 'TAYYOR: ishchi PostgreSQL, Redis va lokal server tekshirildi.' -ForegroundColor Green
    return 0
    } finally { $lock.Dispose() }
}

function Invoke-FullInstallation([string]$Root, [switch]$ReadOnly) {
    $Root = [IO.Path]::GetFullPath($Root)
    foreach ($relative in @('.git', 'backend\.env', 'backend\.venv\Scripts\python.exe',
            'tools\build_windows_update_package.py', 'tools\windows_package_start.ps1',
            'tools\windows_release_target.py', 'tools\windows_install_verify.py')) {
        if (-not (Test-Path -LiteralPath (Join-Path $Root $relative))) {
            throw ('Vosita yoki ishchi loyiha topilmadi: ' + $relative + '. Avval yangi paketdagi 1_YANGILASH.bat ni bajaring.')
        }
    }
    $python = Join-Path $Root 'backend\.venv\Scripts\python.exe'
    $folder = Join-Path ([IO.Path]::GetTempPath()) ('RestAron_full_install_' + [Guid]::NewGuid().ToString('N'))
    New-Item -ItemType Directory -Path $folder | Out-Null
    $archive = Join-Path $folder 'update.zip'
    $code = Invoke-InstallChild $python @('-X', 'utf8', (Join-Path $Root 'tools\build_windows_update_package.py'), $archive)
    if ($code -ne 0) { throw 'Yangilashning alohida nusxasi tayyorlanmadi. Server va baza ozgartirilmadi.' }
    $package = Join-Path $folder 'package'
    Expand-Archive -LiteralPath $archive -DestinationPath $package
    $arguments = @('-NoProfile', '-ExecutionPolicy', 'Bypass', '-File',
        (Join-Path $package 'boshlash.ps1'), '-ProjectRoot', $Root, '-DatabaseSetup')
    if ($ReadOnly) { $arguments += '-CheckOnly' }
    Write-Host '[1/3] Audit tarmogidan xavfsiz yangilash...'
    # This copy survives replacement of the live BAT and scripts by the update.
    Invoke-InstallChild (Join-Path $env:SystemRoot 'System32\WindowsPowerShell\v1.0\powershell.exe') $arguments
}

if ($DefineOnly) { return }
$code = 1
try {
    if ($AfterUpdate -and $CheckOnly) { throw 'AfterUpdate va CheckOnly birga berilmaydi. Hech narsa ozgartirilmadi.' }
    if ($AfterUpdate) {
        $principal = New-Object Security.Principal.WindowsPrincipal([Security.Principal.WindowsIdentity]::GetCurrent())
        if (-not $principal.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)) {
            throw 'Baza ornatish administrator huquqini talab qiladi. Toliq BAT yoki yangi paket orqali boshlang.'
        }
        $code = Complete-DatabaseInstallation $ProjectRoot
    } else {
        if (-not $CheckOnly -and -not $Confirmed) {
            Write-Host 'Savdo tugagach bajaring. Server qisqa toxtaydi. Internet kerak.'
            if ((Read-Host 'Boshlash uchun ha yozing') -ine 'ha') { throw 'Bekor qilindi. Server va baza ozgartirilmadi.' }
        }
        $code = Invoke-FullInstallation $ProjectRoot -ReadOnly:$CheckOnly
    }
} catch {
    Write-Host ('XATO: ' + $_.Exception.Message) -ForegroundColor Red
    $code = 1
} finally {
    if (-not $CheckOnly -and -not $NoPause) {
        Write-Host ('Yakuniy kod: ' + $code + ' (0 - tayyor; 2 - lokal tayyor, domen tasdiqlanmadi; 1 - xato).')
        [void](Read-Host 'Oynani yopish uchun Enter bosing')
    }
}
exit $code
