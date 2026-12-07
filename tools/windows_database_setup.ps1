# RestAron P6: PostgreSQL + Redis as Windows services. Windows PowerShell 5.1.
# Another PostgreSQL or Redis on this computer (for example AliPoster's) is never stopped, changed or reused:
# RestAron gets its own folder, its own service names and its own free ports (never 5432 / 6379).
# Passwords are generated here and written only to the restricted settings file; they are never printed.
# The running RestAron server is not touched: it keeps using SQLite until the switch day (P7).
param(
    [switch]$CheckOnly,
    [string]$ArchiveDir = '',
    [string]$InstallRoot = 'C:\RestAronDB',
    [switch]$NoService,   # developer test only: plain processes, nothing registered in Windows
    [switch]$PauseAtEnd,  # the elevated window stays open so the result can be read
    [switch]$DefineOnly
)

Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
$projectRoot = [IO.Path]::GetFullPath((Join-Path $PSScriptRoot '..'))
if (-not $ArchiveDir) { $ArchiveDir = Join-Path $projectRoot 'ornatish' }
$InstallRoot = [IO.Path]::GetFullPath($InstallRoot)

$PgArchive = 'postgresql-18.7-3-windows-x64-binaries.zip'
$PgUrl = 'https://get.enterprisedb.com/postgresql/' + $PgArchive
$PgSha256 = '94467cc84fef454fd38706fe22596065bf3deab6e45e3514e8aeae5111db6523'
$RedisArchive = 'Redis-x64-5.0.14.1.zip'
$RedisUrl = 'https://github.com/tporadowski/redis/releases/download/v5.0.14.1/' + $RedisArchive
$RedisSha256 = '018ea18a35876383cbb5f4cd0258adfc87747cf9d619bce1cf73a2e36f720ccf'
$PgService = 'RestAron-PostgreSQL'
$RedisService = 'RestAron-Redis'
$PgPorts = 5433..5499          # 5432 is left to other programs even when it looks free
$RedisPorts = 6380..6399       # 6379 likewise
$AppRole = 'restaron'
$AppDatabase = 'restaron'
$VcVersion = [version]'14.52.37029.0'
$VcArchive = 'VC_redist.x64.14.52.37029.exe'
$VcUrl = 'https://download.visualstudio.microsoft.com/download/pr/78d061c5-9ef3-42ab-98ed-3309d1095dc4/9C02C9ED120F671B900E6B9471D890E3B2414117A7E53F4AE2E855466FA2B7C9/VC_redist.x64.exe'
$VcSha256 = '9c02c9ed120f671b900e6b9471d890e3b2414117a7e53f4ae2e855466fa2b7c9'

$pgHome = Join-Path $InstallRoot 'pgsql'
$pgBin = Join-Path $pgHome 'bin'
$dataDir = Join-Path $InstallRoot 'data'
$redisHome = Join-Path $InstallRoot 'redis'
$redisConf = Join-Path $redisHome 'restaron-redis.conf'
$settingsFile = Join-Path $InstallRoot 'restaron_baza.env'
$infoFile = Join-Path $InstallRoot 'ornatish.json'

function Say([string]$Text) { Write-Host $Text }

function ConvertTo-Argument([string]$Value) {
    if ($Value -and $Value -notmatch '[\s"]') { return $Value }
    '"' + (($Value -replace '(\\*)"', '$1$1\"') -replace '(\\+)$', '$1$1') + '"'
}

function Invoke-Native {
    param([string]$File, [string[]]$Arguments = @(), $InputText = $null,
          [hashtable]$Environment = @{}, [switch]$NoCapture)
    # NoCapture: for programs that leave a server running (pg_ctl start); an inherited pipe would never close.
    $info = New-Object Diagnostics.ProcessStartInfo
    $info.FileName = $File
    $info.Arguments = (@($Arguments) | ForEach-Object { ConvertTo-Argument $_ }) -join ' '
    $info.UseShellExecute = $false
    $info.CreateNoWindow = $true
    $info.RedirectStandardInput = $null -ne $InputText
    $info.RedirectStandardOutput = -not $NoCapture
    $info.RedirectStandardError = -not $NoCapture
    foreach ($key in $Environment.Keys) { $info.EnvironmentVariables[$key] = [string]$Environment[$key] }
    $process = [Diagnostics.Process]::Start($info)
    if ($null -ne $InputText) { $process.StandardInput.Write($InputText); $process.StandardInput.Close() }
    $output = ''
    if (-not $NoCapture) {
        $errors = $process.StandardError.ReadToEndAsync()
        $output = $process.StandardOutput.ReadToEnd() + $errors.Result
    }
    $process.WaitForExit()
    [pscustomobject]@{ Code = $process.ExitCode; Output = $output.Trim() }
}

function Assert-Native($Result, [string]$What) {
    if ($Result.Code -ne 0) {
        $tail = (($Result.Output -split "`r?`n") | Where-Object { $_.Trim() } | Select-Object -Last 8) -join "`n"
        throw ("{0} bajarilmadi (kod {1}).`n{2}" -f $What, $Result.Code, $tail)
    }
}

function Test-VcRuntime {
    # Check DLLs actually used by 64-bit processes, not just an installer registry
    # key (which can remain after a failed or incomplete runtime installation).
    foreach ($name in @('vcruntime140.dll', 'vcruntime140_1.dll', 'msvcp140.dll')) {
        $file = Join-Path $env:SystemRoot ('System32\' + $name)
        if (-not (Test-Path -LiteralPath $file -PathType Leaf)) { return $false }
        $version = (Get-Item -LiteralPath $file).VersionInfo.FileVersion
        if ($version -notmatch '^(\d+\.\d+\.\d+\.\d+)') { return $false }
        if ([version]$Matches[1] -lt $VcVersion) { return $false }
    }
    return $true
}

function Ensure-VcRuntime {
    if (Test-VcRuntime) { Say 'Visual C++ x64: zarur kutubxonalar bor.'; return }
    Say 'Visual C++ x64 kutubxonalari yetishmaydi yoki eski; rasmiy Microsoft paketi tayyorlanmoqda...'
    $file = Get-Archive $VcArchive $VcUrl $VcSha256
    $signature = Get-AuthenticodeSignature -LiteralPath $file
    if ([string]$signature.Status -ne 'Valid' -or $signature.SignerCertificate.Subject -notmatch '(^|,\s*)O=Microsoft Corporation(,|$)') {
        throw 'Visual C++ paketining Microsoft imzosi tasdiqlanmadi. U ishga tushirilmadi.'
    }
    # Never uninstall an existing runtime or restart the venue computer. Newer
    # versions remain installed. A required reboot must finish before initdb.
    $result = Invoke-Native $file @('/install', '/quiet', '/norestart')
    if ($result.Code -in @(3010, 1641)) {
        throw 'Visual C++ yangilandi, Windows qayta yoqilishi kerak. Savdo tugagach kompyuterni qayta yoqing va BAT ni takrorlang. Hozir baza yaratilmadi.'
    }
    if ($result.Code -notin @(0, 1638)) { throw ('Visual C++ ornatilmadi (kod {0}). Baza yaratilmadi.' -f $result.Code) }
    if (-not (Test-VcRuntime)) {
        throw 'Visual C++ fayllari hali tayyor emas. Savdo tugagach Windows ni qayta yoqib tekshiring; baza yaratilmadi.'
    }
}

function Select-InstallWorkspace {
    # Old installers left bin folders and an empty data directory after initdb
    # failed. Preserve all those files and create a fresh unique attempt. An
    # unknown non-empty data directory or credentials always stop the operation.
    if (Test-Path -LiteralPath $settingsFile) { throw 'Oldingi baza sozlamalari bor. Qayta ornatish bajarilmadi; malumotlar saqlandi.' }
    if (Test-Path -LiteralPath (Join-Path $InstallRoot 'data')) {
        $oldData = Get-Item -LiteralPath (Join-Path $InstallRoot 'data') -Force
        if (-not $oldData.PSIsContainer -or ($oldData.Attributes -band [IO.FileAttributes]::ReparsePoint) -or
            @(Get-ChildItem -LiteralPath $oldData.FullName -Force).Count -gt 0) {
            throw 'Oldingi data papkasi bosh emas yoki havola. Unga tegilmadi; avtomatik qayta ornatish toxtatildi.'
        }
    }
    # A directory GUID avoids overwriting a partial attempt even on fast retries.
    Join-Path (Join-Path $InstallRoot 'attempts') ([Guid]::NewGuid().ToString('N'))
}

function New-Secret([int]$Length = 32) {
    $alphabet = 'ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz23456789'
    $bytes = New-Object byte[] ($Length * 2)
    $rng = New-Object Security.Cryptography.RNGCryptoServiceProvider
    try { $rng.GetBytes($bytes) } finally { $rng.Dispose() }
    $chars = foreach ($b in $bytes) { if ($b -lt 228) { $alphabet[$b % $alphabet.Length] } }
    if (@($chars).Count -lt $Length) { return New-Secret $Length }
    -join (@($chars)[0..($Length - 1)])
}

function Get-CurrentUserSid { [Security.Principal.WindowsIdentity]::GetCurrent().User.Value }

function Set-RestrictedAcl([string]$Path, [string[]]$Grants, [switch]$NoRecurse) {
    $arguments = @($Path, '/inheritance:r', '/grant:r') + $Grants + @('/Q')
    if (-not $NoRecurse -and (Test-Path -LiteralPath $Path -PathType Container)) { $arguments += '/T' }
    Assert-Native (Invoke-Native "$env:SystemRoot\System32\icacls.exe" $arguments) ('Ruxsatlar: ' + $Path)
}

function Get-ListeningPorts {
    try { @(Get-NetTCPConnection -State Listen -ErrorAction Stop | ForEach-Object { [int]$_.LocalPort }) }
    catch {
        @(& netstat.exe -ano -p TCP | Select-String 'LISTENING' | ForEach-Object {
            if ($_.Line -match ':(\d+)\s+\S+\s+LISTENING') { [int]$Matches[1] } })
    }
}

function Get-ServicePort([string]$PathName, [string]$Kind) {
    # Reads the port another installation is configured for, so a stopped one is not given away.
    if ($Kind -eq 'postgres') {
        $data = $null
        if ($PathName -match '-D\s+"([^"]+)"') { $data = $Matches[1] } elseif ($PathName -match '-D\s+(\S+)') { $data = $Matches[1] }
        $port = 5432
        if ($data) {
            foreach ($name in @('postgresql.conf', 'postgresql.auto.conf')) {
                $conf = Join-Path $data $name
                if (Test-Path -LiteralPath $conf) {
                    try {
                        foreach ($line in [IO.File]::ReadAllLines($conf)) {
                            if ($line -match '^\s*port\s*=\s*''?(\d+)') { $port = [int]$Matches[1] }
                        }
                    } catch { }
                }
            }
        }
        if ($PathName -match '(?:-p|--port)\s+(\d+)') { $port = [int]$Matches[1] }
        return $port
    }
    if ($PathName -match '--port\s+(\d+)') { return [int]$Matches[1] }
    return 6379
}

function Get-OtherServices {
    $all = @(Get-CimInstance Win32_Service -ErrorAction SilentlyContinue)
    foreach ($service in $all) {
        if ($service.Name -in @($PgService, $RedisService)) { continue }
        $path = [string]$service.PathName
        $kind = $null
        if ($path -match '(?i)pg_ctl(\.exe)?|\\postgres(\.exe)?') { $kind = 'postgres' }
        elseif ($path -match '(?i)redis-server|memurai|garnet' -or $service.Name -match '(?i)redis|memurai') { $kind = 'redis' }
        if ($kind) {
            [pscustomobject]@{ Name = $service.Name; Kind = $kind; State = $service.State
                               Port = Get-ServicePort $path $kind }
        }
    }
}

function Select-FreePort([int[]]$Candidates, [int[]]$Taken) {
    foreach ($port in $Candidates) { if ($Taken -notcontains $port) { return $port } }
    throw 'Bo''sh port topilmadi.'
}

function Get-Archive([string]$Name, [string]$Url, [string]$Sha256) {
    $path = Join-Path $ArchiveDir $Name
    if (-not (Test-Path -LiteralPath $path -PathType Leaf)) {
        New-Item -ItemType Directory -Path $ArchiveDir -Force | Out-Null
        Say ("Yuklab olinmoqda: {0} (internet kerak; fleshkada olib kelsangiz, {1} papkasiga qo'ying)" -f $Name, $ArchiveDir)
        [Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
        $partial = $path + '.part'
        Invoke-WebRequest -Uri $Url -OutFile $partial -UseBasicParsing
        Move-Item -LiteralPath $partial -Destination $path -Force
    }
    $actual = (Get-FileHash -LiteralPath $path -Algorithm SHA256).Hash.ToLowerInvariant()
    if ($actual -ne $Sha256) {
        throw ("{0} fayli kutilgan nusxa emas (SHA256 mos kelmadi). Faylni o'chirib, qayta yuklang." -f $Name)
    }
    $path
}

function Expand-Selected([string]$Archive, [string]$Destination, [string]$StripPrefix, [string[]]$Keep, [string[]]$SkipExtensions) {
    Add-Type -AssemblyName System.IO.Compression.FileSystem
    $root = [IO.Path]::GetFullPath($Destination).TrimEnd('\') + '\'
    $zip = [IO.Compression.ZipFile]::OpenRead($Archive)
    try {
        foreach ($entry in $zip.Entries) {
            $name = $entry.FullName -replace '\\', '/'
            if (-not $name.StartsWith($StripPrefix)) { continue }
            $relative = $name.Substring($StripPrefix.Length)
            if (-not $relative -or $relative.EndsWith('/')) { continue }
            if ($Keep -and -not ($Keep | Where-Object { $relative.StartsWith($_) })) { continue }
            if ($SkipExtensions -and ($SkipExtensions -contains [IO.Path]::GetExtension($relative).ToLowerInvariant())) { continue }
            $target = [IO.Path]::GetFullPath((Join-Path $root $relative))
            if (-not $target.StartsWith($root, [StringComparison]::OrdinalIgnoreCase)) { throw 'Arxivda noto''g''ri yo''l bor.' }
            New-Item -ItemType Directory -Path ([IO.Path]::GetDirectoryName($target)) -Force | Out-Null
            [IO.Compression.ZipFileExtensions]::ExtractToFile($entry, $target, $true)
        }
    } finally { $zip.Dispose() }
}

function Read-Settings {
    $values = @{}
    if (Test-Path -LiteralPath $settingsFile) {
        foreach ($line in [IO.File]::ReadAllLines($settingsFile)) {
            if ($line -match '^\s*([A-Z_]+)\s*=(.*)$') { $values[$Matches[1]] = $Matches[2].Trim() }
        }
    }
    $values
}

function Test-PgReady([int]$Port, [string]$Bin = $pgBin) {
    (Invoke-Native (Join-Path $Bin 'pg_isready.exe') @('-h', '127.0.0.1', '-p', [string]$Port, '-t', '3')).Code -eq 0
}

function Wait-PgReady([int]$Port, [int]$Seconds = 90) {
    $deadline = (Get-Date).AddSeconds($Seconds)
    while ((Get-Date) -lt $deadline) {
        if (Test-PgReady $Port) { return }
        Start-Sleep -Seconds 1
    }
    throw ("PostgreSQL {0}-portda javob bermadi. Jurnal: {1}" -f $Port, (Join-Path $dataDir 'log'))
}

function Invoke-Psql([int]$Port, [string]$User, [string]$Password, [string]$Database, [string]$Sql) {
    Invoke-Native (Join-Path $pgBin 'psql.exe') @('-h', '127.0.0.1', '-p', [string]$Port, '-U', $User, '-d', $Database,
        '-X', '-q', '-t', '-A', '-v', 'ON_ERROR_STOP=1') -InputText $Sql `
        -Environment @{ PGPASSWORD = $Password; PGCLIENTENCODING = 'UTF8'; PGCONNECT_TIMEOUT = '5' }
}

function Test-Redis([int]$Port, [string]$Password) {
    $client = New-Object Net.Sockets.TcpClient
    try {
        $client.ReceiveTimeout = 3000; $client.SendTimeout = 3000
        $client.Connect('127.0.0.1', $Port)
        $stream = $client.GetStream()
        $command = ''
        if ($Password) { $command += "AUTH $Password`r`n" }
        $command += "PING`r`n"
        $bytes = [Text.Encoding]::ASCII.GetBytes($command)
        $stream.Write($bytes, 0, $bytes.Length)
        $buffer = New-Object byte[] 256
        $reply = ''
        $deadline = (Get-Date).AddSeconds(3)
        while ($reply -notmatch 'PONG|-ERR|-NOAUTH|-WRONGPASS' -and (Get-Date) -lt $deadline) {
            $read = $stream.Read($buffer, 0, $buffer.Length)
            if ($read -le 0) { break }
            $reply += [Text.Encoding]::ASCII.GetString($buffer, 0, $read)
        }
        return $reply -match '\+PONG'
    } catch { return $false } finally { $client.Close() }
}

function Wait-Redis([int]$Port, [string]$Password, [int]$Seconds = 30) {
    $deadline = (Get-Date).AddSeconds($Seconds)
    while ((Get-Date) -lt $deadline) {
        if (Test-Redis $Port $Password) { return }
        Start-Sleep -Milliseconds 500
    }
    throw ("Redis {0}-portda javob bermadi. Jurnal: {1}" -f $Port, (Join-Path $redisHome 'redis.log'))
}

function Set-ServiceRecovery([string]$Name, [string]$Description) {
    $sc = "$env:SystemRoot\System32\sc.exe"
    Assert-Native (Invoke-Native $sc @('failure', $Name, 'reset=', '86400', 'actions=', 'restart/5000/restart/10000/restart/60000')) "Xizmatni qayta tiklash sozlamasi ($Name)"
    Assert-Native (Invoke-Native $sc @('description', $Name, $Description)) "Xizmat tavsifi ($Name)"
}

function Show-Status {
    $settings = @{}
    try { $settings = Read-Settings } catch { }
    $info = $null
    if (Test-Path -LiteralPath $infoFile) { $info = Get-Content -LiteralPath $infoFile -Raw -Encoding UTF8 | ConvertFrom-Json }
    Say 'Boshqa dasturlarning PostgreSQL/Redis xizmatlari (ularga tegilmaydi):'
    $others = @(Get-OtherServices)
    if ($others.Count -eq 0) { Say '  yo''q' }
    foreach ($s in $others) { Say ("  {0} ({1}): {2}, port {3}" -f $s.Name, $s.Kind, $s.State, $s.Port) }
    if ($null -eq $info) {
        Say 'RestAron PostgreSQL/Redis hali o''rnatilmagan (server SQLite''da ishlaydi).'
        return 2
    }
    $ok = $true
    foreach ($name in @($PgService, $RedisService)) {
        $service = Get-Service -Name $name -ErrorAction SilentlyContinue
        if ($info.mode -eq 'service') {
            if ($null -eq $service) { Say ("XATO: {0} xizmati topilmadi." -f $name); $ok = $false }
            else {
                Say ("{0}: {1}, ishga tushishi: {2}" -f $name, $service.Status, $service.StartType)
                if ([string]$service.Status -ne 'Running') { $ok = $false }
            }
        }
    }
    if (Test-PgReady ([int]$info.postgres_port) ([string]$info.pg_bin_dir)) { Say ("PostgreSQL {0}: javob bermoqda ({1}-port)" -f $info.postgres_version, $info.postgres_port) }
    else { Say ("XATO: PostgreSQL {0}-portda javob bermayapti." -f $info.postgres_port); $ok = $false }
    $redisPassword = $null
    if ($settings.ContainsKey('REDIS_URL') -and $settings['REDIS_URL'] -match '^redis://:([^@]+)@') { $redisPassword = $Matches[1] }
    if ($null -eq $redisPassword) {
        Say ("Redis {0}-port: parol faylini o'qish uchun administrator kerak; faqat ulanish tekshirildi." -f $info.redis_port)
        $client = New-Object Net.Sockets.TcpClient
        try { $client.Connect('127.0.0.1', [int]$info.redis_port); Say 'Redis: ulanish bor' }
        catch { Say 'XATO: Redis portiga ulanib bo''lmadi.'; $ok = $false } finally { $client.Close() }
    } elseif (Test-Redis ([int]$info.redis_port) $redisPassword) { Say ("Redis: javob bermoqda ({0}-port)" -f $info.redis_port) }
    else { Say ("XATO: Redis {0}-portda javob bermayapti." -f $info.redis_port); $ok = $false }
    if ($ok) { return 0 }
    return 1
}

if ($DefineOnly) { return }

try {
    if (-not [Environment]::Is64BitOperatingSystem) {
        throw 'Windows 32 bitli. PostgreSQL faqat 64 bitli Windows''da ishlaydi.'
    }
    if (-not [Environment]::Is64BitProcess) { throw '64 bitli Windows PowerShell orqali ishga tushiring. Baza ozgartirilmadi.' }
    if ($CheckOnly) { exit (Show-Status) }

    if (-not $NoService) {
        $principal = New-Object Security.Principal.WindowsPrincipal([Security.Principal.WindowsIdentity]::GetCurrent())
        if (-not $principal.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)) {
            $arguments = '-NoProfile -ExecutionPolicy Bypass -File "{0}" -ArchiveDir "{1}" -InstallRoot "{2}" -PauseAtEnd' -f $PSCommandPath, $ArchiveDir, $InstallRoot
            $elevated = Start-Process -FilePath "$env:SystemRoot\System32\WindowsPowerShell\v1.0\powershell.exe" `
                -ArgumentList $arguments -Verb RunAs -Wait -PassThru
            exit $elevated.ExitCode
        }
    }

    try { Start-Transcript -LiteralPath (Join-Path $projectRoot 'RESTARON_BAZA_ORNATISH.txt') -Force | Out-Null } catch { }
    Say 'RestAron: PostgreSQL va Redis o''rnatish'
    Say ('Papka: ' + $InstallRoot)
    $others = @(Get-OtherServices)
    foreach ($s in $others) { Say ("Boshqa dastur xizmati topildi, unga tegilmaydi: {0} ({1}, {2}, port {3})" -f $s.Name, $s.Kind, $s.State, $s.Port) }

    $existingInfo = $null
    if (Test-Path -LiteralPath $infoFile) {
        $existingInfo = Get-Content -LiteralPath $infoFile -Raw -Encoding UTF8 | ConvertFrom-Json
    }
    if ($null -ne $existingInfo) {
        Say 'RestAron bazasi oldin o''rnatilgan. Qayta o''rnatilmaydi, faqat tekshiriladi.'
        if ($existingInfo.mode -eq 'service') {
            foreach ($name in @($PgService, $RedisService)) {
                $service = Get-Service -Name $name -ErrorAction SilentlyContinue
                if ($null -ne $service -and [string]$service.Status -ne 'Running') { Start-Service -Name $name }
            }
        }
        exit (Show-Status)
    }
    $workspace = Select-InstallWorkspace
    $pgHome = Join-Path $workspace 'pgsql'
    $pgBin = Join-Path $pgHome 'bin'
    $dataDir = Join-Path $workspace 'data'
    $redisHome = Join-Path $workspace 'redis'
    $redisConf = Join-Path $redisHome 'restaron-redis.conf'
    foreach ($name in @($PgService, $RedisService)) {
        if (Get-Service -Name $name -ErrorAction SilentlyContinue) {
            throw ("{0} nomli xizmat allaqachon bor, lekin bu papkaga tegishli emas. Unga tegilmadi." -f $name)
        }
    }
    $drive = [IO.Path]::GetPathRoot($InstallRoot)
    $free = (New-Object IO.DriveInfo $drive).AvailableFreeSpace
    if ($free -lt 2GB) { throw ("{0} diskida joy kam: kamida 2 GB bo'sh joy kerak." -f $drive) }

    Ensure-VcRuntime

    $taken = @(Get-ListeningPorts) + @($others | ForEach-Object { $_.Port })
    $pgPort = Select-FreePort $PgPorts $taken
    $redisPort = Select-FreePort $RedisPorts $taken
    Say ("Tanlangan portlar: PostgreSQL {0}, Redis {1} (faqat shu kompyuter ichida)" -f $pgPort, $redisPort)

    $pgZip = Get-Archive $PgArchive $PgUrl $PgSha256
    $redisZip = Get-Archive $RedisArchive $RedisUrl $RedisSha256

    New-Item -ItemType Directory -Path $workspace -Force | Out-Null
    $me = '*' + (Get-CurrentUserSid)
    # Only administrators, SYSTEM (the RestAron server task) and the installing user; services may read.
    # Do not recursively remove inheritance on files from a previous attempt:
    # icacls /inheritance:r /T can leave those old files with an empty DACL.
    Set-RestrictedAcl $InstallRoot @("*S-1-5-32-544:(OI)(CI)F", "*S-1-5-18:(OI)(CI)F", "${me}:(OI)(CI)F", "*S-1-5-20:(OI)(CI)RX") -NoRecurse

    Say 'PostgreSQL fayllari ochilmoqda...'
    $staging = $pgHome + '.yangi'
    if (Test-Path -LiteralPath $staging) { throw 'Yangi urinish papkasi band. Eski fayllarga tegilmadi.' }
    Expand-Selected $pgZip $staging 'pgsql/' @('bin/', 'lib/', 'share/') @()
    Move-Item -LiteralPath $staging -Destination $pgHome
    $version = Invoke-Native (Join-Path $pgBin 'postgres.exe') @('--version')
    if ($version.Code -ne 0) {
        throw 'PostgreSQL ishga tushmadi. "Microsoft Visual C++ 2015-2022 Redistributable (x64)" o''rnatilganini tekshiring.'
    }
    $pgVersion = ($version.Output -replace '^.*\)\s*', '').Trim()

    Say 'Redis fayllari ochilmoqda...'
    Expand-Selected $redisZip $redisHome '' @() @('.pdb')

    $adminPassword = New-Secret
    $appPassword = New-Secret
    $redisPassword = New-Secret

    Say 'Baza papkasi tayyorlanmoqda...'
    $pwFile = Join-Path $InstallRoot 'initdb.tmp'
    try {
        [IO.File]::WriteAllText($pwFile, $adminPassword)
        $init = Invoke-Native (Join-Path $pgBin 'initdb.exe') @('-D', $dataDir, '-U', 'postgres', "--pwfile=$pwFile",
            '--auth=scram-sha-256', '--encoding=UTF8', '--locale=C') -Environment @{ LC_MESSAGES = 'C'; LANG = 'C' }
        if ($init.Code -ne 0 -and $init.Output -match '(?i)0xC0000005') {
            Say 'PostgreSQL jarayoni Windows ichida 0xC0000005 bilan qulagan. Sababi hali tasdiqlanmagan.'
            Say 'RESTARON_BAZA_DIAGNOSTIKA.bat Windows xatolaridagi modul va Visual C++ versiyasini oqiydi.'
            Say 'PostgreSQL 13 ni ochirmang, antivirusni ochirmang va data papkasini ochirmang.'
            Say 'Rasmiy Visual C++ x64: https://aka.ms/vc14/vc_redist.x64.exe (yangilash/Repair; avtomatik bajarilmaydi).'
        }
        Assert-Native $init 'initdb'
    } finally {
        if (Test-Path -LiteralPath $pwFile) { Remove-Item -LiteralPath $pwFile -Force }
    }
    Assert-Native (Invoke-Native "$env:SystemRoot\System32\icacls.exe" @($dataDir, '/grant', '*S-1-5-20:(OI)(CI)M', '/T', '/Q')) 'Baza papkasi ruxsati'
    $conf = @"
# RestAron (P6). AliPoster yoki boshqa PostgreSQL'ga bog'liq emas.
listen_addresses = '127.0.0.1'
port = $pgPort
max_connections = 150
shared_buffers = 256MB
effective_cache_size = 1GB
work_mem = 8MB
maintenance_work_mem = 64MB
timezone = 'Asia/Tashkent'
log_timezone = 'Asia/Tashkent'
logging_collector = on
log_directory = 'log'
log_filename = 'postgresql-%a.log'
log_truncate_on_rotation = on
log_rotation_age = 1d
log_rotation_size = 0
"@
    [IO.File]::WriteAllText((Join-Path $dataDir 'restaron.conf'), $conf, (New-Object Text.UTF8Encoding $false))
    [IO.File]::AppendAllText((Join-Path $dataDir 'postgresql.conf'), "`ninclude_if_exists = 'restaron.conf'`n")

    $redisLog = (Join-Path $redisHome 'redis.log') -replace '\\', '/'
    $redisText = @"
# RestAron (P6): only messages between RestAron server processes; nothing is stored on disk.
bind 127.0.0.1
port $redisPort
protected-mode yes
requirepass $redisPassword
maxmemory 128mb
maxmemory-policy allkeys-lru
save ""
appendonly no
loglevel notice
logfile "$redisLog"
"@
    [IO.File]::WriteAllText($redisConf, $redisText, (New-Object Text.UTF8Encoding $false))
    Assert-Native (Invoke-Native "$env:SystemRoot\System32\icacls.exe" @($redisHome, '/grant', '*S-1-5-20:(OI)(CI)M', '/T', '/Q')) 'Redis papkasi ruxsati'

    if ($NoService) {
        Say 'Sinov rejimi: xizmat yaratilmaydi, oddiy jarayon sifatida ishga tushiriladi.'
        Assert-Native (Invoke-Native (Join-Path $pgBin 'pg_ctl.exe') @('start', '-D', $dataDir, '-w', '-t', '90',
            '-l', (Join-Path $InstallRoot 'pg_start.log')) -NoCapture) 'PostgreSQL ishga tushirish'
        Start-Process -FilePath (Join-Path $redisHome 'redis-server.exe') -ArgumentList ('"{0}"' -f $redisConf) `
            -WorkingDirectory $redisHome -WindowStyle Hidden `
            -RedirectStandardOutput (Join-Path $redisHome 'console.log') `
            -RedirectStandardError (Join-Path $redisHome 'console-error.log') | Out-Null
    } else {
        Say 'Windows xizmatlari yaratilmoqda...'
        Assert-Native (Invoke-Native (Join-Path $pgBin 'pg_ctl.exe') @('register', '-N', $PgService,
            '-U', 'NT AUTHORITY\NetworkService', '-D', $dataDir, '-S', 'auto', '-w')) 'PostgreSQL xizmatini yaratish'
        Set-ServiceRecovery $PgService 'RestAron bazasi (PostgreSQL). AliPoster bazasidan alohida.'
        Assert-Native (Invoke-Native (Join-Path $redisHome 'redis-server.exe') @('--service-install', $redisConf,
            '--service-name', $RedisService)) 'Redis xizmatini yaratish'
        Set-ServiceRecovery $RedisService 'RestAron server jarayonlari orasidagi xabarlar (Redis).'
        Start-Service -Name $PgService
        Start-Service -Name $RedisService
    }
    Wait-PgReady $pgPort
    Wait-Redis $redisPort $redisPassword

    Say 'Baza va foydalanuvchi yaratilmoqda...'
    $create = Invoke-Psql $pgPort 'postgres' $adminPassword 'postgres' @"
CREATE ROLE $AppRole LOGIN PASSWORD '$appPassword' CREATEDB;
CREATE DATABASE $AppDatabase OWNER $AppRole ENCODING 'UTF8' TEMPLATE template0;
"@
    Assert-Native $create 'Baza yaratish'
    $check = Invoke-Psql $pgPort $AppRole $appPassword $AppDatabase @"
SELECT current_user || '|' || current_database() || '|' || pg_encoding_to_char(encoding) || '|'
       || (lower(chr(1046) COLLATE pg_c_utf8) = chr(1078)) || '|' || current_setting('TimeZone')
FROM pg_database WHERE datname = current_database();
"@
    Assert-Native $check 'Bazaga ulanish'
    if ($check.Output -ne "$AppRole|$AppDatabase|UTF8|true|Asia/Tashkent") {
        throw ('Baza sozlamasi kutilganidek emas: ' + $check.Output)
    }

    $settingsText = @"
# RestAron PostgreSQL + Redis (P6). Faqat administrator va SYSTEM o'qiy oladi; hech kimga yubormang.
# O'tish kuni (P7) birinchi beshta qiymat backend\.env ga ko'chiriladi. Ungacha server SQLite'da ishlaydi.
DATABASE_URL=postgresql+asyncpg://${AppRole}:${appPassword}@127.0.0.1:${pgPort}/${AppDatabase}
SYNC_DATABASE_URL=postgresql://${AppRole}:${appPassword}@127.0.0.1:${pgPort}/${AppDatabase}
REDIS_URL=redis://:${redisPassword}@127.0.0.1:${redisPort}/0
PG_BIN_DIR=$pgBin
SERVER_WORKERS=2
# PostgreSQL bosh foydalanuvchisi (postgres) paroli: faqat tiklash va xizmat ishlari uchun.
POSTGRES_ADMIN_PASSWORD=$adminPassword
"@
    [IO.File]::WriteAllText($settingsFile, $settingsText, (New-Object Text.UTF8Encoding $false))
    Set-RestrictedAcl $settingsFile @("*S-1-5-32-544:F", "*S-1-5-18:F", "${me}:F")

    $mode = 'service'
    if ($NoService) { $mode = 'process' }
    $info = [ordered]@{
        installed_at = (Get-Date).ToString('s'); mode = $mode
        postgres_version = $pgVersion; postgres_port = $pgPort; postgres_service = $PgService
        redis_version = '5.0.14.1'; redis_port = $redisPort; redis_service = $RedisService
        pg_bin_dir = $pgBin; data_dir = $dataDir; settings_file = $settingsFile
        other_services = @($others | ForEach-Object { [ordered]@{ name = $_.Name; kind = $_.Kind; port = $_.Port } })
    }
    [IO.File]::WriteAllText($infoFile, ($info | ConvertTo-Json -Depth 4), (New-Object Text.UTF8Encoding $false))

    Say ''
    Say ("TAYYOR. PostgreSQL {0}: {1}-port; Redis: {2}-port. Ikkalasi faqat shu kompyuter ichida ochiq." -f $pgVersion, $pgPort, $redisPort)
    Say ('Parollar shu faylda (faqat administrator ochadi): ' + $settingsFile)
    Say 'RestAron serveri hali ham SQLite''da ishlayapti. PostgreSQL''ga o''tish alohida qadamda (P7) qilinadi.'
    exit 0
} catch {
    Write-Host ("XATO: {0}" -f $_.Exception.Message) -ForegroundColor Red
    Write-Host 'O''rnatish yakunlanmadi. Boshqa dasturlarning bazasiga tegilmadi.'
    exit 1
} finally {
    try { Stop-Transcript | Out-Null } catch { }
    if ($PauseAtEnd) { Write-Host ''; Write-Host 'Oynani yopish uchun Enter tugmasini bosing.'; [void][Console]::ReadLine() }
}
