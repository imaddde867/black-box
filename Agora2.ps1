param([string]$Replay, [switch]$MatchedC, [string]$Compare)
$ErrorActionPreference = 'Stop'
Set-Location $PSScriptRoot
$port = if ($Replay) {8774} elseif ($MatchedC) {8772} else {8771}
$url = "http://127.0.0.1:$port"
$existing = $null
try { $existing = Invoke-RestMethod "$url/state" -TimeoutSec 2 } catch {}
if ($existing) {
    Write-Host "Reopening existing session $($existing.path). Stop the observer first to change sessions."
    Start-Process $url
    return
}
$options = @('--open')
if ($MatchedC) { $options += @('--arm','C2') }
if ($Replay) { $options += @('--replay',$Replay) }
if ($Compare) { $options += @('--compare',$Compare) }
python studio.py @options
