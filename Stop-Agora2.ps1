$ErrorActionPreference='Stop'
Set-Location $PSScriptRoot
$targets = @()
foreach ($port in 8771,8772,8773,8774,8775,8776,8777) {
    try { $state = Invoke-RestMethod "http://127.0.0.1:$port/state" -TimeoutSec 3 } catch { continue }
    if ($state.status -eq 'running') { throw "Wait for the active run on $port to finish." }
    $listener = Get-NetTCPConnection -LocalAddress 127.0.0.1 -LocalPort $port -State Listen
    $app = Get-CimInstance Win32_Process -Filter "ProcessId=$($listener.OwningProcess)"
    if ($app.Name -eq 'python.exe' -and $app.CommandLine -match 'studio\.py' -and $state.settings) {
        $targets += $app.ProcessId
    }
}
foreach ($targetId in $targets) { Stop-Process -Id $targetId }
wsl.exe -d Ubuntu-24.04 -e bash -c 'for pid in $(pgrep -x llama-server); do if [[ $(readlink /proc/$pid/cwd) == "$PWD" ]] && grep -zqx 18462 /proc/$pid/cmdline; then kill -TERM "$pid"; fi; done'
