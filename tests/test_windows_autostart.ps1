# Read-only: parse and construct a scheduled task in memory, never register it.
$ErrorActionPreference = 'Stop'
$scriptPath = Join-Path $PSScriptRoot '..\tools\windows_autostart.ps1'
$tokens = $null
$errors = $null
[void][Management.Automation.Language.Parser]::ParseFile($scriptPath, [ref]$tokens, [ref]$errors)
if ($errors.Count) { throw ($errors | Out-String) }
. $scriptPath -DefineOnly
$task = New-RestAronTask
if ($task.Triggers[0].Delay -ne 'PT0S') { throw 'Unexpected startup delay' }
if ($task.Triggers[0].CimClass.CimClassName -ne 'MSFT_TaskBootTrigger') { throw 'Not a boot trigger' }
if ($task.Principal.UserId -notin @('SYSTEM', 'S-1-5-18')) { throw 'Not SYSTEM' }
if ($task.Principal.LogonType -ne 5) { throw 'Not ServiceAccount' }
if ($task.Settings.MultipleInstances -ne 2) { throw 'Not IgnoreNew' }
if ($task.Settings.RestartCount -ne 999) { throw 'Missing recovery' }
if ($task.Settings.RestartInterval -ne 'PT1M') { throw 'Recovery delay mismatch' }
if ($task.Settings.ExecutionTimeLimit -ne 'PT0S') { throw 'Task would time out' }
if ($task.Settings.DisallowStartIfOnBatteries -or $task.Settings.StopIfGoingOnBatteries) { throw 'Battery blocks startup' }
if (-not $task.Settings.StartWhenAvailable) { throw 'Missed startup not handled' }
if (-not $task.Settings.Hidden) { throw 'Not hidden' }
if ($task.Settings.Priority -ne 5) { throw 'Not normal priority' }
if ($task.Actions[0].WorkingDirectory -ne $projectRoot) { throw 'Wrong working directory' }
if ($task.Actions[0].Execute -ne $pythonPath) { throw 'Wrong Python' }
if ($task.Actions[0].Arguments -notlike '*server_manager.py" serve') { throw 'Wrong entry point' }
Assert-RestAronTask $task
$badTask = New-ScheduledTask -Action (New-ScheduledTaskAction -Execute 'C:\unrelated\python.exe')
$rejected = $false
try { Assert-RestAronTask $badTask } catch { $rejected = $true }
if (-not $rejected) { throw 'Unrelated task was accepted' }
Write-Host 'PASS: Windows PowerShell syntax, SYSTEM boot task, recovery, timeout, quoting and task ownership.'

# Real shortcuts are written only into a disposable test directory, never Startup.
$tempShortcut = Join-Path ([IO.Path]::GetTempPath()) ('restaron-startup-test-' + [Guid]::NewGuid().ToString('N') + '.lnk')
function Get-RestAronBrowserShortcutPath { $tempShortcut }
try {
    Set-RestAronBrowserShortcut
    $shell = New-Object -ComObject WScript.Shell
    $shortcut = $shell.CreateShortcut($tempShortcut)
    if ($shortcut.Arguments -notlike '*open_site_when_ready.ps1"') { throw 'Wrong browser startup helper' }
    if ($shortcut.WorkingDirectory -ne $projectRoot) { throw 'Wrong browser startup directory' }
    Set-RestAronBrowserShortcut -Delete
    if (Test-Path -LiteralPath $tempShortcut) { throw 'Shortcut removal failed' }
} finally {
    if (Test-Path -LiteralPath $tempShortcut) { Remove-Item -LiteralPath $tempShortcut }
}
. (Join-Path $PSScriptRoot '..\tools\open_site_when_ready.ps1') -DefineOnly
$script:probes = 0
$script:opened = $null
function Invoke-RestMethod { $script:probes++; @{ ready = ($script:probes -gt 1); status = 'starting' } }
function Start-Sleep { }
function Start-Process($FilePath) { $script:opened = $FilePath }
if (-not (Open-RestAronWhenReady)) { throw 'Ready site was not opened' }
if ($script:probes -ne 2 -or $script:opened -ne 'http://localhost:8000/') { throw 'Browser opened before readiness' }
Write-Host 'PASS: disposable startup shortcut and browser readiness (no browser launched).'
$script:firewall = $null
function Get-NetFirewallRule { return $null }
function New-NetFirewallRule { param($Name,$DisplayName,$Description,$Direction,$LocalPort,$Protocol,$Action,$Profile,$RemoteAddress)
    $script:firewall = @{ Port=$LocalPort; Profile=$Profile; Remote=$RemoteAddress; Owner=$Description }
}
Set-RestAronLanFirewallRule
if ($script:firewall.Port -ne 8000 -or $script:firewall.Profile -ne 'Private' -or $script:firewall.Remote -ne 'LocalSubnet') {
    throw 'LAN rule is not scoped to Private/LocalSubnet/8000'
}
Write-Host 'PASS: LAN firewall scope (mock only; no firewall changes).'
