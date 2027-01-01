$ErrorActionPreference = 'Stop'
Set-Location (Split-Path $PSScriptRoot -Parent)
$session = $null
try { $session = Invoke-RestMethod 'http://127.0.0.1:8765/state' -TimeoutSec 3 } catch {}
if ($session.status -eq 'running') { throw 'A run is active. Wait for it to finish first.' }
if ($session.model -and $session.status -in @('ready','complete','error')) {
    $listener = Get-NetTCPConnection -LocalAddress 127.0.0.1 -LocalPort 8765 -State Listen
    $app = Get-CimInstance Win32_Process -Filter "ProcessId=$($listener.OwningProcess)"
    if ($app.Name -eq 'python.exe' -and $app.CommandLine -match '-m\s+legacy\.observer') {
        Stop-Process -Id $app.ProcessId
    }
}
wsl.exe -d Ubuntu-24.04 -e bash -c 'for pid in $(pgrep -x llama-server); do if [[ $(readlink /proc/$pid/cwd) == "$PWD" ]] && grep -zqx 18461 /proc/$pid/cmdline; then kill -TERM "$pid"; fi; done'
