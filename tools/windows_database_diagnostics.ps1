# Windows PowerShell 5.1. Read-only diagnosis; never imports the app, reads passwords,
# connects to a database, runs postgres/initdb, changes Git, or changes a service.
param(
    [string]$ProjectRoot = 'C:\RestAron',
    [string]$InstallRoot = 'C:\RestAronDB',
    [string]$OutputPath = '',
    [switch]$DefineOnly
)
$ErrorActionPreference = 'Stop'
$env:PSModulePath = (Join-Path $PSHOME 'Modules') + ';' + $env:PSModulePath

function Get-PostgresCrashSummary($Record) {
    # Parse named XML fields, not the localized Russian/English message. Do not
    # include command lines, complete messages, user names or connection strings.
    [xml]$xml = $Record.ToXml()
    $values = @{}
    foreach ($field in $xml.Event.EventData.Data) {
        $values[[string]$field.Name] = [string]$field.InnerText
    }
    if ([IO.Path]::GetFileName($values['AppName']) -notin @('postgres.exe', 'initdb.exe')) { return }
    [pscustomobject]@{
        time = $Record.TimeCreated.ToString('s')
        app = [IO.Path]::GetFileName($values['AppName'])
        module = [IO.Path]::GetFileName($values['ModuleName'])
        module_version = $values['ModuleVersion']
        exception = $values['ExceptionCode']
    }
}

function Read-GitValue([string]$Root, [string[]]$Arguments) {
    # Only callers' fixed config keys are queried. Native stderr can contain a
    # credential-bearing URL, so never copy it to the diagnostic report.
    $previous = $ErrorActionPreference
    try {
        $ErrorActionPreference = 'Continue'
        $result = @(& git -C $Root @Arguments 2>$null)
        $code = $LASTEXITCODE
    } finally { $ErrorActionPreference = $previous }
    if ($code -ne 0) { return '(topilmadi)' }
    $value = ($result -join '').Trim()
    if ($value -notmatch '^[A-Za-z0-9/._-]+$') { return '(yashirildi)' }
    return $value
}

if ($DefineOnly) { return }

$lines = New-Object 'Collections.Generic.List[string]'
function Add-Line([string]$Text) { $lines.Add($Text); Write-Host $Text }
try {
    if (-not $OutputPath) {
        $desktop = [Environment]::GetFolderPath('Desktop')
        if (-not $desktop -or -not (Test-Path -LiteralPath $desktop -PathType Container)) { $desktop = $env:TEMP }
        $OutputPath = Join-Path $desktop ('RESTARON_BAZA_DIAGNOSTIKA_' + (Get-Date -Format 'yyyyMMdd_HHmmss') + '.txt')
    }
    Add-Line 'RESTARON: FAQAT BAZA DIAGNOSTIKASI'
    Add-Line ('Vaqt: ' + (Get-Date -Format s))
    Add-Line ('Windows: ' + [Environment]::OSVersion.VersionString)
    Add-Line ('64 bit: ' + [Environment]::Is64BitOperatingSystem)
    Add-Line ('PowerShell: ' + $PSVersionTable.PSVersion)
    Add-Line 'Baza, .env, xizmatlar, Git va dastur fayllari ozgartirilmaydi.'
    Add-Line ''

    Add-Line 'Visual C++ x64:'
    $runtime = Get-ItemProperty -LiteralPath 'HKLM:\SOFTWARE\Microsoft\VisualStudio\14.0\VC\Runtimes\x64' -ErrorAction SilentlyContinue
    if ($null -ne $runtime) { Add-Line ('Installed={0}; Version={1}' -f $runtime.Installed, $runtime.Version) }
    else { Add-Line 'Registryda VC++ x64 yozuvi topilmadi (bu sababni yolgiz ozi tasdiqlamaydi).' }
    foreach ($name in @('vcruntime140.dll', 'vcruntime140_1.dll', 'msvcp140.dll', 'ucrtbase.dll')) {
        $file = Join-Path $env:SystemRoot ('System32\' + $name)
        if (Test-Path -LiteralPath $file -PathType Leaf) {
            Add-Line ('{0}: {1}' -f $name, (Get-Item -LiteralPath $file).VersionInfo.FileVersion)
        } else { Add-Line ($name + ': topilmadi') }
    }

    Add-Line ''
    Add-Line 'RestAron PostgreSQL fayllari (ishga tushirilmaydi):'
    foreach ($name in @('postgres.exe', 'initdb.exe')) {
        $file = Join-Path $InstallRoot ('pgsql\bin\' + $name)
        if (Test-Path -LiteralPath $file -PathType Leaf) {
            $item = Get-Item -LiteralPath $file
            Add-Line ('{0}: version={1}; SHA256={2}' -f $name, $item.VersionInfo.FileVersion, (Get-FileHash -LiteralPath $file -Algorithm SHA256).Hash)
        } else { Add-Line ($name + ': topilmadi') }
    }
    Add-Line ('PG_VERSION mavjud: ' + (Test-Path -LiteralPath (Join-Path $InstallRoot 'data\PG_VERSION')))
    Add-Line ('ornatish.json mavjud: ' + (Test-Path -LiteralPath (Join-Path $InstallRoot 'ornatish.json')))
    Add-Line ('restaron_baza.env mavjud: ' + (Test-Path -LiteralPath (Join-Path $InstallRoot 'restaron_baza.env')))

    Add-Line ''
    Add-Line 'Git yangilash yo''nalishi (faqat nomlar; URL va tokenlar yozilmaydi):'
    if ((Get-Command git -ErrorAction SilentlyContinue) -and (Test-Path -LiteralPath (Join-Path $ProjectRoot '.git'))) {
        $branch = Read-GitValue $ProjectRoot @('symbolic-ref', '--quiet', '--short', 'HEAD')
        Add-Line ('branch=' + $branch)
        Add-Line ('commit=' + (Read-GitValue $ProjectRoot @('rev-parse', '--short=12', 'HEAD')))
        if ($branch -match '^[A-Za-z0-9/._-]+$') {
            Add-Line ('remote=' + (Read-GitValue $ProjectRoot @('config', '--get', ('branch.' + $branch + '.remote'))))
            Add-Line ('merge=' + (Read-GitValue $ProjectRoot @('config', '--get', ('branch.' + $branch + '.merge'))))
        }
        Add-Line 'Kutilgan target: origin / refs/heads/codex/audit-improvements-20261101'
    } else { Add-Line 'Git yoki loyiha papkasi topilmadi.' }

    Add-Line ''
    Add-Line 'Windows Application Error: postgres/initdb, oxirgi 7 kun:'
    try {
        $events = @(Get-WinEvent -FilterHashtable @{ LogName = 'Application'; Id = 1000; StartTime = (Get-Date).AddDays(-7) } -MaxEvents 500 -ErrorAction Stop)
        $found = 0
        foreach ($event in $events) {
            $crash = Get-PostgresCrashSummary $event
            if ($null -ne $crash) {
                Add-Line ('{0} app={1}; module={2}; version={3}; exception={4}' -f $crash.time, $crash.app, $crash.module, $crash.module_version, $crash.exception)
                $found++
                if ($found -ge 15) { break }
            }
        }
        if ($found -eq 0) { Add-Line 'Mos xato topilmadi. Bu PostgreSQL soglomligini tasdiqlamaydi.' }
    } catch {
        Add-Line 'Xatolar jurnali oqilmadi yoki mos yozuv yoq. Zarur bolsa administrator sifatida qayta tekshiring.'
    }
    Add-Line ''
    Add-Line 'Bu tekshiruv hech narsa ornatmadi va PostgreSQL ga kochirmadi.'
    Add-Line 'Natijani dasturchiga yuboring. .env va baza fayllarini yubormang.'
    [IO.File]::WriteAllLines([IO.Path]::GetFullPath($OutputPath), $lines, (New-Object Text.UTF8Encoding $true))
    Write-Host ('JURNAL: ' + $OutputPath) -ForegroundColor Green
    exit 0
} catch {
    Write-Host 'DIAGNOSTIKA TUGAMADI. Loyiha va baza ozgartirilmadi.' -ForegroundColor Red
    exit 1
}
