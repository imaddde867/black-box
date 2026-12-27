param([string]$Replay)
Set-Location $PSScriptRoot
$port = if ($Replay) {8777} else {8776}
$url = "http://127.0.0.1:$port"
$session = $null
try { $session = Invoke-RestMethod "$url/state" -TimeoutSec 2 } catch {}
if ($session) {
    Write-Host "Reopening $($session.path)"
    Start-Process $url
    return
}
$options = @('--explicit','--open')
if ($Replay) { $options += @('--replay',$Replay) }
python studio.py @options
