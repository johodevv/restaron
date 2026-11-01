param([switch]$DefineOnly)
$ErrorActionPreference = 'Stop'

function Open-RestAronWhenReady([int]$TimeoutSeconds = 180) {
    $deadline = [DateTime]::UtcNow.AddSeconds($TimeoutSeconds)
    while ([DateTime]::UtcNow -lt $deadline) {
        try {
            $health = Invoke-RestMethod -Uri 'http://127.0.0.1:8000/health' -TimeoutSec 3
            if ($health.ready -eq $true -or $health.status -eq 'healthy') {
                Start-Process 'http://localhost:8000/'
                return $true
            }
        } catch { }
        Start-Sleep -Seconds 2
    }
    return $false
}

if ($DefineOnly) { return }
if (Open-RestAronWhenReady) { exit 0 }
exit 1
