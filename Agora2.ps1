param([string]$Replay, [switch]$MatchedC, [string]$Compare, [switch]$Verify)
$ErrorActionPreference = 'Stop'
Set-Location $PSScriptRoot
$port = if ($Replay) {8774} elseif ($MatchedC) {8772} elseif ($Verify) {8775} else {8771}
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
if ($Verify) {
    $options += '--verify'
    if (!$Compare -and !$MatchedC -and !$Replay) {
        $Compare = Get-ChildItem runs/exp2-D-*/report.md | Sort-Object FullName | Select-Object -First 1 -ExpandProperty DirectoryName
        if (!$Compare) { throw 'Specify a baseline with -Compare' }
    }
}
if ($Compare) { $options += @('--compare',$Compare) }
python studio.py @options
