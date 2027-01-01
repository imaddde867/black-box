param([string]$Replay)
$ErrorActionPreference = 'Stop'
Set-Location (Split-Path $PSScriptRoot -Parent)
$port = if ($Replay) {8766} else {8765}
$url = "http://127.0.0.1:$port"
function Get-AgoraState {
    try { Invoke-RestMethod "$url/state" -TimeoutSec 2 } catch { $null }
}
$current = Get-AgoraState
if ($current) {
    if ($Replay) { Write-Host "Replay open for $($current.path). Close its server with Ctrl+C before changing sessions." }
    Start-Process $url
    return
}
$arguments = @("-m", "legacy.observer")
if ($Replay) { $arguments += @("--replay", $Replay) }
Write-Host "Opening $url. Keep this terminal open. Ctrl+C stops the observer."
python @arguments --open
